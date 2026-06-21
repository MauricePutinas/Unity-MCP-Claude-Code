# Architektur & Steuerungsstrategie

## Warum ein Hybrid?

Unity bietet **keine** einzelne, allmächtige Fernsteuerungs-API. Die belastbare Kontrolle entsteht
durch Kombination mehrerer Mechanismen, die jeweils direkt auf dieser Maschine gemessen und gegen die
offizielle Dokumentation verifiziert wurden.

```
            ┌──────────────────────────── Claude (MCP-Client) ───────────────────────────┐
            │                              54 MCP-Tools (stdio)                            │
            └───────────────┬───────────────┬───────────────┬───────────────┬─────────────┘
                            │               │               │               │
                 ┌──────────▼─────┐ ┌───────▼───────┐ ┌─────▼──────┐ ┌──────▼───────────┐
                 │  Hub-CLI       │ │ Editor-CLI    │ │ Datei/JSON │ │ Logs / Release-API│
                 │ (Subprocess+   │ │ (Batchmode,   │ │ (manifest, │ │ (Editor.log,      │
                 │  Pipes)        │ │  -executeMethod)│ │ projects) │ │  NUnit, Hub-Logs) │
                 └──────────┬─────┘ └───────┬───────┘ └─────┬──────┘ └──────┬───────────┘
                            │               │               │               │
                 ┌──────────▼───────────────▼───────────────▼───────────────▼───────────┐
                 │  Kern: Prozess-Runner (stderr-Filter) · Job-Manager (Watchdog) ·      │
                 │        Backups · Pfad-Sandbox · Audit-Log · Confirm-Gates             │
                 └──────────────────────────────────────────────────────────────────────┘
```

## Die Schichten

### 1. Unity-Hub-CLI — `Unity Hub.exe -- --headless <cmd>`
Stabil für **Editor-/Modulverwaltung**: `editors`, `install-path`, `install`, `install-modules`.
Bewusst **ohne** Projektbefehle. In Hub 3.18 offiziell „deprecated", aber funktionsfähig; der Server
nutzt sie als zuverlässige Basis und erkennt die neue `unity`-CLI, falls vorhanden.

**Gemessene Besonderheit:** Unity Hub ist ein **GUI-Subsystem-Electron-Binary**. Ausgabe kommt nur über
echte Pipes (`subprocess` mit `PIPE`), nicht über `&`/Konsole. Sein **stderr** ist voller harmloser
Chromium-Meldungen (`disk_cache`, `gpu_disk_cache`, `quota_database`, „Zugriff verweigert") bei
Exit-Code 0 → der Runner **filtert dieses Rauschen** und wertet es nicht als Fehler.

### 2. Unity-Editor-CLI — `Unity.exe -batchmode …`
Die eigentliche Automationsmacht: `-createProject`, `-projectPath`, `-executeMethod`, Builds, `-runTests`,
`-importPackage`, `-version`, `-logFile`.

**Build/Export/Info** laufen über ein **temporär injiziertes C#-Skript**
(`Assets/Editor/MCP/UnityHubMcpAutomation.cs`), das `BuildPipeline.BuildPlayer` /
`AssetDatabase.ExportPackage` / `PlayerSettings` aufruft und sein Ergebnis als JSON schreibt.

**Gemessene/verifizierte Besonderheit — Unity-6-Zombie-Regression:** `EditorApplication.Exit()` kann in
Unity 6 den Editor zum Zombie-Prozess machen, sodass der Exit-Code nie beim Parent ankommt. Der Server
umgeht das: das C#-Skript setzt nur `Environment.ExitCode` und kehrt zurück; der Editor beendet sich über
`-quit`. Der **maßgebliche Erfolgsnachweis ist die Result-Datei** (`result.json` / `[MCP_RESULT]`-Marker
im Log), abgesichert durch einen **Watchdog-Timeout** pro Job.

### 3. Datei-/JSON-Schicht
Sicher direkt editierbar (striktes JSON): `Packages/manifest.json`, `UnityHub/projects-v1.json`,
`user-settings.json`, `projectDir.json`. Nur lesend: `ProjectVersion.txt`, YAML-Assets
(`EditorBuildSettings.asset`, `ProjectSettings.asset`) — Schreiben dort nur über die Editor-API, um
GUID/fileID-Korruption zu vermeiden.

### 4. Log- & API-Schicht
`Editor.log` (`%LOCALAPPDATA%\Unity\Editor`), Hub-Logs (`%APPDATA%\UnityHub\logs`), NUnit3-Test-XML
(maßgeblich: `/test-run/@result`), Fehlererkennung, sowie die offizielle **Release-API**
(`services.api.unity.com/.../releases?version=`) für Version→Changeset + Deep-Link.

### 5. Prozess- & Job-Schicht
Schnelle Abfragen laufen synchron; lange Operationen (Install/Build/Test/Import/Export/Methode) laufen als
**Hintergrund-Jobs** (Popen → Dateien + Watcher-Thread), abrufbar via `get_job_status` / `read_job_output`
/ `list_jobs` / `stop_job`.

### 6. GUI-Automation & -Brücke
- **pywinauto/UIA** (`gui_*`): Fenster auflisten/fokussieren, UIA-Steuerelementbaum inspizieren
  (sehr gut für den **Electron-Hub**), Koordinaten-Klicks + Tastatur als Fallback für den selbst
  gezeichneten **Editor**. Lazy importiert — fehlt pywinauto, laden alle anderen Tools trotzdem.
- **Deep-Links** (`unityhub://`) + Desktop-Screenshot für GUI-Flows (Login/Serial-Aktivierung).

### 7. Game-Authoring (der „from scratch"-Motor)
Der eigentliche Weg, um **professionelle** Spiele programmatisch zu konstruieren — bewusst NICHT über
GUI-Klicks:
- **Code-Generierung** (`write_script` / `write_text_asset`): MonoBehaviours und Assets direkt nach
  `Assets/` schreiben (Path-Sandbox + Backup). Unity kompiliert sie beim nächsten batchmode-Lauf.
- **Szene als Daten** (`build_scene`): eine JSON-Spezifikation wird vom injizierten C#-Bauer
  (`UnityHubMcpAutomation.BuildScene`) in eine echte `.unity`-Szene umgesetzt:
  - Primitives **oder Prefab-Instanzen**, Transform, Tag/Layer/static, Licht, Kamera, Parenting.
  - **Materialien** (URP-aware: `_BaseColor`/`_Metallic`/`_Smoothness`/Emission; als `.mat` gespeichert).
  - **Physik**: `Rigidbody`-Properties (Unity-6-Namen wie `linearDamping`), `PhysicsMaterial` (Bounce/Reibung).
  - **Generischer Property-Setter** (Reflection: Field → Property → SerializedObject): beliebige
    Komponentenwerte, **Objekt-Referenzen** (Feld → anderes Scene-Objekt) und **Asset-Referenzen**.
  - **Umgebung/Beleuchtung** (Ambient/Skybox/Fog), **Prefabs speichern** aus Scene-Objekten.
  - UI reflection-basiert (keine harte uGUI-Abhängigkeit; Legacy-Font + EventSystem werden ergänzt).
- **Projekt konfigurieren** (`configure_project`): PlayerSettings (Name/Version/Auflösung/FullScreen),
  Quality-Level, eigene **Tags & Layer** (via SerializedObject auf `TagManager.asset`).
- **Bauen** (`build_player`): erzeugt die fertige `.exe`. End-to-End verifiziert via
  `scripts\demo_pro_game.py` (Material/Physik/Referenzen/Prefab/Config → `NeonRoller.exe`).

> Detail-Falle (im Code berücksichtigt): **JsonUtility instanziiert verschachtelte `[Serializable]`-
> Felder immer als Default-Objekt** (nie `null`) — „wurde gesetzt?"-Heuristiken verhindern, dass leere
> Material-/Physik-Blöcke erzeugt werden oder Prefab-Materialien überschrieben werden.

## Sicherheitsmodell
- **Confirm-Gates:** verändernde/zerstörende Tools liefern ohne `confirm=true` nur eine Vorschau.
- **Pfad-Sandbox:** Schreib-/Lösch-Pfade müssen in `allowed_roots` liegen.
- **Backups:** vor jeder JSON-Änderung automatisch (atomare Schreibvorgänge).
- **Secrets:** sensible Hub-Dateien (`encryptedTokens.json`, `userInfoKey.json`) werden nie gelesen;
  Audit-Log redigiert Token/Passwort/Serial-Schlüssel.
- **stdout-Disziplin:** stdio-Protokoll bleibt sauber; Logging nur nach stderr/Datei.
