"""The package installs one top-level name and declares what it imports."""

import ast
import sys
import tomllib
from pathlib import Path

import kinexon_handball_api

ROOT = Path(__file__).resolve().parents[1]
# import name -> distribution name, where they differ
DISTRIBUTIONS = {"dateutil": "python-dateutil", "yaml": "pyyaml"}
OWN = {"kinexon_handball_api"}
OPTIONAL = {"socketio"}  # the extra "websocket", imported on use


def _third_party_imports() -> set[str]:
    found: set[str] = set()
    for path in (ROOT / "src").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return found - set(sys.stdlib_module_names) - OWN - OPTIONAL


def test_every_import_is_a_declared_dependency() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    declared = {
        dep.split(">")[0].split("=")[0].split("[")[0].strip().lower()
        for dep in project["project"]["dependencies"]
    }
    needed = {DISTRIBUTIONS.get(name, name).lower() for name in _third_party_imports()}
    assert needed <= declared, f"undeclared: {sorted(needed - declared)}"


def test_src_holds_one_package() -> None:
    packages = [
        p.name
        for p in (ROOT / "src").iterdir()
        if p.is_dir() and not p.name.endswith(".egg-info") and p.name != "__pycache__"
    ]
    assert packages == ["kinexon_handball_api"]


def test_unexpected_status_is_public() -> None:
    error = kinexon_handball_api.UnexpectedStatus(404, b"missing")
    assert error.status_code == 404  # noqa: PLR2004
