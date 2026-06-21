"""Lesen/Schreiben der Unity-Hub-Einstellungen (user-settings.json u.a.)."""
from __future__ import annotations

from .core import read_json, write_json_atomic


def get_hub_settings(settings) -> dict:
    data = read_json(settings.hub_config_files["user_settings"])
    return {"ok": data is not None, "settings": data}


def get_hub_info(settings) -> dict:
    return {"ok": True,
            "hub_info": read_json(settings.hub_config_files["hub_info"]),
            "default_project_dir": _default_dir(settings)}


def _default_dir(settings):
    j = read_json(settings.hub_config_files["project_dir"])
    return j.get("directoryPath") if isinstance(j, dict) else None


def get_default_project_dir(settings) -> dict:
    return {"ok": True, "directoryPath": _default_dir(settings)}


def set_default_project_dir(settings, directory: str) -> dict:
    cfg = settings.hub_config_files["project_dir"]
    backup = write_json_atomic(cfg, {"directoryPath": directory}, settings.backups_dir)
    return {"ok": True, "directoryPath": directory,
            "backup": str(backup) if backup else None}


def update_hub_setting(settings, key_path: str, value) -> dict:
    """Setzt einen (ggf. verschachtelten, per '.' getrennten) Schlüssel in user-settings.json."""
    cfg = settings.hub_config_files["user_settings"]
    data = read_json(cfg)
    if not isinstance(data, dict):
        return {"ok": False, "error": "user-settings.json nicht lesbar."}
    parts = key_path.split(".")
    node = data
    for p in parts[:-1]:
        nxt = node.get(p)
        if not isinstance(nxt, dict):
            nxt = {}
            node[p] = nxt
        node = nxt
    old = node.get(parts[-1])
    node[parts[-1]] = value
    backup = write_json_atomic(cfg, data, settings.backups_dir)
    return {"ok": True, "key": key_path, "old": old, "new": value,
            "backup": str(backup) if backup else None,
            "note": "Wirksam nach Neustart von Unity Hub."}
