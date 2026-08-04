"""Live-Test play_and_capture: nimmt Gameplay-Frames auf und montiert einen Kontaktbogen."""
import glob
import os
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s
from unity_hub_mcp import image_tools

PROJECT = r"C:\Users\Maurice\__mcp_vv__"
SCENE = "Assets/Scenes/VV.unity"


def main():
    r = s.play_and_capture(project_path=PROJECT, scene_path=SCENE, frames=10, every=5,
                           width=480, height=270)
    jid, cap = r.get("job_id"), r.get("capture_dir")
    print("job:", jid, "dir:", cap, flush=True)
    s0 = time.time()
    while jid and time.time() - s0 < 600:
        st = s.get_job_status(jid)
        if st.get("status") != "running":
            print("status:", st.get("status"), f"({int(time.time()-s0)}s)", flush=True)
            break
        time.sleep(4)
    frames = sorted(glob.glob(os.path.join(cap, "frame_*.png")))
    print("frames captured:", len(frames), flush=True)
    if frames:
        strip = image_tools.tile_strip(frames, str(Path(PROJECT) / "Build" / "play_strip.png"), cols=5)
        print("STRIP:", strip.get("out"), "ok=", strip.get("ok"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
