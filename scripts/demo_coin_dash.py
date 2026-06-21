"""DEMO 5: 'Coin Dash' — erstes echtes Spiel MIT dem Animator-Tool.

Beweist: create_animation_clip (prozedurale Idle/Run-Bob) + build_animator_controller
(Idle/Run-States, Speed-Parameter, Transitions) + build_scene (Charakter mit Animator,
Bloom, HUD) -> spielbare .exe. Charakter bobbt im Idle, stärker beim Laufen.

Aufruf:  uv run python scripts\\demo_coin_dash.py
"""
import json
import math
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_coin_dash__"
SCENE = "Assets/Scenes/Game.unity"

PLAYER_CS = """using UnityEngine;
public class PlayerController : MonoBehaviour {
    public float speed = 6f;
    private Animator anim; private int score, total;
    void Start(){ anim = GetComponent<Animator>(); total = Object.FindObjectsByType<Coin>().Length; }
    void Update(){
        float h = Input.GetAxis(\"Horizontal\"), v = Input.GetAxis(\"Vertical\");
        Vector3 move = new Vector3(h, 0f, v);
        transform.position += move * speed * Time.deltaTime;
        if (move.sqrMagnitude > 0.001f) transform.forward = Vector3.Lerp(transform.forward, move.normalized, 0.25f);
        if (anim != null) anim.SetFloat(\"Speed\", move.magnitude);
        foreach (var c in Object.FindObjectsByType<Coin>())
            if (c.gameObject.activeSelf && Vector3.Distance(transform.position, c.transform.position) < 1.3f)
                { c.gameObject.SetActive(false); score++; }
    }
    void OnGUI(){
        GUI.Label(new Rect(14,12,400,28), \"Coins: \"+score+\" / \"+total);
        GUI.Label(new Rect(14,36,560,24), \"WASD/Pfeile bewegen - sammle die leuchtenden Wuerfel\");
    }
}
"""

COIN_CS = """using UnityEngine;
public class Coin : MonoBehaviour { public float spin = 90f;
    void Update(){ transform.Rotate(Vector3.up, spin*Time.deltaTime, Space.World); } }
"""

SETUP_CS = """using UnityEditor; using UnityEngine;
public static class McpProjectSetup {
    public static void EnableLegacyInput(){ try {
        var a = AssetDatabase.LoadAllAssetsAtPath(\"ProjectSettings/ProjectSettings.asset\");
        if (a!=null && a.Length>0){ var so=new SerializedObject(a[0]); var p=so.FindProperty(\"activeInputHandler\");
            if(p!=null){ p.intValue=2; so.ApplyModifiedProperties(); } }
        AssetDatabase.SaveAssets();
    } catch(System.Exception e){ Debug.LogError(e.Message); } }
}
"""

IDLE_CLIP = {"path": "Assets/Anims/IdleBob.anim", "frameRate": 30, "loop": True,
             "curves": [{"relativePath": "Visual", "type": "Transform", "property": "localPosition.y",
                         "keys": [{"t": 0, "v": 1.0}, {"t": 1.0, "v": 1.07}, {"t": 2.0, "v": 1.0}]}]}

RUN_CLIP = {"path": "Assets/Anims/RunBob.anim", "frameRate": 30, "loop": True,
            "curves": [{"relativePath": "Visual", "type": "Transform", "property": "localPosition.y",
                        "keys": [{"t": 0, "v": 1.0}, {"t": 0.2, "v": 1.28}, {"t": 0.4, "v": 1.0},
                                 {"t": 0.6, "v": 1.28}, {"t": 0.8, "v": 1.0}]}]}

ANIMATOR = {
    "path": "Assets/Animators/Player.controller",
    "parameters": [{"name": "Speed", "type": "Float"}],
    "defaultState": "Idle",
    "states": [{"name": "Idle", "clip": "Assets/Anims/IdleBob.anim"},
               {"name": "Run", "clip": "Assets/Anims/RunBob.anim"}],
    "transitions": [
        {"from": "Idle", "to": "Run", "conditions": [{"param": "Speed", "mode": "Greater", "threshold": 0.1}]},
        {"from": "Run", "to": "Idle", "conditions": [{"param": "Speed", "mode": "Less", "threshold": 0.1}]},
    ],
}


def _coins():
    out = []
    for i in range(6):
        a = (i / 6.0) * 2 * math.pi
        out.append({"name": f"Coin{i+1}", "primitive": "Cube",
                    "position": [round(4.5 * math.cos(a), 2), 0.8, round(4.5 * math.sin(a), 2)],
                    "scale": [0.6, 0.6, 0.6], "components": ["Coin"],
                    "material": {"color": [1, 0.7, 0.1], "emission": [1, 0.6, 0.05], "emissionIntensity": 5.0,
                                 "metallic": 0.3, "smoothness": 0.8}})
    return out


SCENE_SPEC = {
    "scenePath": SCENE, "addToBuildSettings": True,
    "environment": {"ambientMode": "Trilight", "ambient": [0.18, 0.2, 0.3]},
    "postProcessing": {"bloom": {"intensity": 1.4, "threshold": 0.75, "scatter": 0.8},
                       "vignette": {"intensity": 0.3}, "tonemapping": {"mode": "ACES"},
                       "antialiasing": "SubpixelMorphologicalAntiAliasing"},
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 7, -9], "rotation": [35, 0, 0]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.1, "color": [1, 0.96, 0.85]},
         "rotation": [50, -30, 0]},
        {"name": "Ground", "primitive": "Plane", "scale": [2, 1, 2],
         "material": {"color": [0.12, 0.13, 0.18], "metallic": 0.2, "smoothness": 0.5}},
        {"name": "Player", "components": ["PlayerController", "Animator"],
         "props": [{"component": "Animator", "name": "runtimeAnimatorController",
                    "asset": "Assets/Animators/Player.controller"},
                   {"component": "PlayerController", "name": "speed", "value": 6.0}]},
        {"name": "Visual", "primitive": "Capsule", "parent": "Player", "position": [0, 1, 0],
         "material": {"color": [0.2, 0.5, 1.0], "metallic": 0.6, "smoothness": 0.8,
                      "emission": [0.15, 0.4, 1.0], "emissionIntensity": 2.5}},
        {"name": "HUD Canvas", "components": ["Canvas"],
         "props": [{"component": "Canvas", "name": "renderMode", "enum": "ScreenSpaceCamera"},
                   {"component": "Canvas", "name": "worldCamera", "ref": "Main Camera"},
                   {"component": "Canvas", "name": "planeDistance", "value": 1.0}]},
        {"name": "Title", "components": ["Text"], "parent": "HUD Canvas",
         "props": [{"component": "Text", "name": "text", "value": "COIN DASH"},
                   {"component": "Text", "name": "fontSize", "value": 40},
                   {"component": "Text", "name": "color", "color": [1, 1, 0.6]},
                   {"component": "Text", "name": "alignment", "enum": "MiddleCenter"},
                   {"component": "RectTransform", "name": "anchorMin", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "anchorMax", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "pivot", "value": [0.5, 1]},
                   {"component": "RectTransform", "name": "anchoredPosition", "value": [0, -50]},
                   {"component": "RectTransform", "name": "sizeDelta", "value": [800, 80]}]},
    ] + _coins(),
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1500])


def wait(job_id, timeout=1200):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(4)
    return {"status": "timeout"}


def step(fn, *a, **k):
    r = fn(*a, **k)
    if r.get("job_id"):
        wait(r["job_id"])
    return r


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/8] create_project ..."); r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("FEHLER", r); return 1
    wait(r["job_id"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH"); return 1

    log("[2/8] Skripte ...")
    for rel, c in [("Assets/Scripts/PlayerController.cs", PLAYER_CS),
                   ("Assets/Scripts/Coin.cs", COIN_CS),
                   ("Assets/Editor/McpProjectSetup.cs", SETUP_CS)]:
        log("   " + rel + ": " + str(s.write_script(project_path=PROJECT, rel_path=rel, content=c).get("ok")))

    log("[3/8] Input -> Both ...")
    step(s.run_editor_method, project_path=PROJECT, method="McpProjectSetup.EnableLegacyInput", confirm=True)

    log("[4/8] configure_project ...")
    step(s.configure_project, project_path=PROJECT, config={"productName": "Coin Dash",
         "companyName": "MP Studio", "bundleVersion": "1.0.0"})

    log("[5/8] Animations-Clips (Idle/Run-Bob) ...")
    show("IdleBob", s.get_build_result(step(s.create_animation_clip, project_path=PROJECT, spec=IDLE_CLIP)["result_file"]))
    step(s.create_animation_clip, project_path=PROJECT, spec=RUN_CLIP)

    log("[6/8] Animator-Controller ...")
    ac = step(s.build_animator_controller, project_path=PROJECT, spec=ANIMATOR)
    show("build_animator_controller", s.get_build_result(ac["result_file"]))

    log("[7/8] build_scene (Charakter+Animator, Bloom, HUD) ...")
    sc = step(s.build_scene, project_path=PROJECT, spec=SCENE_SPEC)
    show("Scene-Result", s.get_build_result(sc["result_file"]))

    out_png = str(p / "Build" / "preview.png")
    step(s.capture_scene_render, project_path=PROJECT, scene_path=SCENE, output_png=out_png, width=960, height=540)
    log(f"   PNG: {Path(out_png).exists()}")

    log("[8/8] build_player (.exe) ...")
    out = str(p / "Build" / "CoinDash.exe")
    rb = step(s.build_player, project_path=PROJECT, build_target="win64", output_path=out, confirm=True)
    show("Build-Result", s.get_build_result(rb["result_file"]))
    log(f"\nEXE vorhanden: {Path(out).exists()}  ->  {out}")
    log("DEMO 5 FERTIG  (RENDER_PNG=" + out_png + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
