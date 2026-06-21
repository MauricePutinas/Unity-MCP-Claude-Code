"""Live-Test gegen die echte Unity-Installation.

Standardlauf (read-only, startet Hub-CLI + Netzwerk):
    uv run python scripts\\test_live.py

Mit echtem Build/Test eines Projekts (LANGSAM, startet den Editor):
    uv run python scripts\\test_live.py --project "C:\\Users\\DeinName\\My project" --build --tests
"""
import argparse
import json
import time

from unity_hub_mcp import server as s


def show(title, obj):
    print(f"\n=== {title} ===")
    print(json.dumps(obj, ensure_ascii=False, indent=2, default=str)[:3000])


def wait_job(job_id, timeout=2400):
    print(f"... warte auf Job {job_id}")
    start = time.time()
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") not in ("running",):
            return st
        time.sleep(5)
    return {"status": "timeout"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project")
    ap.add_argument("--build", action="store_true")
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--changeset-version", default="6000.4.10f1")
    args = ap.parse_args()

    # --- Read-only Live-Checks ---
    show("get_environment_status", s.get_environment_status())
    show("list_installed_editors (Hub-CLI)", s.list_installed_editors())
    show("get_editor_install_path (Hub-CLI)", s.get_editor_install_path())
    show("resolve_editor_changeset (Release-API)",
         s.resolve_editor_changeset(args.changeset_version))
    show("get_license_status", s.get_license_status())

    # --- Optional: echter Test-Lauf ---
    if args.project and args.tests:
        r = s.run_tests(project_path=args.project, platform="EditMode")
        show("run_tests gestartet", r)
        if r.get("job_id"):
            show("run_tests fertig", wait_job(r["job_id"]))
            show("get_test_results", s.get_test_results(r["results_xml"]))

    # --- Optional: echter Build ---
    if args.project and args.build:
        out = args.project.rstrip("\\/") + "\\Build\\mcp_test.exe"
        r = s.build_player(project_path=args.project, build_target="win64",
                           output_path=out, confirm=True)
        show("build_player gestartet", r)
        if r.get("job_id"):
            show("build_player fertig", wait_job(r["job_id"]))
            show("get_build_result", s.get_build_result(r["result_file"]))

    print("\nLIVE TEST DONE")


if __name__ == "__main__":
    main()
