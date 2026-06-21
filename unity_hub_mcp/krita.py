"""Krita-Bridge (begrenzt — ehrlich).

Krita ist KEIN zuverlässiger Headless-Generator (Skript-Lauf öffnet GUI; kritarunner hat
Windows-Macken). Sinnvolle MCP-Rolle: (a) `.kra`→PNG/Sprite-Konvertierung, (b) Krita auf einer
Vorlage öffnen, damit der Mensch poliert, danach das Ergebnis re-importieren. Für headless-2D ist
Blender der bessere Weg.
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from .core import run_capture
from .process import launch_detached


def available(settings) -> bool:
    return bool(settings.krita_exe and settings.krita_exe.exists())


def export_kra(settings, kra_path: str, out_path: str) -> dict:
    """Konvertiert eine .kra (oder .psd/.tiff …) in PNG/JPG (Endung von out_path). Mit Retry +
    Datei-Existenz-Prüfung (Krita-`--export` ist unter Windows gelegentlich instabil)."""
    if not available(settings):
        return {"ok": False, "error": "Krita nicht gefunden. KRITA_EXE setzen."}
    if not Path(kra_path).exists():
        return {"ok": False, "error": f"Quelle fehlt: {kra_path}"}
    out = Path(out_path)
    for _ in range(2):
        run_capture(settings.krita_exe, [kra_path, "--export", "--export-filename", out_path],
                    timeout=120, filter_stderr=False)
        if out.exists() and out.stat().st_size > 0:
            return {"ok": True, "out": out_path, "size": out.stat().st_size}
    return {"ok": False, "error": "Export ergab keine Datei (Krita-Windows-Instabilität).",
            "out": out_path}


def run_script(settings, script_source: str, function: str = "main",
               args: Optional[list] = None) -> dict:
    """Führt ein Krita-Python-Skript via kritarunner aus (best-effort). Skript wird nach
    %APPDATA%/krita/pykrita/ gelegt; Aufruf per Modulname (ohne .py)."""
    if not available(settings):
        return {"ok": False, "error": "Krita nicht gefunden."}
    runner = settings.krita_exe.parent / "kritarunner.exe"
    if not runner.exists():
        return {"ok": False, "error": "kritarunner.exe nicht gefunden — Headless-Skripte nicht möglich."}
    pykrita = Path(os.environ.get("APPDATA", str(Path.home()))) / "krita" / "pykrita"
    pykrita.mkdir(parents=True, exist_ok=True)
    mod = f"mcp_krita_{datetime.now():%H%M%S}_{uuid.uuid4().hex[:4]}"
    (pykrita / f"{mod}.py").write_text(script_source, encoding="utf-8")
    cmd = ["-s", mod, "-f", function] + [str(a) for a in (args or [])]
    r = run_capture(runner, cmd, timeout=180, filter_stderr=False)
    return {"ok": r.ok, "exit_code": r.exit_code, "stdout": (r.stdout or "")[-1200:],
            "module": mod, "note": "Krita-Headless ist fragil; bei Problemen GUI-Weg nutzen."}


def open_for_editing(settings, file_path: Optional[str] = None) -> dict:
    """Öffnet Krita (GUI) — für den Hand-Polish-Workflow. Optional eine Datei laden."""
    if not available(settings):
        return {"ok": False, "error": "Krita nicht gefunden."}
    args = [file_path] if file_path else []
    pid = launch_detached(settings.krita_exe, args)
    return {"ok": True, "pid": pid, "note": "Krita-GUI gestartet. Nach dem Speichern als .kra "
            "mit krita_export nach PNG konvertieren und in Unity importieren."}
