"""unityhub://-Deep-Links als Brücke zu GUI-Workflows (Install, Neues-Projekt-UI,
Package-Manager-Install). Verifizierte Formate aus der Recherche.
"""
from __future__ import annotations

import os
import subprocess

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


def _open(link: str) -> dict:
    if not link.startswith("unityhub://"):
        return {"ok": False, "error": "Nur unityhub://-Links sind erlaubt."}
    try:
        # 'start' löst den Protokoll-Handler (Unity Hub) auf
        subprocess.Popen(["cmd", "/c", "start", "", link], creationflags=_CREATE_NO_WINDOW)
        return {"ok": True, "deep_link": link, "note": "An Unity Hub übergeben (GUI)."}
    except Exception as e:
        return {"ok": False, "error": str(e), "deep_link": link}


def open_link(link: str) -> dict:
    return _open(link)


def install_editor(version: str, changeset: str) -> dict:
    return _open(f"unityhub://{version}/{changeset}")


def open_create_project_ui() -> dict:
    return _open("unityhub://editor/project/new")


def install_package_ui(package_and_version: str) -> dict:
    return _open(f"unityhub://editor/package-manager/install/{package_and_version}")
