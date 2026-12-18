"""OPIP advises only. Nothing in the application may be able to reach a cluster."""

import ast
from pathlib import Path

import app as application
from app.main import create_app

CLIENTS = {
    "aiohttp",
    "ftplib",
    "http.client",
    "httpx",
    "kubernetes",
    "openshift",
    "paramiko",
    "requests",
    "subprocess",
    "urllib.request",
    "urllib3",
    "websockets",
}


def test_no_module_imports_a_client() -> None:
    files = list(Path(application.__file__).parent.rglob("*.py"))
    assert len(files) > 50
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or "", *(f"{node.module}.{a.name}" for a in node.names)]
            for name in names:
                parts = name.split(".")
                assert not CLIENTS & {parts[0], ".".join(parts[:2])}, f"{file.name}: {name}"


def test_recommendations_can_only_be_calculated_read_and_deleted() -> None:
    paths = create_app().openapi()["paths"]
    changes = {
        (method, path)
        for path, methods in paths.items()
        if "/optimization" in path
        for method in methods
        if method != "get"
    }
    assert changes == {
        ("post", "/api/v1/optimization/runs"),
        ("delete", "/api/v1/optimization/runs/{run_id}"),
    }
