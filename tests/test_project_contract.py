"""Repository contracts for version and deployment configuration."""
import ast
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_version_is_consistent():
    metadata = yaml.safe_load((ROOT / "metadata.yaml").read_text(encoding="utf-8"))
    main = ast.parse((ROOT / "main.py").read_text(encoding="utf-8"))
    register = next(d for c in main.body if isinstance(c, ast.ClassDef) for d in c.decorator_list
                    if isinstance(d, ast.Call) and getattr(d.func, "id", None) == "register")
    assert register.args[3].value == metadata["version"]
    from ama_memory_test_plugin.core.managers.backup_manager import PLUGIN_VERSION
    assert PLUGIN_VERSION == metadata["version"]


def test_schema_and_pages_exist():
    schema = json.loads((ROOT / "_conf_schema.json").read_text(encoding="utf-8"))
    assert "pg_dsn" in schema["database_settings"]["items"]
    assert (ROOT / "pages/dashboard/index.html").is_file()


def test_python_files_compile():
    for folder in ("core", "storage"):
        for path in (ROOT / folder).rglob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
