"""Wrapper um die Unity-Hub-CLI  ( "Unity Hub.exe" -- --headless <cmd> ).

Verifiziert per direkter Messung (Hub 3.18). Die Hub-CLI kann NUR:
  editors | install-path | install | install-modules
Es gibt KEIN Projekt-Öffnen/Erstellen über die Hub-CLI — das läuft über die
Unity-Editor-CLI (siehe editor_cli.py) bzw. Deep-Links/Dateischicht.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from .core import RunResult, run_capture

_INSTALLED_RE = re.compile(r"^(?P<version>\S+)\s+installed at\s+(?P<path>.+?)\s*$", re.I)


def _hub_args(parts: list[str]) -> list[str]:
    return ["--", "--headless", *parts]


def run_hub(settings, parts: list[str], timeout: Optional[int] = None) -> RunResult:
    return run_capture(
        settings.hub_exe,
        _hub_args(parts),
        timeout=timeout or settings.hub_cli_timeout,
    )


def hub_help(settings) -> dict:
    r = run_hub(settings, ["help"])
    return {**r.as_dict(), "help": r.stdout.strip()}


def _try_json(text: str):
    text = text.strip()
    if not text:
        return None
    # Hub schreibt teils eine Leerzeile / Logzeilen vor das JSON -> erstes '{' oder '[' suchen
    for opener in ("[", "{"):
        idx = text.find(opener)
        if idx != -1:
            try:
                return json.loads(text[idx:])
            except json.JSONDecodeError:
                continue
    return None


def list_installed(settings) -> dict:
    """Installierte Editoren. Textparsing ist zuverlässig; JSON wird best effort ergänzt."""
    r = run_hub(settings, ["editors", "--installed"])
    editors = []
    for line in r.stdout.splitlines():
        m = _INSTALLED_RE.match(line.strip())
        if m:
            editors.append({"version": m.group("version"), "path": m.group("path")})
    rj = run_hub(settings, ["editors", "--installed", "--json"])
    raw_json = _try_json(rj.stdout)
    return {
        "ok": r.ok,
        "count": len(editors),
        "editors": editors,
        "raw_json": raw_json,
        "exit_code": r.exit_code,
        "stderr": r.stderr.strip(),
    }


def list_releases(settings) -> dict:
    """Von Unity beworbene, installierbare Releases (Online-Abruf; kann dauern)."""
    r = run_hub(settings, ["editors", "--releases", "--json"], timeout=max(settings.hub_cli_timeout, 180))
    data = _try_json(r.stdout)
    versions = []
    if isinstance(data, list):
        versions = data
    elif isinstance(data, dict):
        versions = list(data.keys())
    else:
        # Textfallback
        versions = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    return {"ok": r.ok, "count": len(versions), "releases": versions[:500],
            "exit_code": r.exit_code, "stderr": r.stderr.strip()}


def list_all(settings) -> dict:
    r = run_hub(settings, ["editors", "--json"], timeout=max(settings.hub_cli_timeout, 180))
    return {"ok": r.ok, "raw_json": _try_json(r.stdout), "stdout": r.stdout.strip(),
            "exit_code": r.exit_code, "stderr": r.stderr.strip()}


def get_install_path(settings) -> dict:
    r = run_hub(settings, ["install-path", "--get"])
    return {"ok": r.ok, "install_path": r.stdout.strip(), "exit_code": r.exit_code,
            "stderr": r.stderr.strip()}


def set_install_path(settings, path: str) -> dict:
    r = run_hub(settings, ["install-path", "--set", path])
    return {"ok": r.ok, "install_path": path, "stdout": r.stdout.strip(),
            "exit_code": r.exit_code, "stderr": r.stderr.strip()}


def add_editor(settings, editor_path: str) -> dict:
    """Bindet einen bereits vorhandenen Editor unter `editor_path` in den Hub ein."""
    r = run_hub(settings, ["editors", "--add", editor_path])
    return {"ok": r.ok, "stdout": r.stdout.strip(), "exit_code": r.exit_code,
            "stderr": r.stderr.strip()}


# --- Lang laufende Operationen als Hintergrund-Jobs -------------------------
def start_install_editor(settings, jobs, version: str, changeset: Optional[str] = None,
                         modules: Optional[list[str]] = None,
                         child_modules: bool = False) -> str:
    parts = ["install", "--version", version]
    if changeset:
        parts += ["--changeset", changeset]
    for m in (modules or []):
        parts += ["--module", m]
    if child_modules:
        parts += ["--childModules"]
    return jobs.start("install-editor", settings.hub_exe, _hub_args(parts),
                      timeout=None, label=f"install {version}")


def start_install_modules(settings, jobs, version: str, modules: list[str],
                          child_modules: bool = False) -> str:
    parts = ["install-modules", "--version", version]
    for m in modules:
        parts += ["--module", m]
    if child_modules:
        parts += ["--childModules"]
    return jobs.start("install-modules", settings.hub_exe, _hub_args(parts),
                      timeout=None, label=f"modules {version}: {','.join(modules)}")
