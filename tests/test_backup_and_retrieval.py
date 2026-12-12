from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from ama_memory_test_plugin.core.managers.backup_manager import BackupManager
from ama_memory_test_plugin.core.retrieval.dual_route_retriever import DualRouteRetriever
from ama_memory_test_plugin.core.schedulers.decay_scheduler import DecayScheduler


@pytest.mark.asyncio
async def test_backup_failure_does_not_mark_version(tmp_path):
    manager = BackupManager(str(tmp_path), "postgresql://host/db")
    manager.create_backup = AsyncMock(side_effect=RuntimeError("backup failed"))
    with pytest.raises(RuntimeError):
        await manager.backup_if_needed_async(existing_data=True)
    assert manager.needs_backup()
    assert not manager.version_file.exists()


def test_backup_does_not_expose_password_in_process_args(tmp_path, monkeypatch):
    commands = []
    monkeypatch.setattr("shutil.which", lambda name: name)
    def run(args, **kwargs):
        commands.append((args, kwargs))
        if args[0] == "pg_dump":
            Path(args[args.index("--file") + 1]).write_bytes(b"archive")
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr("subprocess.run", run)
    manager = BackupManager(str(tmp_path), "postgresql://user:s%40cret@localhost/db")
    path = manager.create_backup_sync()
    assert Path(path).read_bytes() == b"archive"
    assert "s%40cret" not in str(commands[0][0])
    assert commands[0][1]["env"]["PGPASSWORD"] == "s@cret"


@pytest.mark.asyncio
async def test_backup_only_scheduler_runs_and_tracks_backup(tmp_path):
    backup = SimpleNamespace(create_backup=AsyncMock(return_value="backup.dump"),
                             cleanup_old_backups=AsyncMock())
    engine = SimpleNamespace(config={"auto_cleanup_enabled": False})
    scheduler = DecayScheduler(engine, 0, str(tmp_path), backup_manager=backup)
    await scheduler._check_and_execute()
    await scheduler._check_and_execute()
    backup.create_backup.assert_awaited_once()


@pytest.mark.asyncio
async def test_dual_route_keeps_document_results_when_graph_fails():
    item = SimpleNamespace(doc_id=1, final_score=0.8)
    doc = SimpleNamespace(search=AsyncMock(return_value=[item]))
    graph = SimpleNamespace(search=AsyncMock(side_effect=RuntimeError("unavailable")))
    retriever = DualRouteRetriever(doc, graph, AsyncMock())
    assert await retriever.search("query") == [item]
