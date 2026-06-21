"""Game-Authoring: C#-Skripte & Text-Assets in ein Projekt schreiben/lesen.

Das ist der Motor für „Game from scratch": Claude generiert MonoBehaviours und
Assets direkt in Assets/, der Szenenbauer (scene_builder.py) hängt sie an
GameObjects. Alle Schreibziele werden auf das Projektverzeichnis begrenzt.
"""
from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Optional

from .core import is_sensitive_hub_file, make_backup


def _safe_target(project: Path, rel_path: str) -> Path:
    """Löst project/rel_path auf und stellt sicher, dass es INNERHALB des Projekts bleibt."""
    project = project.resolve()
    target = (project / rel_path).resolve()
    try:
        target.relative_to(project)
    except ValueError:
        raise ValueError(f"Zielpfad verlässt das Projektverzeichnis: {rel_path}")
    return target


def write_script(settings, project: Path, rel_path: str, content: str) -> dict:
    """Schreibt eine C#-Datei (z.B. 'Assets/Scripts/PlayerController.cs'). Backup bei Existenz."""
    if not rel_path.lower().endswith(".cs"):
        return {"ok": False, "error": "rel_path muss auf .cs enden (C#-Skript)."}
    return _write(settings, project, rel_path, content, kind="script")


def write_text_asset(settings, project: Path, rel_path: str, content: str) -> dict:
    """Schreibt eine beliebige Textdatei ins Projekt (JSON, .asmdef, .shader, .txt …)."""
    return _write(settings, project, rel_path, content, kind="asset")


def _write(settings, project: Path, rel_path: str, content: str, kind: str) -> dict:
    try:
        target = _safe_target(project, rel_path)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    existed = target.exists()
    backup = make_backup(target, settings.backups_dir) if existed else None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return {"ok": True, "path": str(target), "kind": kind, "bytes": len(content.encode("utf-8")),
            "overwritten": existed, "backup": str(backup) if backup else None,
            "note": "Unity importiert/kompiliert beim nächsten Editor-Fokus oder batchmode-Lauf."}


def read_project_file(project: Path, rel_path: str, max_bytes: int = 200_000) -> dict:
    try:
        target = _safe_target(project, rel_path)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if is_sensitive_hub_file(target):  # sensible Hub-Dateien nie ausgeben
        return {"ok": False, "error": f"Sensible Datei wird nicht gelesen: {target.name}"}
    if not target.exists():
        return {"ok": False, "error": f"Datei nicht gefunden: {rel_path}"}
    data = target.read_bytes()[:max_bytes]
    return {"ok": True, "path": str(target), "truncated": target.stat().st_size > max_bytes,
            "content": data.decode("utf-8", "replace")}


def list_project_assets(project: Path, subdir: str = "Assets", pattern: str = "*",
                        limit: int = 300) -> dict:
    try:
        base = _safe_target(project, subdir)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if not base.exists():
        return {"ok": False, "error": f"Verzeichnis nicht gefunden: {subdir}"}
    files = []
    for p in base.rglob("*"):
        if p.is_file() and p.suffix != ".meta" and fnmatch.fnmatch(p.name, pattern):
            files.append({"path": str(p.relative_to(project.resolve())).replace("\\", "/"),
                          "size": p.stat().st_size})
            if len(files) >= limit:
                break
    return {"ok": True, "count": len(files), "base": subdir, "files": files}


def import_external_asset(settings, project: Path, source_path: str, dest_rel: str) -> dict:
    """Kopiert eine externe Datei (3D-Modell, Textur, Audio …) nach dest_rel unter Assets/.
    Unity importiert sie beim nächsten Editor-Lauf; Feintuning via configure_asset_import."""
    import shutil
    src = Path(source_path)
    if not src.exists() or not src.is_file():
        return {"ok": False, "error": f"Quelldatei nicht gefunden: {source_path}"}
    if not dest_rel.replace("\\", "/").startswith("Assets/"):
        return {"ok": False, "error": "dest_rel muss unter 'Assets/' liegen."}
    try:
        target = _safe_target(project, dest_rel)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    existed = target.exists()
    backup = make_backup(target, settings.backups_dir) if existed else None
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, target)
    return {"ok": True, "path": str(target), "imported_from": str(src),
            "overwritten": existed, "backup": str(backup) if backup else None,
            "note": "Wird beim nächsten Editor-Lauf importiert."}


def create_folder(project: Path, rel_path: str) -> dict:
    try:
        target = _safe_target(project, rel_path)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    target.mkdir(parents=True, exist_ok=True)
    return {"ok": True, "path": str(target)}


def delete_asset(settings, project: Path, rel_path: str) -> dict:
    """Löscht eine Asset-Datei (+ .meta) nach Backup."""
    try:
        target = _safe_target(project, rel_path)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    if not target.exists():
        return {"ok": False, "error": f"Datei nicht gefunden: {rel_path}"}
    backup = make_backup(target, settings.backups_dir)
    deleted = []
    for p in (target, Path(str(target) + ".meta")):
        try:
            if p.exists():
                p.unlink()
                deleted.append(str(p))
        except OSError:
            pass
    return {"ok": True, "deleted": deleted, "backup": str(backup) if backup else None}
