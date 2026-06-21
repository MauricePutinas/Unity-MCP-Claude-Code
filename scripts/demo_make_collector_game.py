"""DEMO 2: Spielbares 3D-Mini-Game „Cube Collector" komplett über den MCP bauen.

Kette: create_project -> 3 Gameplay-Skripte + 1 Editor-Skript schreiben ->
Input-Handling auf "Both" -> Szene komponieren (Boden, Wände, Player, 8 Pickups,
Licht, Follow-Kamera) -> build_player -> fertige .exe.

Aufruf:  uv run python scripts\\demo_make_collector_game.py
"""
import json
import shutil
import sys
import time
from pathlib import Path

from unity_hub_mcp import server as s

PROJECT = r"C:\Users\DeinName\__mcp_collector_game__"

PLAYER_CS = """using UnityEngine;

[RequireComponent(typeof(Rigidbody))]
public class PlayerController : MonoBehaviour
{
    public float speed = 9f;
    private Rigidbody rb;
    private int score = 0;
    private int total = 0;
    private bool won = false;

    void Start()
    {
        rb = GetComponent<Rigidbody>();
        var rend = GetComponent<Renderer>();
        if (rend != null) rend.material.color = new Color(0.25f, 0.6f, 1f);
        total = Object.FindObjectsByType<Pickup>(FindObjectsSortMode.None).Length;
    }

    void FixedUpdate()
    {
        float h = Input.GetAxis("Horizontal");
        float v = Input.GetAxis("Vertical");
        rb.AddForce(new Vector3(h, 0f, v) * speed);
    }

    void OnTriggerEnter(Collider other)
    {
        var p = other.GetComponent<Pickup>();
        if (p != null)
        {
            p.gameObject.SetActive(false);
            score++;
            if (score >= total) won = true;
        }
    }

    void OnGUI()
    {
        GUI.Label(new Rect(14, 12, 400, 28), "Punkte: " + score + " / " + total);
        GUI.Label(new Rect(14, 36, 500, 24), "Bewegung: WASD / Pfeiltasten");
        if (won)
        {
            var st = new GUIStyle(GUI.skin.label);
            st.fontSize = 46; st.fontStyle = FontStyle.Bold;
            st.normal.textColor = Color.yellow;
            GUI.Label(new Rect(Screen.width / 2 - 170, Screen.height / 2 - 40, 360, 80), "GEWONNEN!", st);
        }
    }
}
"""

PICKUP_CS = """using UnityEngine;

public class Pickup : MonoBehaviour
{
    public float spin = 70f;

    void Awake()
    {
        var col = GetComponent<Collider>();
        if (col != null) col.isTrigger = true;
        var rend = GetComponent<Renderer>();
        if (rend != null) rend.material.color = new Color(1f, 0.84f, 0.1f);
    }

    void Update()
    {
        transform.Rotate(Vector3.up, spin * Time.deltaTime, Space.World);
    }
}
"""

CAMERA_CS = """using UnityEngine;

public class CameraFollow : MonoBehaviour
{
    private Transform target;
    private readonly Vector3 offset = new Vector3(0f, 11f, -11f);

    void Start()
    {
        var pc = Object.FindAnyObjectByType<PlayerController>();
        if (pc != null) target = pc.transform;
    }

    void LateUpdate()
    {
        if (target == null) return;
        transform.position = Vector3.Lerp(transform.position, target.position + offset, 0.12f);
        transform.LookAt(target.position);
    }
}
"""

SETUP_CS = """using UnityEditor;
using UnityEngine;

public static class McpProjectSetup
{
    // Setzt 'Active Input Handling' auf Both, damit das klassische Input.GetAxis im Build funktioniert.
    public static void EnableLegacyInput()
    {
        try
        {
            var assets = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/ProjectSettings.asset");
            if (assets != null && assets.Length > 0)
            {
                var so = new SerializedObject(assets[0]);
                var prop = so.FindProperty("activeInputHandler");
                if (prop != null) { prop.intValue = 2; so.ApplyModifiedProperties(); }
            }
            AssetDatabase.SaveAssets();
            Debug.Log("[MCP] activeInputHandler -> Both");
        }
        catch (System.Exception e) { Debug.LogError("[MCP] input setup: " + e.Message); }
    }
}
"""


def _pickups():
    pos = [[3, 3], [-3, 3], [3, -3], [-3, -3], [6, 0], [-6, 0], [0, 6], [0, -6]]
    out = []
    for i, (x, z) in enumerate(pos, 1):
        out.append({"name": f"Pickup{i}", "primitive": "Cube",
                    "position": [x, 0.6, z], "scale": [0.5, 0.5, 0.5],
                    "components": ["Pickup"]})
    return out


SCENE_SPEC = {
    "scenePath": "Assets/Scenes/Game.unity",
    "addToBuildSettings": True,
    "gameObjects": [
        {"name": "Main Camera", "camera": True, "position": [0, 11, -11], "rotation": [45, 0, 0],
         "components": ["CameraFollow"]},
        {"name": "Sun", "light": {"type": "Directional", "intensity": 1.1, "color": [1, 0.97, 0.9]},
         "rotation": [50, -30, 0]},
        {"name": "Ground", "primitive": "Plane", "scale": [2, 1, 2]},
        {"name": "Wall North", "primitive": "Cube", "position": [0, 0.5, 10], "scale": [20, 1, 0.5]},
        {"name": "Wall South", "primitive": "Cube", "position": [0, 0.5, -10], "scale": [20, 1, 0.5]},
        {"name": "Wall East", "primitive": "Cube", "position": [10, 0.5, 0], "scale": [0.5, 1, 20]},
        {"name": "Wall West", "primitive": "Cube", "position": [-10, 0.5, 0], "scale": [0.5, 1, 20]},
        {"name": "Player", "primitive": "Sphere", "position": [0, 0.6, 0],
         "components": ["Rigidbody", "PlayerController"]},
    ] + _pickups(),
}


def log(m): print(m, flush=True)
def show(t, o): log(f"\n=== {t} ==="); log(json.dumps(o, ensure_ascii=False, indent=2, default=str)[:1800])


def wait_job(job_id, timeout=1200):
    start, last = time.time(), None
    while time.time() - start < timeout:
        st = s.get_job_status(job_id)
        if st.get("status") != last:
            log(f"   [{int(time.time()-start)}s] {st.get('status')}"); last = st.get("status")
        if st.get("status") not in ("running",):
            return st
        time.sleep(5)
    return {"status": "timeout"}


def main():
    p = Path(PROJECT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)

    log("[1/5] Projekt anlegen ...")
    r = s.create_project(project_path=PROJECT, confirm=True)
    if not r.get("job_id"):
        show("create FEHLER", r); return 1
    wait_job(r["job_id"])
    if not (p / "Assets").is_dir():
        log("ABBRUCH: Projekt fehlt"); return 1
    log("   Projekt ok")

    log("\n[2/5] Skripte schreiben ...")
    for rel, content in [
        ("Assets/Scripts/PlayerController.cs", PLAYER_CS),
        ("Assets/Scripts/Pickup.cs", PICKUP_CS),
        ("Assets/Scripts/CameraFollow.cs", CAMERA_CS),
        ("Assets/Editor/McpProjectSetup.cs", SETUP_CS),
    ]:
        res = s.write_script(project_path=PROJECT, rel_path=rel, content=content)
        log(f"   {rel}: {'ok' if res.get('ok') else res.get('error')}")

    log("\n[3/5] Input-Handling auf Both setzen ...")
    ri = s.run_editor_method(project_path=PROJECT, method="McpProjectSetup.EnableLegacyInput",
                             confirm=True)
    if ri.get("job_id"):
        st = wait_job(ri["job_id"])
        log(f"   input setup: {st.get('status')} (exit {st.get('exit_code')})")
    else:
        show("input setup übersprungen", ri)

    log("\n[4/5] Szene komponieren (Boden, Wände, Player, 8 Pickups, Licht, Kamera) ...")
    rs = s.build_scene(project_path=PROJECT, spec=SCENE_SPEC)
    show("build_scene gestartet", rs)
    if rs.get("job_id"):
        wait_job(rs["job_id"])
        show("Szenen-Result", s.get_build_result(rs["result_file"]))

    log("\n[5/5] Player bauen (.exe) ...")
    out = str(p / "Build" / "CubeCollector.exe")
    rb = s.build_player(project_path=PROJECT, build_target="win64", output_path=out, confirm=True)
    show("build_player gestartet", rb)
    if rb.get("job_id"):
        wait_job(rb["job_id"])
        res = s.get_build_result(rb["result_file"])
        show("Build-Result", res)
        log(f"\nEXE vorhanden: {Path(out).exists()}  ->  {out}")
        if not (res.get('result') or {}).get('ok', True):
            show("build log (tail)", {"out": s.read_job_output(rb['job_id'], 'stdout', 40)})

    log("\nDEMO 2 FERTIG — Projekt unter " + PROJECT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
