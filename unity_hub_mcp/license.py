"""Lizenz-Hilfen (sicher, ohne Passwort-Handling).

Bewusst KEIN Serial-/Passwort-Tool: Online-Sign-in/Serial-Aktivierung erfolgt im
Hub-GUI (oder via computer-use). Hier nur: Status (read-only), manuelle
Aktivierungsdatei (.alf) erzeugen und Lizenzdatei (.ulf) anwenden.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .core import run_capture
from .editor_cli import resolve_editor_exe


def client_path(settings) -> Optional[Path]:
    p = settings.hub_exe.parent / "UnityLicensingClient_V1" / "Unity.Licensing.Client.exe"
    return p if p.exists() else None


def status(settings) -> dict:
    """Best-effort Lizenzstatus über den Unity Licensing Client (read-only).

    Nutzt '--showEntitlements' (gewährte Lizenzen, '...and exit'); fällt bei leerer
    Ausgabe auf '--help' zurück.
    """
    exe = client_path(settings)
    if not exe:
        return {"ok": False, "error": "Unity.Licensing.Client.exe nicht gefunden."}
    r = run_capture(exe, ["--showEntitlements"], timeout=45)
    out = (r.stdout or "").strip()
    if not out:
        h = run_capture(exe, ["--help"], timeout=20)
        return {"ok": True, "client": str(exe), "entitlements": None,
                "help": (h.stdout or h.stderr).strip()[:3000]}
    return {"ok": True, "client": str(exe), "exit_code": r.exit_code,
            "entitlements": out[:4000]}


def create_manual_activation_file(settings, version: Optional[str] = None) -> dict:
    """Erzeugt eine .alf-Aktivierungsanfrage (zum Hochladen auf license.unity3d.com)."""
    exe = resolve_editor_exe(settings, version)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    out_dir = settings.data_dir / "license"
    out_dir.mkdir(parents=True, exist_ok=True)
    log = out_dir / "createalf.log"
    r = run_capture(exe, ["-batchmode", "-createManualActivationFile", "-logFile", str(log)],
                    timeout=180, cwd=out_dir)
    alf = sorted(out_dir.glob("*.alf"), key=lambda p: p.stat().st_mtime, reverse=True)
    return {"ok": bool(alf), "alf_file": str(alf[0]) if alf else None,
            "log": str(log), "exit_code": r.exit_code,
            "next_step": "Datei auf https://license.unity3d.com hochladen, .ulf herunterladen, "
                         "dann apply_license_file aufrufen."}


def apply_license_file(settings, ulf_path: str, version: Optional[str] = None) -> dict:
    """Wendet eine .ulf-Lizenzdatei an (manuelle Aktivierung Schritt 3)."""
    exe = resolve_editor_exe(settings, version)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    if not Path(ulf_path).exists():
        return {"ok": False, "error": f".ulf nicht gefunden: {ulf_path}"}
    log = settings.data_dir / "license" / "applyulf.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    r = run_capture(exe, ["-batchmode", "-manualLicenseFile", ulf_path, "-logFile", str(log)],
                    timeout=180)
    return {"ok": r.exit_code in (0, None), "exit_code": r.exit_code, "log": str(log)}
