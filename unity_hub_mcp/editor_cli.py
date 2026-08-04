"""Wrapper um die Unity-Editor-CLI (Unity.exe) — die eigentliche Automationsmacht.

Deckt ab: Projekt erstellen/öffnen, Build, Tests, Package-Import/-Export,
beliebige statische Editor-Methoden. Lang laufende Aktionen laufen als
Hintergrund-Jobs mit Watchdog-Timeout; das Ergebnis wird primär aus der vom
injizierten C#-Skript geschriebenen Result-Datei gelesen (robust gegen die
Unity-6-Exit-Code-Zombie-Regression).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from . import csharp_templates
from .core import RunResult, run_capture
from .process import JobManager, launch_detached

# CLI-/Freundliche Namen -> UnityEditor.BuildTarget-Enumwert (für -mcpBuildTarget)
BUILD_TARGET_MAP = {
    "win64": "StandaloneWindows64", "windows64": "StandaloneWindows64",
    "standalonewindows64": "StandaloneWindows64",
    "win": "StandaloneWindows", "windows": "StandaloneWindows",
    "standalonewindows": "StandaloneWindows",
    "linux64": "StandaloneLinux64", "standalonelinux64": "StandaloneLinux64",
    "osx": "StandaloneOSX", "osxuniversal": "StandaloneOSX", "macos": "StandaloneOSX",
    "standaloneosx": "StandaloneOSX",
    "android": "Android", "ios": "iOS", "webgl": "WebGL", "tvos": "tvOS",
    "windowsstoreapps": "WSAPlayer", "wsa": "WSAPlayer",
}

_PV_RE = re.compile(r"^m_EditorVersion:\s*(.+?)\s*$", re.M)


def normalize_build_target(t: str) -> str:
    return BUILD_TARGET_MAP.get(t.lower().replace(" ", ""), t)


def read_project_editor_version(project: Path) -> Optional[str]:
    pv = project / "ProjectSettings" / "ProjectVersion.txt"
    try:
        m = _PV_RE.search(pv.read_text(encoding="utf-8"))
        return m.group(1) if m else None
    except OSError:
        return None


def installed_editor_versions(settings) -> list[dict]:
    """Scannt die Install-Roots nach <version>/Editor/Unity.exe."""
    out = []
    roots = [settings.editor_install_root]
    if settings.secondary_install_root:
        roots.append(settings.secondary_install_root)
    seen = set()
    for root in roots:
        try:
            if not root.exists():
                continue
            for d in root.iterdir():
                exe = d / "Editor" / "Unity.exe"
                if exe.exists() and d.name not in seen:
                    seen.add(d.name)
                    out.append({"version": d.name, "path": str(exe)})
        except OSError:
            continue
    return out


def resolve_editor_exe(settings, version: Optional[str] = None,
                       project: Optional[Path] = None) -> Optional[Path]:
    """Bestimmt die passende Unity.exe: explizit > aus Projektversion > einzige installierte."""
    if version:
        exe = settings.editor_exe(version)
        return exe if exe.exists() else None
    if project:
        pv = read_project_editor_version(project)
        if pv:
            exe = settings.editor_exe(pv)
            if exe.exists():
                return exe
    inst = installed_editor_versions(settings)
    if len(inst) == 1:
        return Path(inst[0]["path"])
    if inst:
        # Mehrere installiert und keine Angabe -> jüngste (lexikografisch höchste) wählen
        latest = sorted(inst, key=lambda e: e["version"], reverse=True)[0]
        return Path(latest["path"])
    return None


def get_editor_version(settings, version: Optional[str] = None,
                       project: Optional[Path] = None) -> dict:
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    r = run_capture(exe, ["-version"], timeout=30)
    return {"ok": r.ok, "version": r.stdout.strip(), "exe": str(exe),
            "exit_code": r.exit_code}


def _make_run_dir(settings, kind: str) -> Path:
    rid = f"{datetime.now():%Y%m%d-%H%M%S}-{kind}-{uuid.uuid4().hex[:6]}"
    d = settings.data_dir / "editor-runs" / rid
    d.mkdir(parents=True, exist_ok=True)
    return d


def _base_batch_args(project: Path, log_file: Path, nographics: bool = True) -> list[str]:
    args = ["-batchmode"]
    if nographics:
        args.append("-nographics")
    args += ["-silent-crashes", "-projectPath", str(project), "-logFile", str(log_file)]
    return args


# --- Projekt-Lebenszyklus ---------------------------------------------------
def create_project(settings, jobs: JobManager, path: Path,
                   version: Optional[str] = None) -> dict:
    exe = resolve_editor_exe(settings, version)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden (version angeben)."}
    run_dir = _make_run_dir(settings, "create")
    log_file = run_dir / "unity.log"
    args = ["-createProject", str(path), "-batchmode", "-quit", "-silent-crashes",
            "-logFile", str(log_file)]
    job_id = jobs.start("create-project", exe, args, timeout=settings.editor_cli_timeout,
                        label=f"create {path.name}")
    return {"ok": True, "job_id": job_id, "project_path": str(path),
            "log_file": str(log_file), "exe": str(exe)}


def open_project_gui(settings, path: Path, version: Optional[str] = None) -> dict:
    exe = resolve_editor_exe(settings, version, path)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    pid = launch_detached(exe, ["-projectPath", str(path)])
    return {"ok": True, "pid": pid, "project_path": str(path), "exe": str(exe),
            "note": "Editor-GUI wird geöffnet."}


# --- Generische Methodenausführung (Basis für Build/Export/Info) ------------
def run_method(settings, jobs: JobManager, project: Path, method: str,
               extra_args: list[str], kind: str, version: Optional[str] = None,
               accept_apiupdate: bool = False, inject: bool = True,
               nographics: bool = True,
               extra_unity_flags: Optional[list[str]] = None,
               use_quit: bool = True) -> dict:
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    if inject:
        csharp_templates.inject(project)
    run_dir = _make_run_dir(settings, kind)
    log_file = run_dir / "unity.log"
    result_file = run_dir / "result.json"
    args = _base_batch_args(project, log_file, nographics=nographics)
    if extra_unity_flags:
        args += list(extra_unity_flags)
    # PlayMode-Tools dürfen KEIN -quit haben (sonst quittet der Editor vor dem PlayMode);
    # die Laufzeit-Probe beendet den Editor selbst via EditorApplication.Exit.
    args += ["-executeMethod", f"UnityHubMcpAutomation.{method}"]
    if use_quit:
        args.append("-quit")
    args += ["-mcpResult", str(result_file)]
    if accept_apiupdate:
        args.append("-accept-apiupdate")
    args += extra_args
    job_id = jobs.start(kind, exe, args, timeout=settings.editor_cli_timeout,
                        label=f"{kind} {project.name}")
    return {"ok": True, "job_id": job_id, "result_file": str(result_file),
            "log_file": str(log_file), "exe": str(exe)}


def capture_scene_render(settings, jobs: JobManager, project: Path, scene_path: str,
                         output_png: str, width: int = 1280, height: int = 720,
                         version: Optional[str] = None) -> dict:
    """Rendert die Kamera einer Szene headless in eine PNG (für visuelle Prüfung). Läuft OHNE
    -nographics (sonst schwarzes Bild) mit -force-d3d11."""
    res = run_method(settings, jobs, project, "RenderScene",
                     ["-mcpScene", scene_path, "-mcpOutput", output_png,
                      "-mcpWidth", str(width), "-mcpHeight", str(height)],
                     "render", version=version, nographics=False,
                     extra_unity_flags=["-force-d3d11"])
    if isinstance(res, dict):
        res["output_png"] = output_png
    return res


def analyze_scene(settings, jobs: JobManager, project: Path,
                  scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """Statische Performance-Analyse einer Szene (Polycount, Renderer/Material/Licht-Anzahl)."""
    extra = ["-mcpScene", scene_path] if scene_path else []
    return run_method(settings, jobs, project, "AnalyzeScene", extra, "analyze", version=version)


def dump_scene(settings, jobs: JobManager, project: Path, output_json: str,
               scene_path: Optional[str] = None, include_props: bool = True,
               version: Optional[str] = None) -> dict:
    """Liest die Szene als strukturiertes JSON zurück (Hierarchie/Transforms/Komponenten[+Werte])."""
    extra = ["-mcpOutput", output_json, "-mcpProps", "1" if include_props else "0"]
    if scene_path:
        extra += ["-mcpScene", scene_path]
    res = run_method(settings, jobs, project, "DumpScene", extra, "dump", version=version)
    if isinstance(res, dict):
        res["output_json"] = output_json
    return res


def inspect_gameobject(settings, jobs: JobManager, project: Path, target: str,
                       output_json: str, scene_path: Optional[str] = None,
                       version: Optional[str] = None) -> dict:
    """Liest EIN GameObject (per Name/Pfad) mit voller Komponenten-/Property-Tiefe als JSON."""
    extra = ["-mcpTarget", target, "-mcpOutput", output_json]
    if scene_path:
        extra += ["-mcpScene", scene_path]
    res = run_method(settings, jobs, project, "InspectGameObject", extra, "inspect", version=version)
    if isinstance(res, dict):
        res["output_json"] = output_json
    return res


def get_ui_layout(settings, jobs: JobManager, project: Path, output_json: str,
                  scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """VERSTEHEN (UI): liest Canvases + RectTransforms (Anker/Pivot/sizeDelta/berechnete Rects) als JSON."""
    extra = ["-mcpOutput", output_json]
    if scene_path:
        extra += ["-mcpScene", scene_path]
    res = run_method(settings, jobs, project, "GetUiLayout", extra, "uilayout", version=version)
    if isinstance(res, dict):
        res["output_json"] = output_json
    return res


def render_animation_strip(settings, jobs: JobManager, project: Path, clip: str, target: str,
                           out_dir: str, samples: int = 6, width: int = 480, height: int = 270,
                           scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """SEHEN: rendert einen AnimationClip als Frame-Serie (N Posen) auf ein Ziel-GameObject."""
    extra = ["-mcpClip", clip, "-mcpTarget", target, "-mcpOutput", out_dir,
             "-mcpSamples", str(samples), "-mcpWidth", str(width), "-mcpHeight", str(height)]
    if scene_path:
        extra += ["-mcpScene", scene_path]
    res = run_method(settings, jobs, project, "RenderAnimationStrip", extra, "animstrip",
                     version=version, nographics=False, extra_unity_flags=["-force-d3d11"])
    if isinstance(res, dict):
        res["out_dir"] = out_dir
    return res


def render_scene_multi(settings, jobs: JobManager, project: Path, out_dir: str,
                       angles: int = 4, wireframe: bool = False, width: int = 480, height: int = 360,
                       scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """SEHEN: rendert die Szene aus N Winkeln (Turntable), optional Wireframe (deckt Lücken/Z-Fighting auf)."""
    extra = ["-mcpOutput", out_dir, "-mcpAngles", str(angles),
             "-mcpWireframe", "1" if wireframe else "0",
             "-mcpWidth", str(width), "-mcpHeight", str(height)]
    if scene_path:
        extra += ["-mcpScene", scene_path]
    res = run_method(settings, jobs, project, "RenderMulti", extra, "rendermulti",
                     version=version, nographics=False, extra_unity_flags=["-force-d3d11"])
    if isinstance(res, dict):
        res["out_dir"] = out_dir
    return res


def run_play_scenario(settings, jobs: JobManager, project: Path, scene_path: str, output_json: str,
                      watch: Optional[list] = None, frames: int = 120,
                      version: Optional[str] = None) -> dict:
    """PRÜFEN: spielt die Szene im PlayMode, misst beobachtete Objekte (Bewegung) + [MCP_EVENT]-Logs."""
    csharp_templates.inject_scenario_probe(project)
    extra = ["-mcpScene", scene_path, "-mcpScenarioOut", output_json,
             "-mcpScenarioFrames", str(frames), "-mcpWatch", ";".join(watch or [])]
    res = run_method(settings, jobs, project, "RunPlayScenario", extra, "scenario",
                     version=version, use_quit=False)
    if isinstance(res, dict):
        res["output_json"] = output_json
    return res


def profile_play(settings, jobs: JobManager, project: Path, scene_path: str,
                 frames: int = 150, version: Optional[str] = None) -> dict:
    """SCHRITT 1 des Laufzeit-Profilings: baut einen Development-Player (mit Profiling-Probe) der Szene,
    als Job. Headless-Editor-PlayMode liefert KEINE Render-/Draw-Call-Zähler — daher der Player-Weg.
    Nach Build-Ende run_profiled_player(exe_path, perf_file, frames) aufrufen."""
    csharp_templates.inject_probe(project)
    run_dir = _make_run_dir(settings, "profile-build")
    build_dir = run_dir / "player"
    build_dir.mkdir(parents=True, exist_ok=True)
    exe = build_dir / "ProfileBuild.exe"
    perf_file = build_dir / "profile_result.json"
    res = build_player(settings, jobs, project, "win64", str(exe), scenes=[scene_path],
                       development=True, version=version)
    if isinstance(res, dict) and res.get("ok"):
        res["exe_path"] = str(exe)
        res["perf_file"] = str(perf_file)
        res["frames"] = frames
        res["next"] = "Nach Build-Ende: run_profiled_player(exe_path, perf_file, frames)."
    return res


def play_and_capture(settings, jobs: JobManager, project: Path, scene_path: str,
                     frames: int = 12, every: int = 6, width: int = 480, height: int = 270,
                     capture_dir: Optional[str] = None, version: Optional[str] = None) -> dict:
    """SEHEN: nimmt im Editor-PlayMode N Kamera-Frames als PNG-Serie auf (echtes Gameplay).
    Läuft mit Grafik (nographics=False + -force-d3d11); die McpCaptureProbe rendert + beendet."""
    csharp_templates.inject_capture_probe(project)
    if not capture_dir:
        capture_dir = str(_make_run_dir(settings, "capture") / "frames")
    Path(capture_dir).mkdir(parents=True, exist_ok=True)
    res = run_method(settings, jobs, project, "PlayAndCapture",
                     ["-mcpScene", scene_path, "-mcpCaptureDir", capture_dir,
                      "-mcpCaptureFrames", str(frames), "-mcpCaptureEvery", str(every),
                      "-mcpCaptureW", str(width), "-mcpCaptureH", str(height)],
                     "capture", version=version, nographics=False,
                     extra_unity_flags=["-force-d3d11"], use_quit=False)
    if isinstance(res, dict):
        res["capture_dir"] = capture_dir
    return res


def run_profiled_player(settings, jobs: JobManager, exe_path: str, perf_file: str,
                        frames: int = 150, width: int = 640, height: int = 360) -> dict:
    """SCHRITT 2: startet den gebauten Player im Fenster (mit GPU), sammelt N Frames und schreibt das
    Perf-JSON; der Player beendet sich selbst. Danach get_profile_result(perf_file)."""
    if not Path(exe_path).exists():
        return {"ok": False, "error": f"Player-Exe fehlt: {exe_path} (Build evtl. noch nicht fertig)."}
    args = ["-mcpPerfOut", perf_file, "-mcpFrames", str(frames),
            "-screen-width", str(width), "-screen-height", str(height),
            "-screen-fullscreen", "0", "-force-d3d11"]
    job_id = jobs.start("profile-run", exe_path, args, timeout=600, label="profile-run")
    return {"ok": True, "job_id": job_id, "perf_file": str(perf_file)}


def build_player(settings, jobs: JobManager, project: Path, build_target: str,
                 output: str, scenes: Optional[list[str]] = None,
                 development: bool = False, version: Optional[str] = None,
                 accept_apiupdate: bool = True) -> dict:
    extra = ["-mcpBuildTarget", normalize_build_target(build_target),
             "-mcpOutput", output]
    if scenes:
        extra += ["-mcpScenes", ";".join(scenes)]
    if development:
        extra.append("-mcpDevelopment")
    return run_method(settings, jobs, project, "Build", extra, "build",
                      version=version, accept_apiupdate=accept_apiupdate)


def export_package(settings, jobs: JobManager, project: Path, asset_paths: list[str],
                   output: str, version: Optional[str] = None) -> dict:
    extra = ["-mcpExportPaths", ";".join(asset_paths), "-mcpOutput", output]
    return run_method(settings, jobs, project, "ExportPackage", extra, "export",
                      version=version)


def project_info_live(settings, jobs: JobManager, project: Path,
                      version: Optional[str] = None) -> dict:
    return run_method(settings, jobs, project, "DumpInfo", [], "info", version=version)


def import_package(settings, jobs: JobManager, project: Path, package_path: str,
                   version: Optional[str] = None) -> dict:
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    run_dir = _make_run_dir(settings, "import")
    log_file = run_dir / "unity.log"
    args = _base_batch_args(project, log_file)
    args += ["-importPackage", package_path, "-quit"]
    job_id = jobs.start("import-package", exe, args, timeout=settings.editor_cli_timeout,
                        label=f"import {Path(package_path).name}")
    return {"ok": True, "job_id": job_id, "log_file": str(log_file), "exe": str(exe)}


def run_method_custom(settings, jobs: JobManager, project: Path, full_method: str,
                      extra_args: Optional[list[str]] = None, version: Optional[str] = None,
                      nographics: bool = True, use_quit: bool = True,
                      accept_apiupdate: bool = False) -> dict:
    """Führt eine BELIEBIGE statische Editor-Methode aus (mächtig — nur mit Bedacht)."""
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    run_dir = _make_run_dir(settings, "method")
    log_file = run_dir / "unity.log"
    args = _base_batch_args(project, log_file, nographics=nographics)
    args += ["-executeMethod", full_method]
    if use_quit:
        args.append("-quit")
    if accept_apiupdate:
        args.append("-accept-apiupdate")
    args += (extra_args or [])
    job_id = jobs.start("run-method", exe, args, timeout=settings.editor_cli_timeout,
                        label=full_method)
    return {"ok": True, "job_id": job_id, "log_file": str(log_file), "exe": str(exe)}


# --- Tests ------------------------------------------------------------------
def run_tests(settings, jobs: JobManager, project: Path, platform: str = "EditMode",
              test_filter: Optional[str] = None, categories: Optional[str] = None,
              assemblies: Optional[str] = None, results_path: Optional[str] = None,
              version: Optional[str] = None,
              player_heartbeat_timeout: Optional[int] = None) -> dict:
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    run_dir = _make_run_dir(settings, "tests")
    log_file = run_dir / "unity.log"
    xml = Path(results_path) if results_path else (run_dir / "results.xml")
    # WICHTIG: KEIN -quit zusammen mit -runTests (sonst wird die XML nicht geschrieben).
    args = ["-runTests", "-batchmode"]
    if platform.lower() in ("editmode", "playmode"):
        args.append("-nographics")
    args += ["-projectPath", str(project), "-testPlatform", platform,
             "-testResults", str(xml), "-logFile", str(log_file), "-forgetProjectPath"]
    if test_filter:
        args += ["-testFilter", test_filter]
    if categories:
        args += ["-testCategory", categories]
    if assemblies:
        args += ["-assemblyNames", assemblies]
    if player_heartbeat_timeout:
        args += ["-playerHeartbeatTimeout", str(player_heartbeat_timeout)]
    job_id = jobs.start("run-tests", exe, args, timeout=settings.editor_cli_timeout,
                        label=f"tests {platform} {project.name}")
    return {"ok": True, "job_id": job_id, "results_xml": str(xml),
            "log_file": str(log_file), "exe": str(exe)}


def check_compile(settings, jobs: JobManager, project: Path,
                  version: Optional[str] = None) -> dict:
    """Öffnet das Projekt headless (kompiliert alle Skripte) und quittiert. Compiler-Fehler
    landen im Log und werden anschließend per get_compile_result geparst — funktioniert auch,
    wenn der Code NICHT kompiliert (anders als -executeMethod)."""
    exe = resolve_editor_exe(settings, version, project)
    if not exe:
        return {"ok": False, "error": "Keine passende Unity.exe gefunden."}
    run_dir = _make_run_dir(settings, "compile")
    log_file = run_dir / "unity.log"
    args = ["-batchmode", "-nographics", "-silent-crashes", "-projectPath", str(project),
            "-logFile", str(log_file), "-quit"]
    job_id = jobs.start("compile-check", exe, args, timeout=settings.editor_cli_timeout,
                        label=f"compile {project.name}")
    return {"ok": True, "job_id": job_id, "log_file": str(log_file), "exe": str(exe)}
