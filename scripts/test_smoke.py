"""Offline-Smoke-Test: Server importieren, Tools auflisten, schnelle datei-/JSON-basierte
Read-only-Tools aufrufen (kein Hub-CLI-Start, kein Netzwerk).

Aufruf:  uv run python scripts\\test_smoke.py
"""
import asyncio
import json
import sys

from unity_hub_mcp import server as s


def show(title, obj):
    print(f"\n=== {title} ===")
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str)[:2500])


def main():
    tools = asyncio.run(s.mcp.list_tools())
    print(f"TOOL COUNT: {len(tools)}")
    ro = [t.name for t in tools if (t.annotations and t.annotations.readOnlyHint)]
    print(f"READ-ONLY TOOLS: {len(ro)}")

    # Schnelle, datei-/JSON-basierte Read-only-Tools (keine Editor-/Hub-Prozesse)
    show("get_default_project_dir", s.get_default_project_dir())
    show("get_hub_settings", s.get_hub_settings())
    show("list_recent_projects", s.list_recent_projects())
    show("read_editor_log (tail 15)", s.read_editor_log(tail_lines=15))
    show("list_jobs", s.list_jobs())
    show("list_backups", s.list_backups())

    # Projekt-Info für ein bekanntes Projekt (falls vorhanden)
    rec = s.list_recent_projects()
    if rec.get("projects"):
        p = rec["projects"][0]["path"]
        show(f"get_project_info ({p})", s.get_project_info(p))

    # Confirm-Gate muss greifen (keine Aktion ohne confirm)
    gate = s.create_project(project_path="E:\\Projekte\\__mcp_test_should_not_run__")
    assert gate.get("needs_confirmation") or gate.get("error"), "Confirm-Gate hat NICHT gegriffen!"
    show("create_project ohne confirm (erwartet: needs_confirmation/Pfad-Gate)", gate)

    print("\nSMOKE TEST OK")


if __name__ == "__main__":
    sys.exit(main())
