"""End-to-End-Selbsttest der Editor-Automation an einem WEGWERF-Projekt.

Beweist: Projekt anlegen -> DumpInfo via injiziertem C#/executeMethod (Unity-6-
Zombie-Workaround + Result-Datei) -> headless Build -> Result lesen -> aufraeumen.
Beruehrt KEIN echtes Projekt.

Aufruf:  uv run python scripts\\test_e2e_selftest.py [--keep]
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_selftest__"


def log(msg):
    print(msg, flush=True)


def show(title, obj):
    log(f"\n=== {title} ===")
    log(json.dumps(obj, ensure_ascii=False, indent=2, default=str)[:2500])


def wait_job(job_id, timeout=900):
    start = time.time()
    last = None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        cur = st.get("status")
        if cur != last:
            log(f"   [{int(time.time()-start)}s] job {job_id}: {cur}")
            last = cur
        if cur not in ("running",):
            return st
        time.sleep(5)
    return {"status": "timeout"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", action="store_true", help="Wegwerf-Projekt nicht löschen")
    args = ap.parse_args()

    summary = {"steps": {}}
    p = Path(PROJECT)
    if p.exists():
        log(f"Räume altes Testprojekt weg: {PROJECT}")
        shutil.rmtree(p, ignore_errors=True)

    # 1) Projekt erstellen
    log("\n[1/4] create_project ...")
    r = s.create_project(project_path=PROJECT, confirm=True)
    show("create_project", r)
    if not r.get("job_id"):
        log("ABBRUCH: kein Job."); return 1
    st = wait_job(r["job_id"])
    summary["steps"]["create"] = {"status": st.get("status"), "exit": st.get("exit_code"),
                                  "project_exists": (p / "Assets").is_dir()}
    show("create fertig", summary["steps"]["create"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH: Projekt wurde nicht angelegt — Editor-Log:")
        show("job stdout", {"out": s.read_job_output(r["job_id"], "stdout", 40)})
        return 1

    # 2) Datei-Infos
    show("get_project_info (Datei)", s.get_project_info(PROJECT))

    # 3) DumpInfo via executeMethod (Kernbeweis: Zombie-Workaround + Result-Datei)
    log("\n[2/4] get_project_info_live (executeMethod DumpInfo) ...")
    r2 = s.get_project_info_live(project_path=PROJECT)
    show("get_project_info_live gestartet", r2)
    st2 = wait_job(r2["job_id"])
    res2 = s.get_build_result(r2["result_file"]) if r2.get("result_file") else {}
    summary["steps"]["dumpinfo"] = {"job_status": st2.get("status"),
                                    "exit": st2.get("exit_code"), "result": res2.get("result")}
    show("DumpInfo Result", res2)

    # 4) Headless Build (Best-effort; leeres Projekt hat evtl. keine Szenen)
    log("\n[3/4] build_player win64 ...")
    out = str(p / "Build" / "selftest.exe")
    r3 = s.build_player(project_path=PROJECT, build_target="win64",
                        output_path=out, confirm=True)
    show("build_player gestartet", r3)
    st3 = wait_job(r3["job_id"]) if r3.get("job_id") else {}
    res3 = s.get_build_result(r3["result_file"]) if r3.get("result_file") else {}
    summary["steps"]["build"] = {"job_status": st3.get("status"),
                                 "exit": st3.get("exit_code"),
                                 "result": (res3.get("result") or {}),
                                 "exe_exists": Path(out).exists()}
    show("Build Result", res3)
    if not res3.get("result"):
        show("build job stdout (tail)", {"out": s.read_job_output(r3["job_id"], "stdout", 30)})

    # 5) Aufräumen
    log("\n[4/4] Aufräumen ...")
    s.remove_automation_script(project_path=PROJECT, confirm=True)
    if not args.keep:
        shutil.rmtree(p, ignore_errors=True)
        summary["cleaned_up"] = not p.exists()
        log(f"Testprojekt entfernt: {not p.exists()}")

    show("ZUSAMMENFASSUNG", summary)
    log("\nE2E SELFTEST FERTIG")
    return 0


if __name__ == "__main__":
    sys.exit(main())
