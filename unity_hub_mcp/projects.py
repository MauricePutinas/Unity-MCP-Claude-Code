"""Projekt- & Dateischicht: Hub-Recents (projects-v1.json), Projekt-Metadaten,
Packages/manifest.json, EditorBuildSettings-Szenen, Hub-Registrierung.

Sicherheitsklassifizierung (aus der Recherche):
- manifest.json / projects-v1.json  -> striktes JSON, sicher direkt editierbar.
- ProjectVersion.txt                -> nur LESEN (Unity/Hub besitzen die Datei).
- *.asset / *.unity (YAML)          -> nur LESEN bzw. nur über Editor-API ändern.
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Optional

from .core import make_backup, read_json, write_json_atomic
from .process import find_processes

_PV_VER = re.compile(r"^m_EditorVersion:\s*(.+?)\s*$", re.M)
_PV_REV = re.compile(r"^m_EditorVersionWithRevision:\s*(\S+)\s*\((\w+)\)", re.M)
_PS_SCALAR = {
    "productName": re.compile(r"^\s*productName:\s*(.*?)\s*$", re.M),
    "companyName": re.compile(r"^\s*companyName:\s*(.*?)\s*$", re.M),
    "bundleVersion": re.compile(r"^\s*bundleVersion:\s*(.*?)\s*$", re.M),
}


def is_unity_project(path: Path) -> bool:
    return (path / "Assets").is_dir() and (path / "ProjectSettings").is_dir()


def read_project_version(project: Path) -> dict:
    pv = project / "ProjectSettings" / "ProjectVersion.txt"
    info = {"editor_version": None, "changeset": None}
    try:
        text = pv.read_text(encoding="utf-8")
        m = _PV_VER.search(text)
        if m:
            info["editor_version"] = m.group(1)
        m = _PV_REV.search(text)
        if m:
            info["changeset"] = m.group(2)
    except OSError:
        pass
    return info


def read_project_settings_scalars(project: Path) -> dict:
    out = {"productName": None, "companyName": None, "bundleVersion": None}
    f = project / "ProjectSettings" / "ProjectSettings.asset"
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
        for k, rx in _PS_SCALAR.items():
            m = rx.search(text)
            if m:
                out[k] = m.group(1)
    except OSError:
        pass
    return out


def read_build_scenes(project: Path) -> list[dict]:
    """Parst die Szenenliste aus EditorBuildSettings.asset (YAML, nur lesen)."""
    f = project / "ProjectSettings" / "EditorBuildSettings.asset"
    scenes = []
    try:
        text = f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return scenes
    # Einfache, robuste Zeilen-Extraktion der m_Scenes-Einträge
    cur = {}
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("- enabled:"):
            if cur:
                scenes.append(cur)
            cur = {"enabled": s.split(":", 1)[1].strip() in ("1", "true", "True")}
        elif s.startswith("path:") and cur is not None:
            cur["path"] = s.split(":", 1)[1].strip()
        elif s.startswith("guid:") and cur is not None:
            cur["guid"] = s.split(":", 1)[1].strip()
    if cur:
        scenes.append(cur)
    return [sc for sc in scenes if "path" in sc]


def read_manifest(project: Path) -> Optional[dict]:
    return read_json(project / "Packages" / "manifest.json")


def list_packages(project: Path) -> dict:
    man = read_manifest(project)
    if not isinstance(man, dict):
        return {"ok": False, "error": "manifest.json nicht lesbar."}
    deps = man.get("dependencies", {})
    return {
        "ok": True,
        "count": len(deps),
        "dependencies": deps,
        "scopedRegistries": man.get("scopedRegistries", []),
        "testables": man.get("testables", []),
    }


def add_package(settings, project: Path, name: str, version: str) -> dict:
    path = project / "Packages" / "manifest.json"
    man = read_json(path)
    if not isinstance(man, dict):
        return {"ok": False, "error": "manifest.json nicht lesbar."}
    deps = man.setdefault("dependencies", {})
    old = deps.get(name)
    deps[name] = version
    backup = write_json_atomic(path, man, settings.backups_dir)
    return {"ok": True, "package": name, "version": version, "previous": old,
            "backup": str(backup) if backup else None,
            "note": "Unity löst beim nächsten Öffnen/Fokus neu auf (packages-lock.json)."}


def remove_package(settings, project: Path, name: str) -> dict:
    path = project / "Packages" / "manifest.json"
    man = read_json(path)
    if not isinstance(man, dict):
        return {"ok": False, "error": "manifest.json nicht lesbar."}
    deps = man.get("dependencies", {})
    if name not in deps:
        return {"ok": False, "error": f"Paket '{name}' ist keine direkte Abhängigkeit."}
    removed = deps.pop(name)
    backup = write_json_atomic(path, man, settings.backups_dir)
    return {"ok": True, "package": name, "removed_version": removed,
            "backup": str(backup) if backup else None}


def get_project_info(settings, project: Path) -> dict:
    if not is_unity_project(project):
        return {"ok": False, "error": f"'{project}' ist kein Unity-Projekt "
                "(Assets/ + ProjectSettings/ fehlen)."}
    ver = read_project_version(project)
    scalars = read_project_settings_scalars(project)
    pkgs = list_packages(project)
    scenes = read_build_scenes(project)
    size = None
    try:
        size = sum(f.stat().st_size for f in (project / "Assets").rglob("*") if f.is_file())
    except OSError:
        pass
    return {
        "ok": True,
        "path": str(project),
        "editor_version": ver["editor_version"],
        "changeset": ver["changeset"],
        "productName": scalars["productName"],
        "companyName": scalars["companyName"],
        "bundleVersion": scalars["bundleVersion"],
        "package_count": pkgs.get("count"),
        "scene_count": len(scenes),
        "scenes": scenes,
        "assets_size_bytes": size,
    }


# --- Hub-Recents (projects-v1.json) ----------------------------------------
def _hub_running() -> bool:
    return len(find_processes("Unity Hub")) > 0


def list_recent_projects(settings) -> dict:
    data = read_json(settings.hub_config_files["projects"])
    if not isinstance(data, dict):
        return {"ok": True, "count": 0, "projects": []}
    items = []
    for path, e in (data.get("data") or {}).items():
        if not isinstance(e, dict):
            continue
        items.append({
            "path": path,
            "title": e.get("title"),
            "version": e.get("version"),
            "changeset": e.get("changeset"),
            "buildTarget": e.get("buildTarget"),
            "renderPipeline": e.get("renderPipeline"),
            "isFavorite": e.get("isFavorite"),
            "lastModified": e.get("lastModified"),
            "sizeInBytes": e.get("sizeInBytes"),
        })
    items.sort(key=lambda x: x.get("lastModified") or 0, reverse=True)
    return {"ok": True, "count": len(items), "projects": items}


def register_project_in_hub(settings, project: Path, force_hub_running: bool = False) -> dict:
    if not is_unity_project(project):
        return {"ok": False, "error": f"'{project}' ist kein Unity-Projekt."}
    if _hub_running() and not force_hub_running:
        return {"ok": False, "error": "Unity Hub läuft — es würde die Änderung beim "
                "Beenden überschreiben. Hub schließen oder force_hub_running=true setzen.",
                "hub_running": True}
    path_key = str(project)
    cfg = settings.hub_config_files["projects"]
    data = read_json(cfg)
    if not isinstance(data, dict):
        data = {"schema_version": "v1", "data": {}}
    data.setdefault("data", {})
    ver = read_project_version(project)
    entry = data["data"].get(path_key, {})
    entry.update({
        "title": entry.get("title") or project.name,
        "lastModified": int(time.time() * 1000),
        "isCustomEditor": entry.get("isCustomEditor", False),
        "path": path_key,
        "containingFolderPath": str(project.parent),
        "version": ver["editor_version"] or entry.get("version"),
        "architecture": entry.get("architecture", "x86_64"),
        "changeset": ver["changeset"] or entry.get("changeset"),
        "isFavorite": entry.get("isFavorite", False),
    })
    data["data"][path_key] = entry
    backup = write_json_atomic(cfg, data, settings.backups_dir)
    return {"ok": True, "registered": path_key, "version": entry["version"],
            "backup": str(backup) if backup else None}


def unregister_project_from_hub(settings, project: Path,
                                force_hub_running: bool = False) -> dict:
    if _hub_running() and not force_hub_running:
        return {"ok": False, "error": "Unity Hub läuft — bitte schließen oder "
                "force_hub_running=true.", "hub_running": True}
    cfg = settings.hub_config_files["projects"]
    data = read_json(cfg)
    key = str(project)
    if not isinstance(data, dict) or key not in (data.get("data") or {}):
        return {"ok": False, "error": "Projekt ist nicht in der Hub-Liste."}
    data["data"].pop(key)
    backup = write_json_atomic(cfg, data, settings.backups_dir)
    return {"ok": True, "unregistered": key, "backup": str(backup) if backup else None}


def set_project_favorite(settings, project: Path, favorite: bool,
                         force_hub_running: bool = False) -> dict:
    if _hub_running() and not force_hub_running:
        return {"ok": False, "error": "Unity Hub läuft — bitte schließen oder "
                "force_hub_running=true.", "hub_running": True}
    cfg = settings.hub_config_files["projects"]
    data = read_json(cfg)
    key = str(project)
    if not isinstance(data, dict) or key not in (data.get("data") or {}):
        return {"ok": False, "error": "Projekt ist nicht in der Hub-Liste."}
    data["data"][key]["isFavorite"] = bool(favorite)
    backup = write_json_atomic(cfg, data, settings.backups_dir)
    return {"ok": True, "path": key, "isFavorite": bool(favorite),
            "backup": str(backup) if backup else None}
