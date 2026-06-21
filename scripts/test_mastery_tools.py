"""Test der neuen 'Mastery'-Tools an einem vorhandenen Projekt:
check_compile, analyze_scene_performance, capture_scene_render,
import_external_asset + configure_asset_import.

Aufruf:  uv run python scripts\\test_mastery_tools.py "C:\\Users\\DeinName\\__mcp_pro_game__"
"""
import json
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1800])


def wait(job_id, timeout=900):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(4)
    return {"status": "timeout"}


def main():
    project = sys.argv[1] if len(sys.argv) > 1 else r"C:\Users\DeinName\__mcp_pro_game__"
    p = Path(project)
    if not (p / "Assets").is_dir():
        log(f"ABBRUCH: kein Projekt unter {project}"); return 1
    scene = "Assets/Scenes/Game.unity"

    log("[1/4] check_compile ...")
    r = s.check_compile(project_path=project)
    if r.get("job_id"):
        wait(r["job_id"]); show("get_compile_result", s.get_compile_result(r["log_file"]))

    log("\n[2/4] analyze_scene_performance ...")
    r = s.analyze_scene_performance(project_path=project, scene_path=scene)
    if r.get("job_id"):
        wait(r["job_id"]); show("Scene-Analyse", s.get_build_result(r["result_file"]))

    log("\n[3/4] capture_scene_render -> PNG ...")
    out_png = str(p / "Build" / "preview.png")
    r = s.capture_scene_render(project_path=project, scene_path=scene, output_png=out_png,
                               width=960, height=540)
    if r.get("job_id"):
        wait(r["job_id"]); show("render result", s.get_build_result(r["result_file"]))
        log(f"   PNG vorhanden: {Path(out_png).exists()} ({Path(out_png).stat().st_size if Path(out_png).exists() else 0} bytes) -> {out_png}")

    log("\n[4/4] import_external_asset + configure_asset_import ...")
    if Path(out_png).exists():
        ri = s.import_external_asset(project_path=project, source_path=out_png,
                                     dest_rel="Assets/Textures/preview.png")
        show("import_external_asset", ri)
        rc = s.configure_asset_import(project_path=project, asset_path="Assets/Textures/preview.png",
                                      settings_props=[{"name": "maxTextureSize", "value": 512},
                                                      {"name": "textureCompression", "enum": "Compressed"},
                                                      {"name": "mipmapEnabled", "value": False}])
        if rc.get("job_id"):
            wait(rc["job_id"]); show("configure_asset_import", s.get_build_result(rc["result_file"]))

    log("\nMASTERY-TEST FERTIG  (RENDER_PNG=" + out_png + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
