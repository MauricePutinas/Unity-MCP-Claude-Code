"""Log-Lesen & -Auswertung: Editor.log, Hub-Logs, Job-Logs, NUnit-Testergebnisse,
Fehlererkennung und Extraktion der [MCP_RESULT]-JSON-Marker.
"""
from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from .core import read_json, tail_text

_ERR_RE = re.compile(
    r"(error CS\d+|Exception:|NullReferenceException|Compilation failed|"
    r"BuildFailedException|error:|FAILED|Fatal Error|License|ArgumentException)", re.I)
_MCP_RESULT_RE = re.compile(r"\[MCP_RESULT\]\s*(\{.*\})")


def read_editor_log(settings, previous: bool = False, tail_lines: int = 300) -> dict:
    path = settings.editor_prev_log if previous else settings.editor_log
    return {"ok": path.exists(), "path": str(path),
            "content": tail_text(path, max_lines=tail_lines)}


def read_hub_logs(settings, which: str = "info", tail_lines: int = 200) -> dict:
    name = "install-log.json" if which.startswith("install") else "info-log.json"
    path = settings.hub_logs_dir / name
    return {"ok": path.exists(), "path": str(path),
            "content": tail_text(path, max_lines=tail_lines)}


def detect_errors(text: str, max_hits: int = 40) -> dict:
    hits = []
    for line in text.splitlines():
        if _ERR_RE.search(line):
            hits.append(line.strip())
            if len(hits) >= max_hits:
                break
    return {"error_count": len(hits), "errors": hits}


def extract_mcp_result(text_or_file) -> Optional[dict]:
    """Liest das von der C#-Automation geschriebene Ergebnis (Datei bevorzugt, sonst Log-Marker)."""
    p = Path(text_or_file)
    if p.exists() and p.is_file():
        data = read_json(p)
        if isinstance(data, dict):
            return data
        text = ""
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
    else:
        text = str(text_or_file)
    m = None
    for m in _MCP_RESULT_RE.finditer(text):
        pass  # letztes Vorkommen gewinnt
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            return None
    return None


_COMPILE_RE = re.compile(
    r"^(?P<file>.+?\.cs)\((?P<line>\d+),(?P<col>\d+)\):\s*(?P<level>error|warning)\s+"
    r"(?P<code>CS\d+):\s*(?P<msg>.*)$", re.M)


def parse_compile_log(path: Path, max_items: int = 100) -> dict:
    """Parst Unity-Compiler-Meldungen aus einem Editor-Log: 'Assets/X.cs(12,9): error CS1002: …'."""
    if not path.exists():
        return {"ok": False, "error": f"Log fehlt: {path}"}
    text = tail_text(path, max_lines=4000, max_bytes=2_000_000)
    errors, warnings, seen = [], [], set()
    for m in _COMPILE_RE.finditer(text):
        item = {"file": m.group("file"), "line": int(m.group("line")),
                "col": int(m.group("col")), "code": m.group("code"),
                "message": m.group("msg").strip()}
        key = (item["file"], item["line"], item["code"], item["message"])
        if key in seen:
            continue
        seen.add(key)
        (errors if m.group("level") == "error" else warnings).append(item)
    return {"ok": len(errors) == 0, "error_count": len(errors),
            "warning_count": len(warnings), "errors": errors[:max_items],
            "warnings": warnings[:max_items],
            "summary": "Kompiliert sauber." if not errors else f"{len(errors)} Compiler-Fehler."}


def read_profile(path: Path) -> dict:
    """Liest das vom Profiling-Probe geschriebene Perf-JSON (Frame-Zeit/Draw Calls/Speicher/GC)."""
    if not path.exists():
        return {"ok": False, "error": f"Perf-JSON fehlt: {path} "
                "(Profiling evtl. noch aktiv oder PlayMode nicht gestartet)."}
    data = read_json(path)
    if not isinstance(data, dict):
        return {"ok": False, "error": "Perf-JSON nicht parsebar."}
    if not data.get("renderCountersValid", True):
        data["note"] = ("Render-Zähler waren 0 — Profiling lief evtl. headless ohne echtes Rendering. "
                        "Über run_profiled_player (Fenster + GPU) messen; Draw-Call-Budget via "
                        "analyze_scene_performance.")
    elif data.get("maxDrawCalls", 0) == 0 and (data.get("maxSetPass", 0) or data.get("maxTriangles", 0)):
        data["note"] = ("'Draw Calls Count' ist unter URP RenderGraph 0 — maxSetPass/maxTriangles sind "
                        "der verlässliche Render-Proxy.")
    return {"ok": True, **data}


def parse_test_results(xml_path: Path) -> dict:
    """Parst die NUnit3-XML. Maßgeblich ist /test-run/@result == 'Passed'."""
    if not xml_path.exists():
        return {"ok": False, "error": f"Ergebnis-XML fehlt: {xml_path} "
                "(Lauf vermutlich nicht abgeschlossen — Log prüfen)."}
    try:
        root = ET.parse(xml_path).getroot()
    except ET.ParseError as e:
        return {"ok": False, "error": f"XML nicht parsebar: {e}"}
    a = root.attrib

    def num(k):
        try:
            return int(a.get(k, 0))
        except ValueError:
            return 0

    failures = []
    for tc in root.iter("test-case"):
        if tc.attrib.get("result") == "Failed":
            fail = tc.find("failure")
            msg = fail.findtext("message") if fail is not None else None
            failures.append({"name": tc.attrib.get("fullname") or tc.attrib.get("name"),
                             "message": (msg or "").strip()[:500]})
    result = a.get("result", "Unknown")
    return {
        "ok": result == "Passed",
        "result": result,
        "total": num("total"),
        "passed": num("passed"),
        "failed": num("failed"),
        "skipped": num("skipped"),
        "inconclusive": num("inconclusive"),
        "duration": a.get("duration"),
        "failures": failures[:50],
        "results_xml": str(xml_path),
    }
