"""Kern-Infrastruktur: Prozess-Runner, Logging, Backups, Pfad-Sicherheit.

Der Prozess-Runner kapselt die zentrale Erkenntnis aus der Analyse:
Unity Hub ist ein GUI-Subsystem-Electron-Binary. Sein stdout kommt NUR über
echte Pipes an, und sein stderr ist voller harmloser Chromium-/Electron-
Meldungen (Cache, GPU, Quota), die bei Exit-Code 0 KEIN Fehler sind. Diese
werden hier herausgefiltert.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Iterable, Optional, Sequence

# Windows: Prozess ohne sichtbares Konsolenfenster starten
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0

# ---------------------------------------------------------------------------
# stderr-Rausch-Filter für Unity-Hub (Electron/Chromium-Meldungen)
# ---------------------------------------------------------------------------
_HUB_STDERR_NOISE = [
    re.compile(r"disk_cache", re.I),
    re.compile(r"gpu_disk_cache", re.I),
    re.compile(r"Unable to move the cache", re.I),
    re.compile(r"Unable to create cache", re.I),
    re.compile(r"Gpu Cache Creation failed", re.I),
    re.compile(r"quota_database", re.I),
    re.compile(r"Could not open the quota database", re.I),
    re.compile(r"Failed to reset the quota database", re.I),
    re.compile(r"GpuProcessHost", re.I),
    re.compile(r"\bVK_ERROR\b", re.I),
    re.compile(r"dawn", re.I),
    re.compile(r"Zugriff verweigert", re.I),     # lokalisierte Cache-Meldung
    re.compile(r"Access is denied", re.I),
    re.compile(r"^\s*\[\d+:\d+/\d+\.\d+:(ERROR|WARNING|INFO|VERBOSE)", re.I),  # chromium log prefix
]

_LOGGER_NAME = "unity-hub-mcp"
_logger: Optional[logging.Logger] = None


def filter_hub_stderr(stderr: str) -> str:
    """Entfernt bekannte harmlose Electron-/Chromium-Zeilen aus stderr."""
    if not stderr:
        return ""
    keep = []
    for line in stderr.splitlines():
        if not line.strip():
            continue
        if any(p.search(line) for p in _HUB_STDERR_NOISE):
            continue
        keep.append(line)
    return "\n".join(keep)


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
def get_logger(log_file: Optional[Path] = None) -> logging.Logger:
    global _logger
    if _logger is not None:
        return _logger
    logger = logging.getLogger(_LOGGER_NAME)
    logger.setLevel(logging.INFO)
    logger.propagate = False
    # An stderr loggen ist bei stdio-MCP sicher (stdout ist dem Protokoll vorbehalten)
    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(sh)
    if log_file:
        try:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            fh = RotatingFileHandler(log_file, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            logger.addHandler(fh)
        except OSError:
            pass
    _logger = logger
    return logger


def log_action(action_log: Path, tool: str, params: dict, result_summary: str,
               ok: bool = True) -> None:
    """Strukturiertes Aktions-Audit-Log (JSONL). Secrets werden vorher redigiert."""
    entry = {
        "ts": datetime.now().isoformat(timespec="seconds"),
        "tool": tool,
        "ok": ok,
        "params": redact(params),
        "result": result_summary[:2000],
    }
    try:
        action_log.parent.mkdir(parents=True, exist_ok=True)
        with action_log.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


_SECRET_KEYS = re.compile(r"(token|secret|password|serial|licen[cs]e|entitlement|apikey|api_key|auth)", re.I)


def redact(obj):
    """Rekursiv mögliche Geheimnisse aus Dicts/Listen entfernen."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if _SECRET_KEYS.search(str(k)):
                out[k] = "***redacted***"
            else:
                out[k] = redact(v)
        return out
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    if isinstance(obj, str) and len(obj) > 4000:
        return obj[:4000] + "...(truncated)"
    return obj


# ---------------------------------------------------------------------------
# Prozess-Runner
# ---------------------------------------------------------------------------
@dataclass
class RunResult:
    exit_code: Optional[int]
    stdout: str
    stderr: str            # gefiltert (Rauschen entfernt)
    stderr_raw: str
    timed_out: bool
    duration_s: float
    cmd: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return (not self.timed_out) and self.exit_code == 0

    def as_dict(self, include_raw: bool = False) -> dict:
        d = {
            "ok": self.ok,
            "exit_code": self.exit_code,
            "timed_out": self.timed_out,
            "duration_s": round(self.duration_s, 2),
            "stdout": self.stdout.strip(),
            "stderr": self.stderr.strip(),
        }
        if include_raw:
            d["stderr_raw"] = self.stderr_raw
            d["cmd"] = self.cmd
        return d


def run_capture(
    exe: Path | str,
    args: Sequence[str],
    *,
    timeout: int = 120,
    cwd: Optional[Path] = None,
    env: Optional[dict] = None,
    filter_stderr: bool = True,
) -> RunResult:
    """Führt ein Programm synchron aus und fängt stdout/stderr über echte Pipes ab.

    Genau das ist nötig, damit die Unity-Hub-CLI überhaupt Ausgabe liefert.
    """
    cmd = [str(exe)] + [str(a) for a in args]
    start = time.monotonic()
    full_env = {**os.environ, **(env or {})}
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            cwd=str(cwd) if cwd else None,
            env=full_env,
            creationflags=_CREATE_NO_WINDOW,
        )
        dur = time.monotonic() - start
        raw_err = proc.stderr or ""
        return RunResult(
            exit_code=proc.returncode,
            stdout=proc.stdout or "",
            stderr=filter_hub_stderr(raw_err) if filter_stderr else raw_err,
            stderr_raw=raw_err,
            timed_out=False,
            duration_s=dur,
            cmd=cmd,
        )
    except subprocess.TimeoutExpired as e:
        dur = time.monotonic() - start
        out = e.stdout or ""
        err = e.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        return RunResult(
            exit_code=None,
            stdout=out,
            stderr=filter_hub_stderr(err) if filter_stderr else err,
            stderr_raw=err,
            timed_out=True,
            duration_s=dur,
            cmd=cmd,
        )
    except FileNotFoundError:
        dur = time.monotonic() - start
        return RunResult(
            exit_code=127,
            stdout="",
            stderr=f"Executable not found: {exe}",
            stderr_raw=f"Executable not found: {exe}",
            timed_out=False,
            duration_s=dur,
            cmd=cmd,
        )


# ---------------------------------------------------------------------------
# Backups & Pfad-Sicherheit
# ---------------------------------------------------------------------------
def make_backup(path: Path, backups_dir: Path) -> Optional[Path]:
    """Sichert eine Datei zeitgestempelt nach backups_dir. None, wenn Quelle fehlt."""
    if not path.exists() or not path.is_file():
        return None
    backups_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    dest = backups_dir / f"{path.name}.{stamp}.bak"
    shutil.copy2(path, dest)
    return dest


class SafetyError(Exception):
    """Wird ausgelöst, wenn eine Aktion gegen Sicherheitsregeln verstößt."""


def require_confirmation(confirm: bool, action: str) -> None:
    if not confirm:
        raise SafetyError(
            f"Aktion '{action}' verändert/zerstört Daten und benötigt confirm=true. "
            f"Erneut mit confirm=true aufrufen (idealerweise nach einem dry_run)."
        )


def ensure_within(path: Path, settings, action: str) -> None:
    if not settings.is_within_allowed(path):
        allowed = ", ".join(str(p) for p in settings.allowed_roots)
        raise SafetyError(
            f"Pfad '{path}' liegt außerhalb der erlaubten Arbeits-Roots ({allowed}). "
            f"Erlaubte Roots via config.json ('allowed_roots') oder Umgebungsvariable "
            f"UNITY_HUB_MCP_ALLOWED_ROOTS erweitern."
        )


def is_sensitive_hub_file(path: Path) -> bool:
    """True, wenn die Datei zu den sensiblen Hub-Dateien zählt (Tokens/Keys/Browser-State),
    die der Server bewusst niemals liest oder loggt (Defense-in-Depth)."""
    from .settings import SENSITIVE_HUB_FILES  # lazy: vermeidet Import-Zyklus
    return path.name in SENSITIVE_HUB_FILES


def read_json(path: Path) -> Optional[dict | list]:
    if is_sensitive_hub_file(path):  # sensible Hub-Dateien nie einlesen
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_json_atomic(path: Path, data, backups_dir: Optional[Path] = None) -> Optional[Path]:
    """Schreibt JSON atomar (temp + replace). Gibt den Backup-Pfad zurück (falls erstellt)."""
    backup = make_backup(path, backups_dir) if backups_dir else None
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    return backup


def tail_text(path: Path, max_lines: int = 200, max_bytes: int = 400_000) -> str:
    """Liest die letzten max_lines einer (ggf. großen) Logdatei effizient."""
    if not path.exists():
        return ""
    size = path.stat().st_size
    with path.open("rb") as f:
        if size > max_bytes:
            f.seek(size - max_bytes)
        data = f.read()
    text = data.decode("utf-8", "replace")
    lines = text.splitlines()
    return "\n".join(lines[-max_lines:])
