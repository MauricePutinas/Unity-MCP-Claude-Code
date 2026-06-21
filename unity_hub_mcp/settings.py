"""Konfiguration & Pfad-Auflösung für den Unity-Hub-MCP-Server.

Alle Pfade werden zuerst aus Umgebungsvariablen, dann aus einer optionalen
config.json und zuletzt aus Windows-Standardpfaden mit Auto-Detection
aufgelöst. Es werden bewusst KEINE Secrets gespeichert oder geladen.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

APP_NAME = "unity-hub-mcp"

# --- Sensible Dateien, die der Server niemals im Klartext ausgibt/loggt ------
SENSITIVE_HUB_FILES = {
    "encryptedTokens.json",
    "userInfoKey.json",
    "Local State",
    "Preferences",
}


def _env_path(name: str) -> Optional[Path]:
    v = os.environ.get(name)
    return Path(v) if v else None


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))


def _localappdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))


def _program_files() -> list[Path]:
    out = []
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        v = os.environ.get(var)
        if v:
            out.append(Path(v))
    if not out:
        out.append(Path(r"C:\Program Files"))
    return out


def _first_existing(candidates: list[Path]) -> Optional[Path]:
    for c in candidates:
        try:
            if c.exists():
                return c
        except OSError:
            continue
    return candidates[0] if candidates else None


@dataclass
class Settings:
    """Aufgelöste, validierte Laufzeit-Konfiguration."""

    hub_exe: Path
    editor_install_root: Path
    secondary_install_root: Optional[Path]
    hub_appdata: Path
    hub_logs_dir: Path
    editor_log: Path
    editor_prev_log: Path
    default_project_dir: Path
    data_dir: Path            # eigener Arbeitsbereich des MCP (logs, backups, jobs)
    backups_dir: Path
    jobs_dir: Path
    log_file: Path
    action_log: Path
    allowed_roots: list[Path] = field(default_factory=list)
    require_confirmation: bool = True
    hub_cli_timeout: int = 120      # Sekunden für schnelle Hub-CLI-Abfragen
    editor_cli_timeout: int = 1800  # Sekunden für Editor-Batchmode-Jobs (Default-Cap)
    dry_run_default: bool = False
    blender_exe: Optional[Path] = None   # externe DCC-Tools (Asset-Erstellung)
    krita_exe: Optional[Path] = None

    # ------------------------------------------------------------------ helpers
    @property
    def hub_config_files(self) -> dict[str, Path]:
        d = self.hub_appdata
        return {
            "projects": d / "projects-v1.json",
            "user_settings": d / "user-settings.json",
            "secondary_install_path": d / "secondaryInstallPath.json",
            "project_dir": d / "projectDir.json",
            "hub_info": d / "hubInfo.json",
            "templates_settings": d / "templatesSettings.json",
            "project_sort": d / "projectSortPreferences.json",
            "project_table": d / "projectTablePreferences.json",
            "language": d / "languageConfig.json",
            "dismissed_banners": d / "dismissedBanners.json",
        }

    def editor_exe(self, version: str) -> Path:
        """Pfad zur Unity.exe einer installierten Editor-Version."""
        roots = [self.editor_install_root]
        if self.secondary_install_root:
            roots.append(self.secondary_install_root)
        for r in roots:
            exe = r / version / "Editor" / "Unity.exe"
            if exe.exists():
                return exe
        # Fallback: bestmöglicher Pfad, auch wenn (noch) nicht vorhanden
        return self.editor_install_root / version / "Editor" / "Unity.exe"

    def is_within_allowed(self, path: Path) -> bool:
        """True, wenn `path` innerhalb eines erlaubten Schreib-Roots liegt."""
        try:
            rp = path.resolve()
        except OSError:
            rp = path
        for root in self.allowed_roots:
            try:
                rp.relative_to(root.resolve())
                return True
            except (ValueError, OSError):
                continue
        return False


def _load_config_file() -> dict:
    """Optionale config.json laden (über UNITY_HUB_MCP_CONFIG oder neben dem Paket)."""
    candidates = []
    env_cfg = os.environ.get("UNITY_HUB_MCP_CONFIG")
    if env_cfg:
        candidates.append(Path(env_cfg))
    candidates.append(Path(__file__).resolve().parent.parent / "config.json")
    for c in candidates:
        try:
            if c.exists():
                return json.loads(c.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
    return {}


def load_settings() -> Settings:
    cfg = _load_config_file()

    def pick(env: str, key: str, default):
        if os.environ.get(env):
            return os.environ[env]
        if key in cfg and cfg[key] not in (None, ""):
            return cfg[key]
        return default

    # --- Unity Hub Executable ------------------------------------------------
    hub_candidates = [pf / "Unity Hub" / "Unity Hub.exe" for pf in _program_files()]
    hub_exe = Path(pick("UNITY_HUB_EXE", "hub_exe", str(_first_existing(hub_candidates))))

    # --- Editor Install Roots ------------------------------------------------
    editor_root_candidates = [pf / "Unity" / "Hub" / "Editor" for pf in _program_files()]
    editor_root = Path(pick("UNITY_EDITOR_ROOT", "editor_install_root",
                            str(_first_existing(editor_root_candidates))))

    hub_appdata = _appdata() / "UnityHub"

    # Secondary install path: Datei oder Config; leere Datei "" => kein Sekundärpfad
    secondary = None
    sec_cfg = pick("UNITY_SECONDARY_EDITOR_ROOT", "secondary_install_root", None)
    if sec_cfg:
        secondary = Path(sec_cfg)
    else:
        sec_file = hub_appdata / "secondaryInstallPath.json"
        try:
            raw = json.loads(sec_file.read_text(encoding="utf-8")) if sec_file.exists() else ""
            if isinstance(raw, str) and raw.strip():
                secondary = Path(raw)
        except (OSError, json.JSONDecodeError):
            secondary = None

    # --- Default Projektverzeichnis -----------------------------------------
    default_proj = Path.home()
    try:
        pf = hub_appdata / "projectDir.json"
        if pf.exists():
            j = json.loads(pf.read_text(encoding="utf-8"))
            if isinstance(j, dict) and j.get("directoryPath"):
                default_proj = Path(j["directoryPath"])
    except (OSError, json.JSONDecodeError):
        pass

    # --- Eigener Datenbereich des MCP ---------------------------------------
    data_dir = Path(pick("UNITY_HUB_MCP_DATA_DIR", "data_dir",
                         str(_localappdata() / APP_NAME)))
    backups_dir = data_dir / "backups"
    jobs_dir = data_dir / "jobs"
    for d in (data_dir, backups_dir, jobs_dir):
        d.mkdir(parents=True, exist_ok=True)

    # --- Erlaubte Schreib-Roots (Sandbox) -----------------------------------
    allowed: list[Path] = []
    env_allowed = os.environ.get("UNITY_HUB_MCP_ALLOWED_ROOTS")
    if env_allowed:
        allowed += [Path(p.strip()) for p in env_allowed.split(os.pathsep) if p.strip()]
    if cfg.get("allowed_roots"):
        allowed += [Path(p) for p in cfg["allowed_roots"]]
    # Sinnvolle Defaults: Default-Projektordner + Hub-AppData + eigener Datenbereich
    allowed += [default_proj, hub_appdata, data_dir]
    # Duplikate entfernen, Reihenfolge erhalten
    seen, uniq = set(), []
    for p in allowed:
        k = str(p).lower()
        if k not in seen:
            seen.add(k)
            uniq.append(p)

    editor_log = _localappdata() / "Unity" / "Editor" / "Editor.log"
    editor_prev_log = _localappdata() / "Unity" / "Editor" / "Editor-prev.log"

    # --- Externe DCC-Tools (Asset-Erstellung) -------------------------------
    import glob as _glob
    blender = None
    bl = pick("BLENDER_EXE", "blender_exe", None)
    if bl and Path(bl).exists():
        blender = Path(bl)
    else:
        for pf in _program_files():
            hits = sorted(_glob.glob(str(pf / "Blender Foundation" / "*" / "blender.exe")), reverse=True)
            if hits:
                blender = Path(hits[0])
                break
    krita = None
    kr = pick("KRITA_EXE", "krita_exe", None)
    if kr and Path(kr).exists():
        krita = Path(kr)
    else:
        for c in ([pf / "Krita (x64)" / "bin" / "krita.exe" for pf in _program_files()]
                  + [Path(r"C:\Program Files\Krita (x64)\bin\krita.exe")]):
            try:
                if c.exists():
                    krita = c
                    break
            except OSError:
                continue

    return Settings(
        hub_exe=hub_exe,
        editor_install_root=editor_root,
        secondary_install_root=secondary,
        hub_appdata=hub_appdata,
        hub_logs_dir=hub_appdata / "logs",
        editor_log=editor_log,
        editor_prev_log=editor_prev_log,
        default_project_dir=default_proj,
        data_dir=data_dir,
        backups_dir=backups_dir,
        jobs_dir=jobs_dir,
        log_file=data_dir / "unity-hub-mcp.log",
        action_log=data_dir / "actions.jsonl",
        allowed_roots=uniq,
        require_confirmation=bool(cfg.get("require_confirmation", True)),
        hub_cli_timeout=int(pick("UNITY_HUB_CLI_TIMEOUT", "hub_cli_timeout", 120)),
        editor_cli_timeout=int(pick("UNITY_EDITOR_CLI_TIMEOUT", "editor_cli_timeout", 1800)),
        dry_run_default=bool(cfg.get("dry_run_default", False)),
        blender_exe=blender,
        krita_exe=krita,
    )
