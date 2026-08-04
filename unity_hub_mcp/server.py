"""Unity-Hub-MCP — FastMCP-Server (stdio).

Bündelt Hub-CLI, Editor-CLI, Datei-/JSON-Schicht, Log-Parsing, Prozess- und
Job-Steuerung sowie Deep-Links zu einem vollständigen Werkzeugkasten, mit dem
Claude Unity Hub + Unity-Editor real bedienen und automatisieren kann.

Sicherheit: verändernde/zerstörende Tools verlangen confirm=true (sonst Vorschau),
Schreibpfade müssen in erlaubten Roots liegen, kritische Dateien werden vor
Änderungen gesichert, jede Aktion wird (redigiert) ins Audit-Log geschrieben.
stdout ist dem Protokoll vorbehalten — es wird ausschließlich nach stderr geloggt.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP, Image
from mcp.types import ToolAnnotations

from . import (animation, asset_import, asserts, authoring, blender, csharp_templates, deeplinks,
               editor_cli, figma, gui, hub_cli, hub_settings, image_tools, krita,
               license as license_mod, logs, project_config, projects, releases, scene_builder,
               texpacker, textures, ui, unity_cli)
from .core import (SafetyError, get_logger, log_action, make_backup, read_json, redact)
from .process import JobManager, find_processes, kill_by_name, launch_detached
from .settings import load_settings

# --- Initialisierung --------------------------------------------------------
SETTINGS = load_settings()
LOGGER = get_logger(SETTINGS.log_file)
JOBS = JobManager(SETTINGS.jobs_dir)
mcp = FastMCP("unity-control")

# Annotations-Kürzel
RO = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
RO_NET = ToolAnnotations(readOnlyHint=True, openWorldHint=True)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
DESTRUCTIVE = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False)


# --- Hilfsfunktionen --------------------------------------------------------
def _summ(res) -> str:
    try:
        # Ergebnis vor dem Audit-Log redigieren (z.B. Lizenz-Entitlements/Token)
        return json.dumps(redact(res), ensure_ascii=False)[:1500]
    except Exception:
        return str(res)[:1500]


def _run(name: str, params: dict, fn) -> dict:
    """Führt fn() aus, fängt Fehler ab und schreibt ein Audit-Log."""
    try:
        res = fn()
        ok = res.get("ok", True) if isinstance(res, dict) else True
        log_action(SETTINGS.action_log, name, params, _summ(res), ok=ok)
        return res
    except SafetyError as e:
        log_action(SETTINGS.action_log, name, params, f"SafetyError: {e}", ok=False)
        return {"ok": False, "error": str(e)}
    except Exception as e:  # nie das Protokoll crashen
        LOGGER.exception("Tool %s failed", name)
        log_action(SETTINGS.action_log, name, params, f"{type(e).__name__}: {e}", ok=False)
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def _confirm_gate(confirm: bool, action: str, preview: dict):
    if not confirm:
        return {"ok": False, "needs_confirmation": True, "action": action,
                "preview": preview, "hint": "Aktion erneut mit confirm=true aufrufen."}
    return None


def _path_gate(paths: list):
    for p in paths:
        if p and not SETTINGS.is_within_allowed(Path(p)):
            return {"ok": False, "error": f"Pfad außerhalb erlaubter Arbeits-Roots: {p}",
                    "allowed_roots": [str(r) for r in SETTINGS.allowed_roots],
                    "hint": "config.json 'allowed_roots' oder UNITY_HUB_MCP_ALLOWED_ROOTS erweitern."}
    return None


# ===========================================================================
# 1) STATUS & PROZESSE
# ===========================================================================
@mcp.tool(annotations=RO)
def get_environment_status() -> dict:
    """Vollständiger Umgebungsstatus: Hub-Pfad/-Version, installierte Editoren, neue unity-CLI,
    Standard-Projektordner, erlaubte Roots, ob Hub/Editor laufen. Idealer Einstiegspunkt."""
    def go():
        hub_info = read_json(SETTINGS.hub_config_files["hub_info"]) or {}
        editors = editor_cli.installed_editor_versions(SETTINGS)
        return {
            "ok": True,
            "hub_exe": str(SETTINGS.hub_exe),
            "hub_exe_exists": SETTINGS.hub_exe.exists(),
            "hub_version": hub_info.get("version"),
            "editor_install_root": str(SETTINGS.editor_install_root),
            "secondary_install_root": str(SETTINGS.secondary_install_root)
                if SETTINGS.secondary_install_root else None,
            "installed_editors": editors,
            "new_unity_cli": unity_cli.status(SETTINGS),
            "blender_exe": str(SETTINGS.blender_exe) if SETTINGS.blender_exe else None,
            "krita_exe": str(SETTINGS.krita_exe) if SETTINGS.krita_exe else None,
            "default_project_dir": hub_settings.get_default_project_dir(SETTINGS)["directoryPath"],
            "allowed_roots": [str(r) for r in SETTINGS.allowed_roots],
            "data_dir": str(SETTINGS.data_dir),
            "hub_running": bool(find_processes("Unity Hub")),
            "editor_running": bool([p for p in find_processes("Unity")
                                    if "hub" not in (p.get("name") or "").lower()]),
        }
    return _run("get_environment_status", {}, go)


@mcp.tool(annotations=RO)
def check_hub_running() -> dict:
    """Prüft, ob Unity Hub aktuell läuft (Prozessliste)."""
    return _run("check_hub_running", {}, lambda: {
        "ok": True, "running": bool(find_processes("Unity Hub")),
        "processes": find_processes("Unity Hub")})


@mcp.tool(annotations=RO)
def list_unity_processes() -> dict:
    """Listet alle laufenden Unity-Prozesse (Hub und Editoren getrennt)."""
    def go():
        procs = find_processes("Unity")
        hub = [p for p in procs if "hub" in (p.get("name") or "").lower()]
        editors = [p for p in procs if "hub" not in (p.get("name") or "").lower()]
        return {"ok": True, "hub": hub, "editors": editors}
    return _run("list_unity_processes", {}, go)


@mcp.tool(annotations=WRITE)
def launch_hub() -> dict:
    """Startet die Unity-Hub-GUI (losgelöster Prozess)."""
    def go():
        if not SETTINGS.hub_exe.exists():
            return {"ok": False, "error": f"Hub nicht gefunden: {SETTINGS.hub_exe}"}
        pid = launch_detached(SETTINGS.hub_exe)
        return {"ok": True, "pid": pid}
    return _run("launch_hub", {}, go)


@mcp.tool(annotations=DESTRUCTIVE)
def close_hub(confirm: bool = False) -> dict:
    """Beendet alle Unity-Hub-Prozesse (NICHT die Editoren). Erfordert confirm=true."""
    gate = _confirm_gate(confirm, "close_hub", {"kills": "Unity Hub.exe"})
    if gate:
        return gate
    return _run("close_hub", {"confirm": confirm},
                lambda: {"ok": True, "killed": kill_by_name("Unity Hub")})


@mcp.tool(annotations=DESTRUCTIVE)
def stop_editor(confirm: bool = False) -> dict:
    """Beendet laufende Unity-Editor-Prozesse (Unity.exe), ohne den Hub. Erfordert confirm=true."""
    gate = _confirm_gate(confirm, "stop_editor", {"kills": "Unity.exe (Editoren)"})
    if gate:
        return gate

    def go():
        n = 0
        for p in find_processes("Unity"):
            if "hub" in (p.get("name") or "").lower():
                continue
            from .process import kill_pid
            if p.get("pid") and kill_pid(p["pid"]):
                n += 1
        return {"ok": True, "killed": n}
    return _run("stop_editor", {"confirm": confirm}, go)


# ===========================================================================
# 2) EDITOREN & INSTALLATION (Hub-CLI)
# ===========================================================================
@mcp.tool(annotations=RO)
def list_installed_editors() -> dict:
    """Listet installierte Unity-Editoren (Hub-CLI 'editors --installed')."""
    return _run("list_installed_editors", {}, lambda: hub_cli.list_installed(SETTINGS))


@mcp.tool(annotations=RO_NET)
def list_available_releases() -> dict:
    """Listet von Unity beworbene installierbare Releases (Hub-CLI, Online — kann dauern)."""
    return _run("list_available_releases", {}, lambda: hub_cli.list_releases(SETTINGS))


@mcp.tool(annotations=RO_NET)
def resolve_editor_changeset(version: str) -> dict:
    """Löst eine Editor-Version (z.B. '6000.4.10f1') über die Unity-Release-API zu Changeset +
    unityhub://-Deep-Link auf. Nötig für install_editor bei nicht-gelisteten Versionen."""
    return _run("resolve_editor_changeset", {"version": version},
                lambda: releases.resolve_changeset(version))


@mcp.tool(annotations=RO)
def get_editor_install_path() -> dict:
    """Gibt das aktuelle Editor-Installationsverzeichnis zurück (Hub-CLI 'install-path --get')."""
    return _run("get_editor_install_path", {}, lambda: hub_cli.get_install_path(SETTINGS))


@mcp.tool(annotations=WRITE)
def set_editor_install_path(path: str, confirm: bool = False) -> dict:
    """Setzt das Editor-Installationsverzeichnis (Hub-CLI 'install-path --set'). confirm=true nötig."""
    gate = _confirm_gate(confirm, "set_editor_install_path", {"path": path})
    if gate:
        return gate
    return _run("set_editor_install_path", {"path": path},
                lambda: hub_cli.set_install_path(SETTINGS, path))


@mcp.tool(annotations=WRITE)
def install_editor(version: str, changeset: Optional[str] = None,
                   modules: Optional[list[str]] = None, child_modules: bool = False,
                   confirm: bool = False) -> dict:
    """Installiert einen Unity-Editor (+ optionale Module) als Hintergrund-Job.
    changeset wird für nicht-gelistete Versionen benötigt (siehe resolve_editor_changeset).
    Module z.B.: android, ios, webgl, windows-il2cpp, mac-mono, linux-il2cpp, documentation.
    Fortschritt via get_job_status/read_job_output verfolgen. confirm=true nötig (großer Download)."""
    preview = {"version": version, "changeset": changeset, "modules": modules,
               "child_modules": child_modules}
    gate = _confirm_gate(confirm, "install_editor", preview)
    if gate:
        return gate
    return _run("install_editor", preview, lambda: {
        "ok": True,
        "job_id": hub_cli.start_install_editor(SETTINGS, JOBS, version, changeset,
                                               modules, child_modules),
        "note": "Installation läuft im Hintergrund."})


@mcp.tool(annotations=WRITE)
def install_editor_modules(version: str, modules: list[str], child_modules: bool = False,
                           confirm: bool = False) -> dict:
    """Fügt Module zu einem bereits installierten Editor hinzu (Hub-CLI 'install-modules').
    Läuft als Hintergrund-Job. confirm=true nötig."""
    preview = {"version": version, "modules": modules, "child_modules": child_modules}
    gate = _confirm_gate(confirm, "install_editor_modules", preview)
    if gate:
        return gate
    return _run("install_editor_modules", preview, lambda: {
        "ok": True,
        "job_id": hub_cli.start_install_modules(SETTINGS, JOBS, version, modules, child_modules)})


@mcp.tool(annotations=WRITE)
def add_existing_editor(editor_path: str, confirm: bool = False) -> dict:
    """Bindet einen außerhalb des Hubs installierten Editor ein (Hub-CLI 'editors --add'). confirm=true."""
    gate = _confirm_gate(confirm, "add_existing_editor", {"editor_path": editor_path})
    if gate:
        return gate
    return _run("add_existing_editor", {"editor_path": editor_path},
                lambda: hub_cli.add_editor(SETTINGS, editor_path))


@mcp.tool(annotations=WRITE)
def install_editor_via_deeplink(version: str, changeset: str) -> dict:
    """Startet die Editor-Installation über einen unityhub://-Deep-Link in der Hub-GUI
    (Alternative zur headless-Installation; nützlich wenn GUI-Bestätigung gewünscht)."""
    return _run("install_editor_via_deeplink", {"version": version, "changeset": changeset},
                lambda: deeplinks.install_editor(version, changeset))


# ===========================================================================
# 3) PROJEKTE (Hub-Liste + Dateien)
# ===========================================================================
@mcp.tool(annotations=RO)
def list_recent_projects() -> dict:
    """Listet die im Hub bekannten Projekte (aus projects-v1.json), nach Datum sortiert."""
    return _run("list_recent_projects", {}, lambda: projects.list_recent_projects(SETTINGS))


@mcp.tool(annotations=RO)
def get_project_info(project_path: str) -> dict:
    """Liest Projekt-Metadaten aus Dateien (schnell, ohne Editor-Start): Unity-Version, Changeset,
    productName/companyName/bundleVersion, Paketanzahl, Build-Szenen, Assets-Größe."""
    return _run("get_project_info", {"project_path": project_path},
                lambda: projects.get_project_info(SETTINGS, Path(project_path)))


@mcp.tool(annotations=WRITE)
def get_project_info_live(project_path: str, version: Optional[str] = None) -> dict:
    """Startet den Editor headless und liest Live-Infos (aktives BuildTarget, Scripting-Defines,
    aktive Szenen) via injiziertem C#-Skript. Läuft als Job; Ergebnis aus result_file lesen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("get_project_info_live", {"project_path": project_path},
                lambda: editor_cli.project_info_live(SETTINGS, JOBS, Path(project_path), version))


@mcp.tool(annotations=WRITE)
def create_project(project_path: str, version: Optional[str] = None,
                   confirm: bool = False) -> dict:
    """Erstellt ein neues, leeres Unity-Projekt (Unity.exe -createProject) als Job.
    version optional (sonst neuester installierter Editor). confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    gate = _confirm_gate(confirm, "create_project", {"project_path": project_path, "version": version})
    if gate:
        return gate
    return _run("create_project", {"project_path": project_path, "version": version},
                lambda: editor_cli.create_project(SETTINGS, JOBS, Path(project_path), version))


@mcp.tool(annotations=WRITE)
def open_project(project_path: str, version: Optional[str] = None) -> dict:
    """Öffnet ein Projekt in der Editor-GUI. Nutzt die neue unity-CLI ('unity open') falls vorhanden,
    sonst 'Unity.exe -projectPath' (Editor-Version aus ProjectVersion.txt)."""
    def go():
        uc = unity_cli.open_project(SETTINGS, project_path)
        if uc.get("available"):
            return uc
        return editor_cli.open_project_gui(SETTINGS, Path(project_path), version)
    return _run("open_project", {"project_path": project_path}, go)


@mcp.tool(annotations=WRITE)
def register_project_in_hub(project_path: str, force_hub_running: bool = False,
                            confirm: bool = False) -> dict:
    """Trägt ein vorhandenes Projekt in die Hub-Recents ein (schreibt projects-v1.json).
    Hub sollte geschlossen sein (sonst überschreibt er die Änderung). confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    gate = _confirm_gate(confirm, "register_project_in_hub", {"project_path": project_path})
    if gate:
        return gate
    return _run("register_project_in_hub", {"project_path": project_path},
                lambda: projects.register_project_in_hub(SETTINGS, Path(project_path),
                                                         force_hub_running))


@mcp.tool(annotations=DESTRUCTIVE)
def unregister_project_from_hub(project_path: str, force_hub_running: bool = False,
                                confirm: bool = False) -> dict:
    """Entfernt ein Projekt aus der Hub-Liste (löscht NICHT die Projektdateien). confirm=true nötig."""
    gate = _confirm_gate(confirm, "unregister_project_from_hub", {"project_path": project_path})
    if gate:
        return gate
    return _run("unregister_project_from_hub", {"project_path": project_path},
                lambda: projects.unregister_project_from_hub(SETTINGS, Path(project_path),
                                                             force_hub_running))


@mcp.tool(annotations=WRITE)
def set_project_favorite(project_path: str, favorite: bool = True,
                         force_hub_running: bool = False, confirm: bool = False) -> dict:
    """Setzt/entfernt den Favoriten-Stern eines Projekts in der Hub-Liste. confirm=true nötig."""
    gate = _confirm_gate(confirm, "set_project_favorite",
                         {"project_path": project_path, "favorite": favorite})
    if gate:
        return gate
    return _run("set_project_favorite", {"project_path": project_path, "favorite": favorite},
                lambda: projects.set_project_favorite(SETTINGS, Path(project_path),
                                                      favorite, force_hub_running))


# ===========================================================================
# 4) EDITOR-AUTOMATION (Build / Test / Import / Export / Methode)
# ===========================================================================
@mcp.tool(annotations=WRITE)
def build_player(project_path: str, build_target: str, output_path: str,
                 scenes: Optional[list[str]] = None, development: bool = False,
                 version: Optional[str] = None, confirm: bool = False) -> dict:
    """Baut einen Player (BuildPipeline.BuildPlayer via injiziertem C#) als Hintergrund-Job.
    build_target z.B.: win64, StandaloneWindows64, android, webgl, ios, linux64, osxuniversal.
    scenes optional (sonst aktivierte Build-Settings-Szenen). Ergebnis nach Jobende aus
    result_file lesen (get_build_result). confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    preview = {"project_path": project_path, "build_target": build_target,
               "output_path": output_path, "development": development}
    gate = _confirm_gate(confirm, "build_player", preview)
    if gate:
        return gate
    return _run("build_player", preview, lambda: editor_cli.build_player(
        SETTINGS, JOBS, Path(project_path), build_target, output_path,
        scenes=scenes, development=development, version=version))


@mcp.tool(annotations=WRITE)
def run_tests(project_path: str, platform: str = "EditMode",
              test_filter: Optional[str] = None, categories: Optional[str] = None,
              assemblies: Optional[str] = None, version: Optional[str] = None) -> dict:
    """Führt Unity-Tests via Test Framework aus (Job). platform: EditMode | PlayMode |
    StandaloneWindows64. Schreibt NUnit-XML; danach get_test_results aufrufen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("run_tests", {"project_path": project_path, "platform": platform},
                lambda: editor_cli.run_tests(SETTINGS, JOBS, Path(project_path), platform,
                                             test_filter, categories, assemblies, version=version))


@mcp.tool(annotations=RO)
def get_test_results(results_xml: str) -> dict:
    """Parst eine NUnit3-Ergebnis-XML (von run_tests) und liefert Pass/Fail-Zahlen + Fehlerdetails."""
    return _run("get_test_results", {"results_xml": results_xml},
                lambda: logs.parse_test_results(Path(results_xml)))


@mcp.tool(annotations=WRITE)
def check_compile(project_path: str, version: Optional[str] = None) -> dict:
    """Kompiliert alle Skripte des Projekts headless (öffnet+quittiert den Editor), als Job.
    Danach get_compile_result(log_file) für strukturierte Compiler-Fehler/Warnungen — funktioniert
    auch, wenn der Code NICHT kompiliert. Ideal für Schreiben→Prüfen→Auto-Fix-Schleifen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("check_compile", {"project_path": project_path},
                lambda: editor_cli.check_compile(SETTINGS, JOBS, Path(project_path), version))


@mcp.tool(annotations=RO)
def get_compile_result(log_file: str) -> dict:
    """Parst Compiler-Fehler/Warnungen (Datei/Zeile/Spalte/CS-Code/Meldung) aus einem Editor-Log
    (von check_compile, build_scene, build_player …)."""
    return _run("get_compile_result", {"log_file": log_file},
                lambda: logs.parse_compile_log(Path(log_file)))


@mcp.tool(annotations=WRITE)
def import_unitypackage(project_path: str, package_path: str, version: Optional[str] = None,
                        confirm: bool = False) -> dict:
    """Importiert ein .unitypackage headless in ein Projekt (Unity.exe -importPackage), als Job.
    confirm=true nötig (verändert Projekt-Assets)."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    preview = {"project_path": project_path, "package_path": package_path}
    gate = _confirm_gate(confirm, "import_unitypackage", preview)
    if gate:
        return gate
    return _run("import_unitypackage", preview, lambda: editor_cli.import_package(
        SETTINGS, JOBS, Path(project_path), package_path, version))


@mcp.tool(annotations=WRITE)
def export_unitypackage(project_path: str, asset_paths: list[str], output_path: str,
                        version: Optional[str] = None, confirm: bool = False) -> dict:
    """Exportiert Assets als .unitypackage (AssetDatabase.ExportPackage via C#), als Job.
    asset_paths sind projektrelativ (z.B. ['Assets/Prefabs']). confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    preview = {"project_path": project_path, "asset_paths": asset_paths, "output_path": output_path}
    gate = _confirm_gate(confirm, "export_unitypackage", preview)
    if gate:
        return gate
    return _run("export_unitypackage", preview, lambda: editor_cli.export_package(
        SETTINGS, JOBS, Path(project_path), asset_paths, output_path, version))


@mcp.tool(annotations=DESTRUCTIVE)
def run_editor_method(project_path: str, method: str, extra_args: Optional[list[str]] = None,
                      use_quit: bool = True, accept_apiupdate: bool = False,
                      version: Optional[str] = None, confirm: bool = False) -> dict:
    """Führt eine BELIEBIGE statische Editor-Methode headless aus (-executeMethod), als Job.
    Mächtig und potenziell riskant (führt projektinternen Code aus) — confirm=true nötig.
    method als 'Namespace.Klasse.Methode'. extra_args werden unverändert angehängt."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    preview = {"project_path": project_path, "method": method, "extra_args": extra_args}
    gate = _confirm_gate(confirm, "run_editor_method", preview)
    if gate:
        return gate
    return _run("run_editor_method", preview, lambda: editor_cli.run_method_custom(
        SETTINGS, JOBS, Path(project_path), method, extra_args, version,
        use_quit=use_quit, accept_apiupdate=accept_apiupdate))


@mcp.tool(annotations=WRITE)
def remove_automation_script(project_path: str, confirm: bool = False) -> dict:
    """Entfernt das vom Server injizierte C#-Automationsskript (Assets/Editor/MCP) wieder. confirm=true."""
    gate = _confirm_gate(confirm, "remove_automation_script", {"project_path": project_path})
    if gate:
        return gate
    return _run("remove_automation_script", {"project_path": project_path},
                lambda: {"ok": True, "removed": csharp_templates.remove(Path(project_path))})


# ===========================================================================
# 5) PAKETE (manifest.json)
# ===========================================================================
@mcp.tool(annotations=RO)
def list_project_packages(project_path: str) -> dict:
    """Listet die direkten Paket-Abhängigkeiten eines Projekts aus Packages/manifest.json."""
    return _run("list_project_packages", {"project_path": project_path},
                lambda: projects.list_packages(Path(project_path)))


@mcp.tool(annotations=WRITE)
def add_project_package(project_path: str, name: str, version: str,
                        confirm: bool = False) -> dict:
    """Fügt ein Paket zu Packages/manifest.json hinzu/ändert die Version (Backup wird erstellt).
    version kann SemVer, git-URL oder 'file:'-Pfad sein. confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    preview = {"project_path": project_path, "name": name, "version": version}
    gate = _confirm_gate(confirm, "add_project_package", preview)
    if gate:
        return gate
    return _run("add_project_package", preview,
                lambda: projects.add_package(SETTINGS, Path(project_path), name, version))


@mcp.tool(annotations=DESTRUCTIVE)
def remove_project_package(project_path: str, name: str, confirm: bool = False) -> dict:
    """Entfernt ein Paket aus Packages/manifest.json (Backup wird erstellt). confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    gate = _confirm_gate(confirm, "remove_project_package",
                         {"project_path": project_path, "name": name})
    if gate:
        return gate
    return _run("remove_project_package", {"project_path": project_path, "name": name},
                lambda: projects.remove_package(SETTINGS, Path(project_path), name))


# ===========================================================================
# 6) HUB-EINSTELLUNGEN
# ===========================================================================
@mcp.tool(annotations=RO)
def get_hub_settings() -> dict:
    """Liest die Unity-Hub-Einstellungen (user-settings.json): Theme, Tray, Download-Limit, Channel …"""
    return _run("get_hub_settings", {}, lambda: hub_settings.get_hub_settings(SETTINGS))


@mcp.tool(annotations=WRITE)
def update_hub_setting(key_path: str, value, confirm: bool = False) -> dict:
    """Setzt einen Hub-Einstellungswert (verschachtelt per '.', z.B. 'download.maxConcurrentDownloads'
    oder 'themeSource'). Backup wird erstellt; wirksam nach Hub-Neustart. confirm=true nötig."""
    gate = _confirm_gate(confirm, "update_hub_setting", {"key_path": key_path, "value": value})
    if gate:
        return gate
    return _run("update_hub_setting", {"key_path": key_path, "value": value},
                lambda: hub_settings.update_hub_setting(SETTINGS, key_path, value))


@mcp.tool(annotations=RO)
def get_default_project_dir() -> dict:
    """Gibt den Standardordner für neue Projekte zurück (projectDir.json)."""
    return _run("get_default_project_dir", {},
                lambda: hub_settings.get_default_project_dir(SETTINGS))


@mcp.tool(annotations=WRITE)
def set_default_project_dir(directory: str, confirm: bool = False) -> dict:
    """Setzt den Standardordner für neue Projekte (projectDir.json). confirm=true nötig."""
    gate = _confirm_gate(confirm, "set_default_project_dir", {"directory": directory})
    if gate:
        return gate
    return _run("set_default_project_dir", {"directory": directory},
                lambda: hub_settings.set_default_project_dir(SETTINGS, directory))


# ===========================================================================
# 7) LOGS, JOBS & DIAGNOSE
# ===========================================================================
@mcp.tool(annotations=RO)
def read_editor_log(previous: bool = False, tail_lines: int = 300) -> dict:
    """Liest die Unity-Editor-Logdatei (Editor.log bzw. Editor-prev.log), letzte tail_lines Zeilen."""
    return _run("read_editor_log", {"previous": previous},
                lambda: logs.read_editor_log(SETTINGS, previous, tail_lines))


@mcp.tool(annotations=RO)
def read_hub_logs(which: str = "info", tail_lines: int = 200) -> dict:
    """Liest die Unity-Hub-Logs. which: 'info' (info-log.json) oder 'install' (install-log.json)."""
    return _run("read_hub_logs", {"which": which},
                lambda: logs.read_hub_logs(SETTINGS, which, tail_lines))


@mcp.tool(annotations=RO)
def detect_errors_in_log(source: str = "editor", job_id: Optional[str] = None,
                         tail_lines: int = 600) -> dict:
    """Scannt ein Log auf Fehler/Exceptions. source: 'editor' | 'hub' | 'job' (mit job_id)."""
    def go():
        if source == "job" and job_id:
            text = JOBS.output(job_id, "stdout", tail_lines) + "\n" + \
                   JOBS.output(job_id, "stderr", tail_lines)
        elif source == "hub":
            text = logs.read_hub_logs(SETTINGS, "info", tail_lines)["content"]
        else:
            text = logs.read_editor_log(SETTINGS, False, tail_lines)["content"]
        return {"ok": True, "source": source, **logs.detect_errors(text)}
    return _run("detect_errors_in_log", {"source": source, "job_id": job_id}, go)


@mcp.tool(annotations=RO)
def get_job_status(job_id: str) -> dict:
    """Status eines Hintergrund-Jobs (Install/Build/Test/Import/Export/Methode)."""
    def go():
        st = JOBS.status(job_id)
        return st or {"ok": False, "error": f"Job nicht gefunden: {job_id}"}
    return _run("get_job_status", {"job_id": job_id}, go)


@mcp.tool(annotations=RO)
def read_job_output(job_id: str, stream: str = "stdout", tail_lines: int = 200) -> dict:
    """Liest die Ausgabe eines Jobs. stream: 'stdout' | 'stderr'."""
    return _run("read_job_output", {"job_id": job_id, "stream": stream},
                lambda: {"ok": True, "job_id": job_id, "stream": stream,
                         "output": JOBS.output(job_id, stream, tail_lines)})


@mcp.tool(annotations=RO)
def list_jobs(limit: int = 30) -> dict:
    """Listet die letzten Hintergrund-Jobs mit Status."""
    return _run("list_jobs", {}, lambda: {"ok": True, "jobs": JOBS.list_jobs(limit)})


@mcp.tool(annotations=DESTRUCTIVE)
def stop_job(job_id: str, confirm: bool = False) -> dict:
    """Bricht einen laufenden Job ab. confirm=true nötig."""
    gate = _confirm_gate(confirm, "stop_job", {"job_id": job_id})
    if gate:
        return gate
    return _run("stop_job", {"job_id": job_id},
                lambda: {"ok": JOBS.stop(job_id), "job_id": job_id})


@mcp.tool(annotations=RO)
def get_build_result(result_file: str) -> dict:
    """Liest das von build/export/info erzeugte Ergebnis-JSON (result_file aus dem jeweiligen Tool)."""
    def go():
        res = logs.extract_mcp_result(result_file)
        return {"ok": res is not None, "result": res,
                "note": None if res else "Noch kein Ergebnis — Job evtl. noch aktiv."}
    return _run("get_build_result", {"result_file": result_file}, go)


# ===========================================================================
# 8) LIZENZ (sicher)
# ===========================================================================
@mcp.tool(annotations=RO)
def get_license_status() -> dict:
    """Best-effort Lizenzstatus über den Unity Licensing Client (read-only)."""
    return _run("get_license_status", {}, lambda: license_mod.status(SETTINGS))


@mcp.tool(annotations=WRITE)
def create_manual_activation_file(version: Optional[str] = None, confirm: bool = False) -> dict:
    """Erzeugt eine manuelle Aktivierungsdatei (.alf) zum Hochladen auf license.unity3d.com. confirm=true."""
    gate = _confirm_gate(confirm, "create_manual_activation_file", {"version": version})
    if gate:
        return gate
    return _run("create_manual_activation_file", {"version": version},
                lambda: license_mod.create_manual_activation_file(SETTINGS, version))


@mcp.tool(annotations=WRITE)
def apply_license_file(ulf_path: str, version: Optional[str] = None,
                       confirm: bool = False) -> dict:
    """Wendet eine heruntergeladene .ulf-Lizenzdatei an (manuelle Aktivierung, Schritt 3). confirm=true."""
    gate = _confirm_gate(confirm, "apply_license_file", {"ulf_path": ulf_path})
    if gate:
        return gate
    return _run("apply_license_file", {"ulf_path": ulf_path},
                lambda: license_mod.apply_license_file(SETTINGS, ulf_path, version))


# ===========================================================================
# 9) DEEP-LINKS / GUI-BRÜCKE
# ===========================================================================
@mcp.tool(annotations=WRITE)
def open_create_project_ui() -> dict:
    """Öffnet die 'Neues Projekt'-Oberfläche im Hub (Deep-Link)."""
    return _run("open_create_project_ui", {}, deeplinks.open_create_project_ui)


@mcp.tool(annotations=WRITE)
def open_package_install_ui(package_and_version: str) -> dict:
    """Öffnet im aktiven Editor den Package-Manager-Install für ein Paket (Deep-Link),
    z.B. 'com.unity.cinemachine@2.9.7'."""
    return _run("open_package_install_ui", {"package": package_and_version},
                lambda: deeplinks.install_package_ui(package_and_version))


@mcp.tool(annotations=WRITE)
def open_deep_link(link: str) -> dict:
    """Öffnet einen beliebigen unityhub://-Deep-Link."""
    return _run("open_deep_link", {"link": link}, lambda: deeplinks.open_link(link))


@mcp.tool(annotations=RO)
def screenshot_desktop() -> dict:
    """Erstellt einen Desktop-Screenshot (PNG) zur Sichtprüfung des aktuellen GUI-Zustands."""
    return _run("screenshot_desktop", {}, lambda: ui.screenshot(SETTINGS))


# ===========================================================================
# 10) BACKUPS & SICHERHEIT
# ===========================================================================
@mcp.tool(annotations=RO)
def list_backups(limit: int = 50) -> dict:
    """Listet die vom Server erstellten Datei-Backups (neueste zuerst)."""
    def go():
        items = []
        for f in sorted(SETTINGS.backups_dir.glob("*.bak"),
                        key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
            items.append({"backup": str(f), "size": f.stat().st_size,
                          "modified": int(f.stat().st_mtime)})
        return {"ok": True, "count": len(items), "backups": items}
    return _run("list_backups", {}, go)


@mcp.tool(annotations=DESTRUCTIVE)
def restore_backup(backup_file: str, target_path: str, confirm: bool = False) -> dict:
    """Stellt eine gesicherte Datei an target_path wieder her (die aktuelle Datei wird vorher
    erneut gesichert). confirm=true nötig."""
    pg = _path_gate([target_path])
    if pg:
        return pg
    gate = _confirm_gate(confirm, "restore_backup",
                         {"backup_file": backup_file, "target_path": target_path})
    if gate:
        return gate

    def go():
        src = Path(backup_file)
        if not src.exists():
            return {"ok": False, "error": f"Backup nicht gefunden: {backup_file}"}
        tgt = Path(target_path)
        pre = make_backup(tgt, SETTINGS.backups_dir) if tgt.exists() else None
        import shutil
        tgt.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, tgt)
        return {"ok": True, "restored_to": target_path,
                "pre_restore_backup": str(pre) if pre else None}
    return _run("restore_backup", {"backup_file": backup_file, "target_path": target_path}, go)


# ===========================================================================
# 11) GAME-AUTHORING (Code & Szenen — „Game from scratch")
# ===========================================================================
@mcp.tool(annotations=WRITE)
def write_script(project_path: str, rel_path: str, content: str) -> dict:
    """Schreibt ein C#-Skript (MonoBehaviour etc.) ins Projekt, z.B.
    rel_path='Assets/Scripts/PlayerController.cs'. Überschreibt mit Backup. Path-Sandbox aktiv.
    Kernbaustein für Game-Logik; danach via build_scene als Komponente per Klassenname anhängbar."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("write_script", {"project_path": project_path, "rel_path": rel_path},
                lambda: authoring.write_script(SETTINGS, Path(project_path), rel_path, content))


@mcp.tool(annotations=WRITE)
def write_text_asset(project_path: str, rel_path: str, content: str) -> dict:
    """Schreibt eine beliebige Textdatei ins Projekt (JSON, .asmdef, .shader, .txt, .csv …).
    Path-Sandbox + Backup."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("write_text_asset", {"project_path": project_path, "rel_path": rel_path},
                lambda: authoring.write_text_asset(SETTINGS, Path(project_path), rel_path, content))


@mcp.tool(annotations=RO)
def read_project_file(project_path: str, rel_path: str, max_bytes: int = 200000) -> dict:
    """Liest eine Projektdatei als Text (z.B. ein Skript oder eine Config)."""
    return _run("read_project_file", {"project_path": project_path, "rel_path": rel_path},
                lambda: authoring.read_project_file(Path(project_path), rel_path, max_bytes))


@mcp.tool(annotations=WRITE)
def import_external_asset(project_path: str, source_path: str, dest_rel: str) -> dict:
    """Kopiert eine externe Datei (Modell/Textur/Audio …) nach dest_rel (unter Assets/) ins Projekt.
    Unity importiert sie beim nächsten Editor-Lauf; Feintuning danach via configure_asset_import."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("import_external_asset", {"project_path": project_path, "dest_rel": dest_rel},
                lambda: authoring.import_external_asset(SETTINGS, Path(project_path), source_path, dest_rel))


@mcp.tool(annotations=RO)
def list_project_assets(project_path: str, subdir: str = "Assets", pattern: str = "*",
                        limit: int = 300) -> dict:
    """Listet Asset-Dateien eines Projekts (rekursiv, ohne .meta). pattern z.B. '*.cs'."""
    return _run("list_project_assets", {"project_path": project_path, "subdir": subdir},
                lambda: authoring.list_project_assets(Path(project_path), subdir, pattern, limit))


@mcp.tool(annotations=WRITE)
def create_project_folder(project_path: str, rel_path: str) -> dict:
    """Erstellt einen Ordner im Projekt (z.B. 'Assets/Scripts'). Path-Sandbox aktiv."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("create_project_folder", {"project_path": project_path, "rel_path": rel_path},
                lambda: authoring.create_folder(Path(project_path), rel_path))


@mcp.tool(annotations=DESTRUCTIVE)
def delete_project_asset(project_path: str, rel_path: str, confirm: bool = False) -> dict:
    """Löscht eine Asset-Datei (+ .meta) nach Backup. confirm=true nötig."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    gate = _confirm_gate(confirm, "delete_project_asset",
                         {"project_path": project_path, "rel_path": rel_path})
    if gate:
        return gate
    return _run("delete_project_asset", {"project_path": project_path, "rel_path": rel_path},
                lambda: authoring.delete_asset(SETTINGS, Path(project_path), rel_path))


@mcp.tool(annotations=WRITE)
def build_scene(project_path: str, spec: dict) -> dict:
    """Baut aus einer JSON-Spezifikation eine echte .unity-Szene (via injiziertes C#), als Job.

    spec = {
      "scenePath": "Assets/Scenes/Game.unity",
      "addToBuildSettings": true,
      "gameObjects": [
        {"name":"Main Camera","camera":true,"position":[0,1,-10]},
        {"name":"Sun","light":{"type":"Directional","intensity":1.0},"rotation":[50,-30,0]},
        {"name":"Floor","primitive":"Plane","scale":[5,1,5]},
        {"name":"Player","primitive":"Capsule","position":[0,1,0],"tag":"Player",
         "components":["Rigidbody","PlayerController"]}
      ]
    }
    components dürfen eingebaute Typen (Rigidbody, BoxCollider …) ODER eigene MonoBehaviour-
    Klassennamen sein (vorher per write_script anlegen).

    PROFI-Features pro gameObject (optional):
      "material": {"color":[r,g,b],"metallic":0.0,"smoothness":0.6,"emission":[r,g,b],"emissionIntensity":2.0,
                   "mainTexture":"Assets/.../baseColor.png","normalMap":"Assets/.../normal.png",
                   "occlusionMap":"Assets/.../ao.png","metallicGlossMap":"Assets/.../mask.png","normalScale":1.0}
                  (URP-aware, wird als .mat gespeichert+zugewiesen; PBR-Maps automatisch korrekt
                   importiert: normalMap→NormalMap+_NORMALMAP, ao/mask→linear. Maps z.B. via
                   download_pbr_material / download_polyhaven_texture holen = Premium-Look)
      "physicMaterial": {"bounciness":0.8,"dynamicFriction":0.3,"staticFriction":0.4}
      "props": Komponenten-Properties setzen (Werte/Referenzen/Assets/Enums/Vektoren/Farben), z.B.
          {"component":"Rigidbody","name":"mass","value":2.0}
          {"component":"Rigidbody","name":"linearDamping","value":0.5}      # Unity-6-Name (alt: drag)
          {"component":"Rigidbody","name":"constraints","enum":"FreezeRotationX|FreezeRotationZ"}
          {"component":"CameraFollow","name":"target","ref":"Player"}        # Referenz auf Scene-Objekt
          {"component":"AudioSource","name":"clip","asset":"Assets/Audio/x.wav"}
          {"component":"Light","name":"color","color":[1,0.9,0.7]}
      "prefab": "Assets/Prefabs/X.prefab"   # statt primitive eine Prefab-Instanz erzeugen
      "isStatic": true, "tag":"Player", "layer":8, "parent":"OtherObjectName"
    Top-Level optional:
      "environment": {"ambientMode":"Trilight","ambient":[r,g,b],"skyboxMaterial":"Assets/...","fog":true,"fogColor":[..],"fogDensity":0.01}
      "postProcessing": {"bloom":{"intensity":1.2,"threshold":0.9,"scatter":0.7},
                         "colorAdjustments":{"postExposure":0.2,"contrast":10,"saturation":15},
                         "vignette":{"intensity":0.3},"tonemapping":{"mode":"ACES"},
                         "antialiasing":"SubpixelMorphologicalAntiAliasing"}  (URP; Bloom braucht emissive/HDR-Quellen)
      "saveAsPrefabs": [{"object":"Enemy","path":"Assets/Prefabs/Enemy.prefab"}]
    Ergebnis via get_build_result(result_file)."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("build_scene", {"project_path": project_path,
                                "scene": spec.get("scenePath") if isinstance(spec, dict) else None},
                lambda: scene_builder.build_scene(SETTINGS, JOBS, Path(project_path), spec))


@mcp.tool(annotations=WRITE)
def configure_project(project_path: str, config: dict) -> dict:
    """Setzt Projekt-Einstellungen (Job): PlayerSettings (productName/companyName/bundleVersion/
    Auflösung/fullScreenMode/runInBackground/colorSpace), Quality-Level, sowie eigene Tags und Layer.

    config = {
      "productName":"My Game","companyName":"My Studio","bundleVersion":"1.0.0",
      "defaultWidth":1920,"defaultHeight":1080,"fullScreenMode":"FullScreenWindow",
      "runInBackground":true,"colorSpace":"Linear","qualityLevel":5,
      "tags":["Player","Enemy"],"layers":{"8":"Ground","9":"Interactable"}
    }
    Layer-Indizes müssen 8..31 sein (0..7 sind reserviert)."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("configure_project", {"project_path": project_path},
                lambda: project_config.configure_project(SETTINGS, JOBS, Path(project_path), config))


@mcp.tool(annotations=WRITE)
def capture_scene_render(project_path: str, scene_path: str, output_png: str,
                         width: int = 1280, height: int = 720,
                         version: Optional[str] = None) -> dict:
    """Rendert die Kamera einer Szene headless in eine PNG (Job) — für **visuelle Prüfung**:
    Claude kann die PNG anschließend per Bild-Werkzeug ansehen und Shader-/Clipping-/Layout-Fehler
    erkennen. Läuft bewusst OHNE -nographics (mit -force-d3d11), sonst schwarzes Bild.
    Nach Jobende `output_png` mit dem Read-/Bildwerkzeug öffnen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("capture_scene_render", {"project_path": project_path, "scene_path": scene_path,
                                         "output_png": output_png},
                lambda: editor_cli.capture_scene_render(SETTINGS, JOBS, Path(project_path),
                                                        scene_path, output_png, width, height, version))


@mcp.tool(annotations=WRITE)
def analyze_scene_performance(project_path: str, scene_path: Optional[str] = None,
                              version: Optional[str] = None) -> dict:
    """Statische Performance-Analyse einer Szene (Job): Dreiecke/Vertices, Mesh-/Renderer-Anzahl,
    eindeutige Materialien (Draw-Call-Proxy), Lichter/Echtzeitlichter. Ergebnis via
    get_build_result(result_file) — liefert Budget-Daten zum Optimieren ohne Play-Modus."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("analyze_scene_performance", {"project_path": project_path, "scene_path": scene_path},
                lambda: editor_cli.analyze_scene(SETTINGS, JOBS, Path(project_path), scene_path, version))


# --- Vision & Verify: sehen / verstehen / prüfen ---------------------------
@mcp.tool(annotations=WRITE)
def dump_scene(project_path: str, output_json: str, scene_path: Optional[str] = None,
               include_props: bool = True, version: Optional[str] = None) -> dict:
    """**VERSTEHEN:** liest die Szene als strukturiertes JSON zurück (Job) — Hierarchie, Transforms,
    Komponenten und (optional) deren Property-Werte. So sieht Claude EXAKT, was in der gebauten Szene
    steht, statt es zu vermuten. Danach `output_json` lesen bzw. mit assert_scene prüfen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("dump_scene", {"project_path": project_path, "scene_path": scene_path},
                lambda: editor_cli.dump_scene(SETTINGS, JOBS, Path(project_path), output_json,
                                              scene_path, include_props, version))


@mcp.tool(annotations=WRITE)
def inspect_gameobject(project_path: str, target: str, output_json: str,
                       scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """**VERSTEHEN:** liest EIN GameObject (per Name oder '.../Pfad') mit voller Komponenten-/
    Property-Tiefe als JSON (Job). Ideal, um ein konkretes Objekt (Player, Kamera) genau zu verstehen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("inspect_gameobject", {"project_path": project_path, "target": target},
                lambda: editor_cli.inspect_gameobject(SETTINGS, JOBS, Path(project_path), target,
                                                      output_json, scene_path, version))


@mcp.tool(annotations=RO)
def assert_scene(dump_json: str, rules: list) -> dict:
    """**PRÜFEN:** wertet Regeln gegen ein dump_scene-JSON aus (Soll/Ist). Jede Regel hat `gameObject`
    (Name oder '.../Pfad') plus Bedingungen: `exists`, `active`, `hasComponent`, `componentCount`,
    `minChildren`, oder `component`+`prop`+`equals`. ok=True nur wenn ALLE Regeln erfüllt sind.
    Beispiel: [{"gameObject":"Player","hasComponent":"Rigidbody"},
              {"gameObject":"Main Camera","component":"CameraFollow","prop":"target","equals":"Player"}]."""
    return _run("assert_scene", {"dump_json": dump_json, "rule_count": len(rules or [])},
                lambda: asserts.assert_scene(dump_json, rules))


@mcp.tool(annotations=RO)
def visual_diff(image_a: str, image_b: str, out_diff: Optional[str] = None,
                threshold: int = 12) -> dict:
    """**PRÜFEN:** vergleicht zwei Renders (z.B. Baseline vs. aktuell) pixelweise — liefert
    mean/max-Abweichung + Anteil geänderter Pixel und schreibt optional eine Diff-Heatmap nach
    out_diff. So fängt Claude visuelle Regressionen und belegt Änderungen mit Zahlen + Bild."""
    return _run("visual_diff", {"image_a": image_a, "image_b": image_b},
                lambda: image_tools.visual_diff(image_a, image_b, out_diff, threshold))


@mcp.tool(annotations=RO)
def read_image(path: str, max_side: int = 1280) -> Image:
    """**SEHEN:** gibt eine Bilddatei (Render/Screenshot) als echtes **MCP-Bild-Inhaltselement**
    zurück, sodass Claude das Bild DIREKT im Tool-Ergebnis sieht — ohne separaten Datei-Lesevorgang.
    Ideal direkt nach capture_scene_render / play_and_capture / render_animation_strip /
    blender_render_preview. Wird für kompakte Ergebnisse auf max_side heruntergerechnet."""
    p = Path(path)
    if not p.exists():
        raise SafetyError(f"Bild nicht gefunden: {path}")
    data, fmt = image_tools.encode_for_display(path, max_side)
    log_action(SETTINGS.action_log, "read_image", {"path": path}, '{"ok": true}', ok=True)
    return Image(data=data, format=fmt)


@mcp.tool(annotations=WRITE)
def play_and_capture(project_path: str, scene_path: str, frames: int = 12, every: int = 6,
                     width: int = 480, height: int = 270, capture_dir: Optional[str] = None,
                     version: Optional[str] = None) -> dict:
    """**SEHEN:** spielt die Szene im Editor-PlayMode und nimmt **N Kamera-Frames als PNG-Serie** auf
    (Job) — so sieht Claude ECHTES Gameplay (Bewegung/Physik), nicht nur ein Standbild. `frames` =
    Anzahl Aufnahmen, `every` = Frames Abstand dazwischen. Nach Jobende die Frames mit tile_strip
    (image_tools) zu einem Kontaktbogen montieren und per read_image ansehen — oder einzeln."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("play_and_capture", {"project_path": project_path, "scene_path": scene_path,
                                     "frames": frames},
                lambda: editor_cli.play_and_capture(SETTINGS, JOBS, Path(project_path), scene_path,
                                                    frames, every, width, height, capture_dir, version))


@mcp.tool(annotations=WRITE)
def get_ui_layout(project_path: str, output_json: str, scene_path: Optional[str] = None,
                  version: Optional[str] = None) -> dict:
    """**VERSTEHEN (UI):** liest alle Canvases + RectTransforms als JSON (Job) — Anker, Pivot, sizeDelta
    und berechnete Screen-Rects (worldRect: [xMin,yMin,xMax,yMax]). So prüft Claude UI-Layout,
    Überlappungen oder ob Elemente aus dem sichtbaren Bereich rutschen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("get_ui_layout", {"project_path": project_path, "scene_path": scene_path},
                lambda: editor_cli.get_ui_layout(SETTINGS, JOBS, Path(project_path), output_json,
                                                 scene_path, version))


@mcp.tool(annotations=WRITE)
def render_animation_strip(project_path: str, clip: str, target: str, out_dir: str,
                           samples: int = 6, width: int = 480, height: int = 270,
                           scene_path: Optional[str] = None, version: Optional[str] = None) -> dict:
    """**SEHEN:** rendert einen AnimationClip als **Frame-Serie (N Posen)** auf ein Ziel-GameObject (Job).
    clip = '.anim'-Pfad oder 'Modell.fbx::ClipName'; target = GameObject-Name. Danach die PNGs mit
    tile_strip montieren + read_image ansehen — so prüft Claude, ob eine Animation stimmt."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("render_animation_strip", {"project_path": project_path, "clip": clip, "target": target},
                lambda: editor_cli.render_animation_strip(SETTINGS, JOBS, Path(project_path), clip, target,
                                                          out_dir, samples, width, height, scene_path, version))


@mcp.tool(annotations=WRITE)
def render_scene_multi(project_path: str, out_dir: str, angles: int = 4, wireframe: bool = False,
                       width: int = 480, height: int = 360, scene_path: Optional[str] = None,
                       version: Optional[str] = None) -> dict:
    """**SEHEN:** rendert die Szene aus **N Winkeln (Turntable)** in eine PNG-Serie (Job), optional als
    **Wireframe** (deckt Lücken/Z-Fighting/Skalierungsfehler auf, die ein Standbild verbirgt). Danach
    mit tile_strip montieren + read_image ansehen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("render_scene_multi", {"project_path": project_path, "angles": angles, "wireframe": wireframe},
                lambda: editor_cli.render_scene_multi(SETTINGS, JOBS, Path(project_path), out_dir,
                                                      angles, wireframe, width, height, scene_path, version))


@mcp.tool(annotations=WRITE)
def run_play_scenario(project_path: str, scene_path: str, output_json: str,
                      watch: Optional[list] = None, frames: int = 120,
                      version: Optional[str] = None) -> dict:
    """**PRÜFEN:** spielt die Szene im PlayMode und misst den **Laufzeit-Zustand** (Job): für jedes
    beobachtete GameObject in `watch` Start-/End-Position, ob es sich bewegt hat + Distanz, ob es am
    Ende noch existiert — plus alle Debug.Log-Zeilen mit dem Marker `[MCP_EVENT]`. So belegt Claude
    Verhalten ('Player bewegt sich vorwärts', 'Münze eingesammelt') statt es nur anzunehmen."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("run_play_scenario", {"project_path": project_path, "scene_path": scene_path},
                lambda: editor_cli.run_play_scenario(SETTINGS, JOBS, Path(project_path), scene_path,
                                                     output_json, watch, frames, version))


@mcp.tool(annotations=WRITE)
def profile_play(project_path: str, scene_path: str, frames: int = 150,
                 version: Optional[str] = None) -> dict:
    """Laufzeit-Profiling SCHRITT 1 (Job): baut einen **Development-Player** der Szene (inkl. Profiling-
    Probe). Echte Draw-Call-/Frame-Zeit-Werte gibt es nur im laufenden Player (Headless-Editor liefert
    0 Render-Zähler). Liefert `exe_path` + `perf_file`. Nach Build-Ende → run_profiled_player,
    dann get_profile_result."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("profile_play", {"project_path": project_path, "scene_path": scene_path},
                lambda: editor_cli.profile_play(SETTINGS, JOBS, Path(project_path), scene_path, frames, version))


@mcp.tool(annotations=WRITE)
def run_profiled_player(exe_path: str, perf_file: str, frames: int = 150,
                        width: int = 640, height: int = 360) -> dict:
    """Laufzeit-Profiling SCHRITT 2 (Job): startet den von profile_play gebauten Player im Fenster
    (mit GPU), misst N Frames (Frame-Zeit/FPS/Draw Calls/Speicher/GC) und schreibt das Perf-JSON;
    der Player beendet sich selbst. Danach get_profile_result(perf_file)."""
    return _run("run_profiled_player", {"exe_path": exe_path, "perf_file": perf_file},
                lambda: editor_cli.run_profiled_player(SETTINGS, JOBS, exe_path, perf_file, frames, width, height))


@mcp.tool(annotations=RO)
def get_profile_result(perf_file: str) -> dict:
    """Liest das Profiling-Ergebnis: avgFrameMs, avgFps, maxMemMB, avgGcAllocBytes, maxDrawCalls/
    maxSetPass/maxTriangles, renderCountersValid."""
    return _run("get_profile_result", {"perf_file": perf_file},
                lambda: logs.read_profile(Path(perf_file)))


@mcp.tool(annotations=WRITE)
def configure_asset_import(project_path: str, asset_path: str, settings_props: list) -> dict:
    """Setzt Import-Einstellungen eines Assets (Job) und reimportiert. asset_path ist projektrelativ
    (z.B. 'Assets/Textures/hero.png'). settings_props = Liste von {name, value} oder {name, enum}:
      Texturen: maxTextureSize(int), textureCompression(enum Uncompressed/Compressed/CompressedHQ/LQ),
                crunchedCompression(bool), mipmapEnabled(bool), isReadable(bool), textureType(enum)
      Modelle:  globalScale(float), meshCompression(enum Off/Low/Medium/High), materialImportMode(enum),
                animationType(enum), optimizeMeshPolygons(bool), optimizeMeshVertices(bool)
      Audio:    forceToMono(bool)"""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("configure_asset_import", {"project_path": project_path, "asset_path": asset_path},
                lambda: asset_import.configure_asset_import(SETTINGS, JOBS, Path(project_path),
                                                            asset_path, settings_props))


@mcp.tool(annotations=WRITE)
def create_animation_clip(project_path: str, spec: dict) -> dict:
    """Erzeugt eine AnimationClip (.anim, Job) aus Keyframe-Kurven — prozedurale Animation ohne
    externe Assets (z.B. Idle-Bob, Pulsieren, Rotation).
    spec = {"path":"Assets/Anims/Bob.anim","frameRate":30,"loop":true,
            "curves":[{"relativePath":"Visual","type":"Transform","property":"localPosition.y",
                       "keys":[{"t":0,"v":0},{"t":0.5,"v":0.25},{"t":1,"v":0}]}]}"""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("create_animation_clip", {"project_path": project_path,
                                          "path": spec.get("path") if isinstance(spec, dict) else None},
                lambda: animation.create_animation_clip(SETTINGS, JOBS, Path(project_path), spec))


@mcp.tool(annotations=WRITE)
def build_animator_controller(project_path: str, spec: dict) -> dict:
    """Baut einen Animator-Controller (.controller, Job) mit States, Parametern und Transitions —
    macht Charaktere animiert (Idle/Run/Jump). Clips referenzieren via '.anim'-Pfad oder
    'Pfad.fbx::ClipName'. Danach den Controller per build_scene an einen Animator hängen:
    components:["Animator"], props:[{"component":"Animator","name":"runtimeAnimatorController",
    "asset":"Assets/Animators/Player.controller"}].
    spec = {"path":"...","parameters":[{"name":"Speed","type":"Float"}],"defaultState":"Idle",
            "states":[{"name":"Idle","clip":"..."},{"name":"Run","clip":"..."}],
            "transitions":[{"from":"Idle","to":"Run","conditions":[{"param":"Speed","mode":"Greater","threshold":0.1}]}]}
    Parameter-Typen: Float/Int/Bool/Trigger. Condition-Modi: Greater/Less/If/IfNot/Equals/NotEqual."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("build_animator_controller", {"project_path": project_path,
                                              "path": spec.get("path") if isinstance(spec, dict) else None},
                lambda: animation.build_animator_controller(SETTINGS, JOBS, Path(project_path), spec))


@mcp.tool(annotations=WRITE)
def create_sprite(project_path: str, path: str, width: int = 128, height: int = 128,
                  color: Optional[list] = None, shape: str = "square") -> dict:
    """Erzeugt einen prozeduralen Platzhalter-Sprite (PNG → als Sprite importiert, Job) für 2D-Spiele
    ohne externe Art. shape: 'square' | 'circle'. Danach via build_scene an einen 'SpriteRenderer'
    hängen (components:['SpriteRenderer'], props:[{component:'SpriteRenderer',name:'sprite',asset:path}]).
    2D-Kamera: props {component:'Camera',name:'orthographic',value:true} + 'orthographicSize'. 2D-Physik:
    Komponenten 'Rigidbody2D' / 'BoxCollider2D' / 'CircleCollider2D'."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("create_sprite", {"project_path": project_path, "path": path},
                lambda: asset_import.create_sprite(SETTINGS, JOBS, Path(project_path), path,
                                                   width, height, color, shape))


@mcp.tool(annotations=WRITE)
def list_animation_clips(project_path: str, asset_path: str) -> dict:
    """Listet die AnimationClip-Namen in einem importierten Asset (FBX/.anim, Job) — z.B. um die
    Clip-Namen eines Mixamo-/Asset-Pack-Charakters für build_animator_controller zu erfahren.
    Ergebnis via get_build_result(result_file) -> result.clips."""
    pg = _path_gate([project_path])
    if pg:
        return pg
    return _run("list_animation_clips", {"project_path": project_path, "asset_path": asset_path},
                lambda: animation.list_animation_clips(SETTINGS, JOBS, Path(project_path), asset_path))


# ===========================================================================
# 12) GUI-AUTOMATION (echte Klicks/Tastatur — Hub stark, Editor per Koordinaten)
# ===========================================================================
@mcp.tool(annotations=RO)
def gui_list_windows(name_filter: Optional[str] = None) -> dict:
    """Listet sichtbare Top-Level-Fenster (Titel, Klasse, Handle, Position). Filter z.B. 'Unity'."""
    return _run("gui_list_windows", {"name_filter": name_filter},
                lambda: gui.list_windows(name_filter))


@mcp.tool(annotations=RO)
def gui_inspect_window(title: str, max_nodes: int = 120) -> dict:
    """Listet den UIA-Steuerelementbaum eines Fensters (Buttons/Texte/IDs) — ideal für den Hub."""
    return _run("gui_inspect_window", {"title": title},
                lambda: gui.inspect_window(title, max_nodes))


@mcp.tool(annotations=WRITE)
def gui_focus_window(title: str) -> dict:
    """Bringt ein Fenster in den Vordergrund (Teil-Titel genügt)."""
    return _run("gui_focus_window", {"title": title}, lambda: gui.focus_window(title))


@mcp.tool(annotations=WRITE)
def gui_click(x: int, y: int, button: str = "left", double: bool = False) -> dict:
    """Klickt an Bildschirmkoordinaten (button: left|right|middle). Für den selbst gezeichneten
    Editor der Fallback; vorher screenshot_desktop zur Orientierung nutzen."""
    return _run("gui_click", {"x": x, "y": y, "button": button, "double": double},
                lambda: gui.click_at(x, y, button, double))


@mcp.tool(annotations=WRITE)
def gui_type_text(text: str) -> dict:
    """Tippt literalen Text in das fokussierte Fenster."""
    return _run("gui_type_text", {"len": len(text)}, lambda: gui.type_text(text))


@mcp.tool(annotations=WRITE)
def gui_send_keys(keys: str) -> dict:
    """Sendet rohe Tastenfolgen (pywinauto-Syntax), z.B. '^s' = Strg+S, '{ENTER}', '%{F4}'."""
    return _run("gui_send_keys", {"keys": keys}, lambda: gui.send_keys(keys))


# ===========================================================================
# 14) ASSET-ERSTELLUNG (Blender headless — eigene 3D-Grafik erzeugen)
# ===========================================================================
@mcp.tool(annotations=RO)
def blender_status() -> dict:
    """Prüft, ob Blender (headless) verfügbar ist (Version, Python, glTF/FBX-Export)."""
    return _run("blender_status", {}, lambda: blender.status(SETTINGS))


@mcp.tool(annotations=WRITE)
def blender_run_python(script: str, args: Optional[list] = None, timeout: int = 600) -> dict:
    """Führt ein **bpy-Python-Skript headless in Blender** aus → eigene 3D-Assets erzeugen
    (Mesh/Material/UV/Bake/Export GLB+FBX/Render) für Unity. Das mächtige Primitiv der 3D-Erstellung.

    Im Skript verfügbar: `mcp_args()` (Argumente nach '--') und `mcp_result(dict)` (Ergebnis-JSON).
    Exportiere für Unity nach Assets/ (dann import_external_asset/build_scene). Beispiel-Skriptkern:
        import bpy
        bpy.ops.mesh.primitive_cube_add(size=2)
        ob = bpy.context.active_object
        bpy.ops.export_scene.gltf(filepath=mcp_args()[0], export_format='GLB', use_selection=True)
        mcp_result({"ok": True, "out": mcp_args()[0]})"""
    return _run("blender_run_python", {"args": args},
                lambda: blender.run_python(SETTINGS, script, args, timeout))


@mcp.tool(annotations=WRITE)
def blender_render_preview(model_path: str, output_png: str, width: int = 800,
                           height: int = 600) -> dict:
    """Rendert eine Vorschau-PNG eines 3D-Modells (GLB/FBX/OBJ) headless in Blender (CYCLES) —
    damit Claude generierte/importierte 3D-Assets per Bild prüfen kann."""
    return _run("blender_render_preview", {"model_path": model_path, "output_png": output_png},
                lambda: blender.render_preview(SETTINGS, model_path, output_png, width, height))


@mcp.tool(annotations=WRITE)
def blender_bake_pbr(preset: str, out_dir: str, resolution: int = 1024) -> dict:
    """Erzeugt **prozedural einen tileable PBR-Textursatz** (baseColor/normal/roughness/ao) via
    Blender-CYCLES-Bake — eigene Premium-Texturen ohne Download, für Dinge, die keine CC0-Bibliothek
    hat. preset: 'brick' | 'rock' | 'wood' | 'metal'. resolution z.B. 512/1024/2048. Danach in Unity
    via build_scene material (mainTexture=baseColor, normalMap=normal, occlusionMap=ao) verbaubar."""
    return _run("blender_bake_pbr", {"preset": preset, "out_dir": out_dir, "resolution": resolution},
                lambda: blender.bake_procedural_pbr(SETTINGS, preset, out_dir, resolution))


# --- 2D-Atlas (free-tex-packer) --------------------------------------------
@mcp.tool(annotations=WRITE)
def pack_sprite_atlas(input_dir: str, output_dir: str, name: str = "atlas") -> dict:
    """Packt alle PNGs eines Ordners (rekursiv) in einen kohärenten Sprite-Atlas
    (atlas.png + atlas.json/JsonHash, POT, getrimmt) via free-tex-packer-core. Für 2D-Kohärenz
    + weniger Draw Calls. In Unity als Sprite (Multiple) slicen."""
    return _run("pack_sprite_atlas", {"input_dir": input_dir, "output_dir": output_dir},
                lambda: texpacker.pack_atlas(SETTINGS, input_dir, output_dir, name))


# --- Figma-UI-Export --------------------------------------------------------
@mcp.tool(annotations=RO_NET)
def figma_export_images(file_key: str, node_ids: list, output_dir: str,
                        token: Optional[str] = None, format: str = "png", scale: int = 2) -> dict:
    """Exportiert Figma-Frames/Components als PNG/SVG (für Game-UI) und lädt sie nach output_dir.
    node_ids aus der Figma-URL (?node-id=…); '-' wird zu ':' konvertiert. Token via Parameter oder
    FIGMA_TOKEN. ⚠️ Free-Tier ~6 Calls/Monat → alle Nodes in EINEM Aufruf batchen."""
    return _run("figma_export_images", {"file_key": file_key, "output_dir": output_dir},
                lambda: figma.export_images(file_key, node_ids, output_dir, token, format, scale))


@mcp.tool(annotations=RO_NET)
def figma_get_outline(file_key: str, token: Optional[str] = None, depth: int = 2) -> dict:
    """Holt die obere Struktur einer Figma-Datei (Frame-/Node-IDs + Namen finden), sparsam (depth)."""
    return _run("figma_get_outline", {"file_key": file_key},
                lambda: figma.get_file_outline(file_key, token, depth))


# --- Krita (begrenzt: Konvertierung + Hand-Polish) -------------------------
@mcp.tool(annotations=WRITE)
def krita_export(kra_path: str, out_path: str) -> dict:
    """Konvertiert eine .kra/.psd/.tiff … in PNG/JPG (Endung von out_path) via Krita."""
    return _run("krita_export", {"kra_path": kra_path, "out_path": out_path},
                lambda: krita.export_kra(SETTINGS, kra_path, out_path))


@mcp.tool(annotations=WRITE)
def krita_open(file_path: Optional[str] = None) -> dict:
    """Öffnet Krita (GUI) zum Hand-Polieren von 2D-Art; danach als .kra speichern → krita_export."""
    return _run("krita_open", {"file_path": file_path},
                lambda: krita.open_for_editing(SETTINGS, file_path))


# --- Premium-Texturen: CC0-PBR (ambientCG) ---------------------------------
@mcp.tool(annotations=RO_NET)
def search_pbr_materials(query: str = "", limit: int = 20) -> dict:
    """Sucht hochwertige **CC0-PBR-Materialien** auf ambientCG (z.B. 'brick', 'wood', 'metal',
    'rock', 'fabric'). Liefert Asset-IDs für download_pbr_material."""
    return _run("search_pbr_materials", {"query": query},
                lambda: textures.search_ambientcg(query, limit))


@mcp.tool(annotations=RO_NET)
def download_pbr_material(asset_id: str, resolution: str = "2K-PNG",
                          dest_dir: Optional[str] = None) -> dict:
    """Lädt ein **CC0-PBR-Set** von ambientCG (gescannt, kostenlos) und entpackt die Maps
    (baseColor/normal/roughness/ao/height/metallic). asset_id z.B. 'Bricks075A'; resolution
    z.B. '1K-PNG','2K-PNG','4K-PNG'. Danach in Unity (build_scene material mainTexture = baseColor,
    NormalMap importieren) oder Blender verbauen. Premium-Qualität ohne eigene Erstellung."""
    return _run("download_pbr_material", {"asset_id": asset_id, "resolution": resolution},
                lambda: textures.download_ambientcg(SETTINGS, asset_id, resolution, dest_dir))


@mcp.tool(annotations=RO_NET)
def search_polyhaven_textures(query: str = "", limit: int = 30) -> dict:
    """Sucht **CC0-Texturen auf Poly Haven** (zweite Premium-Quelle, oft schöner für Natur/Stein/Holz;
    Tags/Kategorien). Liefert Asset-Slugs für download_polyhaven_texture."""
    return _run("search_polyhaven_textures", {"query": query},
                lambda: textures.search_polyhaven(query, limit))


@mcp.tool(annotations=RO_NET)
def download_polyhaven_texture(asset_id: str, resolution: str = "2k", fmt: str = "png",
                               dest_dir: Optional[str] = None) -> dict:
    """Lädt ein **CC0-PBR-Set von Poly Haven** und klassifiziert die Maps (baseColor/normal(nor_gl)/
    roughness/ao/height/metallic/arm). asset_id z.B. 'brick_wall_02'; resolution '1k'/'2k'/'4k'/'8k';
    fmt 'png'/'jpg'. Danach in Unity via build_scene material (mainTexture=baseColor, normalMap=normal,
    occlusionMap=ao) verbaubar — volle PBR-Qualität ohne eigene Erstellung."""
    return _run("download_polyhaven_texture",
                {"asset_id": asset_id, "resolution": resolution, "fmt": fmt},
                lambda: textures.download_polyhaven(SETTINGS, asset_id, resolution, fmt, dest_dir))


def main() -> None:
    LOGGER.info("Unity-Hub-MCP startet (stdio). Hub=%s  Blender=%s",
                SETTINGS.hub_exe, SETTINGS.blender_exe)
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
