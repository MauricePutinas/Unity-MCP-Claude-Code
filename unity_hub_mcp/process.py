"""Prozess-Steuerung: Hintergrund-Jobs, GUI-Starts, Prozess-Status.

Lang laufende Operationen (Editor-Installation, Builds, Tests) werden als
Hintergrund-Jobs ausgeführt: Popen schreibt stdout/stderr in Dateien, ein
Watcher-Thread aktualisiert den Status. So blockiert kein MCP-Tool minutenlang.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Sequence

from .core import filter_hub_stderr, tail_text

_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
_DETACHED_PROCESS = 0x00000008 if os.name == "nt" else 0

try:
    import psutil  # type: ignore
    _HAS_PSUTIL = True
except Exception:  # pragma: no cover
    _HAS_PSUTIL = False


# ---------------------------------------------------------------------------
# Hintergrund-Job-Manager
# ---------------------------------------------------------------------------
class JobManager:
    def __init__(self, jobs_dir: Path):
        self.jobs_dir = jobs_dir
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._procs: dict[str, subprocess.Popen] = {}
        self._lock = threading.Lock()

    def _meta_path(self, job_id: str) -> Path:
        return self.jobs_dir / job_id / "meta.json"

    def _write_meta(self, job_id: str, meta: dict) -> None:
        d = self.jobs_dir / job_id
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                     encoding="utf-8")

    def _read_meta(self, job_id: str) -> Optional[dict]:
        p = self._meta_path(job_id)
        if not p.exists():
            return None
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def start(self, kind: str, exe: Path | str, args: Sequence[str], *,
              cwd: Optional[Path] = None, timeout: Optional[int] = None,
              label: str = "") -> str:
        job_id = f"{datetime.now():%Y%m%d-%H%M%S}-{kind}-{uuid.uuid4().hex[:6]}"
        d = self.jobs_dir / job_id
        d.mkdir(parents=True, exist_ok=True)
        out_f = (d / "stdout.log").open("w", encoding="utf-8")
        err_f = (d / "stderr.log").open("w", encoding="utf-8")
        cmd = [str(exe)] + [str(a) for a in args]
        meta = {
            "id": job_id,
            "kind": kind,
            "label": label,
            "cmd": cmd,
            "cwd": str(cwd) if cwd else None,
            "status": "running",
            "pid": None,
            "exit_code": None,
            "started": datetime.now().isoformat(timespec="seconds"),
            "ended": None,
            "timeout": timeout,
        }
        try:
            proc = subprocess.Popen(
                cmd, stdout=out_f, stderr=err_f, cwd=str(cwd) if cwd else None,
                creationflags=_CREATE_NO_WINDOW,
            )
        except FileNotFoundError:
            meta["status"] = "error"
            meta["exit_code"] = 127
            meta["error"] = f"Executable not found: {exe}"
            meta["ended"] = datetime.now().isoformat(timespec="seconds")
            out_f.close(); err_f.close()
            self._write_meta(job_id, meta)
            return job_id
        meta["pid"] = proc.pid
        self._write_meta(job_id, meta)
        with self._lock:
            self._procs[job_id] = proc

        def _watch():
            try:
                if timeout:
                    try:
                        proc.wait(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        meta["status"] = "timeout"
                else:
                    proc.wait()
            finally:
                out_f.close(); err_f.close()
                meta["exit_code"] = proc.returncode
                if meta["status"] not in ("timeout",):
                    meta["status"] = "succeeded" if proc.returncode == 0 else "failed"
                meta["ended"] = datetime.now().isoformat(timespec="seconds")
                self._write_meta(job_id, meta)

        threading.Thread(target=_watch, daemon=True).start()
        return job_id

    def status(self, job_id: str) -> Optional[dict]:
        meta = self._read_meta(job_id)
        if not meta:
            return None
        # Live-Prüfung, falls Watcher-Thread (anderer Serverlauf) nicht aktualisierte
        if meta.get("status") == "running" and meta.get("pid"):
            if not _pid_alive(meta["pid"]):
                meta["status"] = "ended(unknown)"
        return meta

    def output(self, job_id: str, stream: str = "stdout", tail_lines: int = 200) -> str:
        f = self.jobs_dir / job_id / ("stderr.log" if stream == "stderr" else "stdout.log")
        text = tail_text(f, max_lines=tail_lines)
        if stream == "stderr":
            text = filter_hub_stderr(text)
        return text

    def list_jobs(self, limit: int = 50) -> list[dict]:
        out = []
        for d in sorted(self.jobs_dir.iterdir(), reverse=True):
            if d.is_dir():
                m = self._read_meta(d.name)
                if m:
                    out.append({k: m[k] for k in
                                ("id", "kind", "label", "status", "exit_code", "started", "ended")
                                if k in m})
            if len(out) >= limit:
                break
        return out

    def stop(self, job_id: str) -> bool:
        with self._lock:
            proc = self._procs.get(job_id)
        if proc and proc.poll() is None:
            try:
                proc.kill()
                return True
            except Exception:
                return False
        # Fallback über PID aus meta
        meta = self._read_meta(job_id)
        if meta and meta.get("pid") and _pid_alive(meta["pid"]):
            return kill_pid(meta["pid"])
        return False


# ---------------------------------------------------------------------------
# GUI-Start (detached) & Prozess-Status
# ---------------------------------------------------------------------------
def launch_detached(exe: Path | str, args: Sequence[str] = (), cwd: Optional[Path] = None) -> int:
    """Startet ein GUI-Programm losgelöst (kein Output-Capture). Gibt die PID zurück."""
    cmd = [str(exe)] + [str(a) for a in args]
    proc = subprocess.Popen(
        cmd, cwd=str(cwd) if cwd else None,
        creationflags=_CREATE_NO_WINDOW | _DETACHED_PROCESS,
        close_fds=True,
    )
    return proc.pid


def _pid_alive(pid: int) -> bool:
    if _HAS_PSUTIL:
        return psutil.pid_exists(pid)
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}"],
                             capture_output=True, text=True, creationflags=_CREATE_NO_WINDOW)
        return str(pid) in out.stdout
    except Exception:
        return False


def find_processes(name_contains: str) -> list[dict]:
    """Findet laufende Prozesse, deren Name den Teilstring enthält (case-insensitive)."""
    name_contains = name_contains.lower()
    found = []
    if _HAS_PSUTIL:
        for p in psutil.process_iter(["pid", "name", "exe", "create_time"]):
            try:
                nm = (p.info.get("name") or "").lower()
                if name_contains in nm:
                    found.append({
                        "pid": p.info["pid"],
                        "name": p.info.get("name"),
                        "exe": p.info.get("exe"),
                    })
            except Exception:
                continue
        return found
    # Fallback: tasklist
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"],
                             capture_output=True, text=True, creationflags=_CREATE_NO_WINDOW)
        for line in out.stdout.splitlines():
            parts = [c.strip('"') for c in line.split('","')]
            if parts and name_contains in parts[0].lower():
                found.append({"pid": int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else None,
                              "name": parts[0], "exe": None})
    except Exception:
        pass
    return found


def kill_pid(pid: int, force: bool = True) -> bool:
    if _HAS_PSUTIL:
        try:
            p = psutil.Process(pid)
            p.kill() if force else p.terminate()
            return True
        except Exception:
            return False
    try:
        args = ["taskkill", "/PID", str(pid)]
        if force:
            args.append("/F")
        r = subprocess.run(args, capture_output=True, text=True, creationflags=_CREATE_NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


def kill_by_name(name_contains: str, force: bool = True) -> int:
    """Beendet alle passenden Prozesse. Gibt die Anzahl beendeter Prozesse zurück."""
    n = 0
    for p in find_processes(name_contains):
        if p.get("pid") and kill_pid(p["pid"], force=force):
            n += 1
    return n
