"""PostgreSQL backups using pg_dump's consistent custom-format snapshots."""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit, urlunsplit

from astrbot.api import logger

PLUGIN_VERSION = "3.1.0"


class BackupManager:
    def __init__(self, data_dir: str, dsn: str = "", schema: str = "livingmemory") -> None:
        self.data_dir = Path(data_dir)
        self.version_file = self.data_dir / ".plugin_version"
        self.dsn = dsn
        if schema not in {"livingmemory", "public"}:
            raise ValueError("Unsupported PostgreSQL schema")
        self.schema = schema

    def get_stored_version(self) -> str | None:
        try:
            return self.version_file.read_text(encoding="utf-8").strip() or None
        except OSError:
            return None

    def write_current_version(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.version_file.write_text(PLUGIN_VERSION, encoding="utf-8")

    def needs_backup(self) -> bool:
        return self.get_stored_version() != PLUGIN_VERSION

    def create_backup_sync(self) -> str:
        """Dump one schema and validate its archive before publishing it.

        Passwords are passed via the child environment, not process arguments.
        pg_dump/pg_restore must be installed and compatible with the PG server.
        """
        if not self.dsn:
            raise RuntimeError("PostgreSQL DSN is required for backup")
        dump = shutil.which("pg_dump")
        restore = shutil.which("pg_restore")
        if not dump or not restore:
            raise RuntimeError("PostgreSQL backup requires pg_dump and pg_restore on PATH")
        backup_dir = self.data_dir / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=".pg-backup-", suffix=".tmp", dir=backup_dir)
        os.close(fd)
        temp_path = Path(temp_name)
        destination = backup_dir / f"postgres-{datetime.now(timezone.utc):%Y%m%dT%H%M%S-%fZ}.dump"
        env = os.environ.copy()
        parsed = urlsplit(self.dsn)
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            temp_path.unlink(missing_ok=True)
            raise ValueError("PostgreSQL backup requires a postgresql:// URI")
        netloc = parsed.netloc
        if "@" in netloc:
            userinfo, host = netloc.rsplit("@", 1)
            username, separator, password = userinfo.partition(":")
            if separator:
                env["PGPASSWORD"] = unquote(password)
            netloc = f"{username}@{host}"
        params = []
        for key, value in parse_qsl(parsed.query, keep_blank_values=True):
            if key.lower() == "password":
                env["PGPASSWORD"] = value
            elif key.lower() == "sslpassword":
                env["PGSSLPASSWORD"] = value
            else:
                params.append((key, value))
        safe_dsn = urlunsplit((parsed.scheme, netloc, parsed.path, urlencode(params), ""))
        try:
            dump_result = subprocess.run(
                [dump, "--format=custom", "--no-owner", "--no-acl", "--no-password",
                 "--dbname", safe_dsn, "--schema", self.schema, "--file", str(temp_path)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=1800,
            )
            if dump_result.returncode:
                raise RuntimeError(f"pg_dump failed (exit {dump_result.returncode})")
            validation = subprocess.run(
                [restore, "--list", str(temp_path)],
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120,
            )
            if validation.returncode or temp_path.stat().st_size == 0:
                raise RuntimeError("pg_restore could not validate the backup archive")
            temp_path.replace(destination)
            return str(destination)
        finally:
            temp_path.unlink(missing_ok=True)

    async def create_backup(self) -> str:
        return await asyncio.to_thread(self.create_backup_sync)

    async def backup_if_needed_async(self, existing_data: bool = True) -> str | None:
        if not self.needs_backup():
            return None
        return await self.create_backup() if existing_data else None

    async def cleanup_old_backups(self, keep_days: int) -> None:
        cutoff = time.time() - max(1, keep_days) * 86400
        backup_dir = self.data_dir / "backups"
        for path in backup_dir.glob("postgres-*.dump"):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError as exc:
                logger.warning(f"清理旧 PostgreSQL 备份失败: {exc}")

    @staticmethod
    def list_backups(data_dir: str) -> list[dict]:
        result = []
        for path in sorted((Path(data_dir) / "backups").glob("postgres-*.dump"), reverse=True):
            try:
                stat = path.stat()
                result.append({"name": path.name, "directory": str(path.parent),
                               "files": [path.name], "file_count": 1,
                               "size": stat.st_size, "backup_unix_time": stat.st_mtime})
            except OSError:
                continue
        return result


__all__ = ["BackupManager", "PLUGIN_VERSION"]
