"""Erkennung & Nutzung der NEUEN, eigenständigen `unity`-CLI (Hub 3.18+).

Diese CLI kann (anders als die deprecated Hub-CLI) Projekte öffnen/verwalten und
hat dokumentierte Exit-Codes + JSON-Ausgabe. Sie ist NICHT garantiert installiert
— alle Funktionen prüfen das und liefern sonst eine klare Meldung. Pfad wird zur
Laufzeit aufgelöst (offiziell kein fester Windows-Pfad dokumentiert).
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Optional

from .core import run_capture


def detect(settings) -> Optional[Path]:
    # 1) explizite Konfiguration
    env = os.environ.get("UNITY_CLI_PATH")
    if env and Path(env).exists():
        return Path(env)
    # 2) PATH
    found = shutil.which("unity")
    if found:
        return Path(found)
    # 3) typische Orte rund um den Hub / lokale Installer
    candidates = [
        settings.hub_exe.parent / "unity.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "unity" / "unity.exe",
        Path(os.environ.get("USERPROFILE", "")) / ".unity" / "bin" / "unity.exe",
    ]
    for c in candidates:
        try:
            if c.exists():
                return c
        except OSError:
            continue
    return None


def status(settings) -> dict:
    exe = detect(settings)
    if not exe:
        return {"ok": True, "available": False,
                "note": "Neue 'unity'-CLI nicht gefunden. Fallback: Hub-CLI + Editor-CLI."}
    r = run_capture(exe, ["--version"], timeout=30)
    return {"ok": True, "available": True, "path": str(exe),
            "version": r.stdout.strip() or r.stderr.strip()}


def open_project(settings, project_path: str) -> dict:
    exe = detect(settings)
    if not exe:
        return {"ok": False, "available": False,
                "error": "Neue 'unity'-CLI nicht installiert — nutze open_project (Editor-CLI)."}
    r = run_capture(exe, ["open", project_path], timeout=settings.hub_cli_timeout)
    return {"ok": r.ok, "available": True, **r.as_dict()}


def editors_json(settings) -> dict:
    exe = detect(settings)
    if not exe:
        return {"ok": False, "available": False, "error": "Neue 'unity'-CLI nicht installiert."}
    r = run_capture(exe, ["editors", "--installed", "--json"], timeout=settings.hub_cli_timeout)
    return {"ok": r.ok, "available": True, "stdout": r.stdout.strip(),
            "exit_code": r.exit_code}
