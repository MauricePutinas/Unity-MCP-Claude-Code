# Installation & Claude-Integration (ausführlich)

## 1. Voraussetzungen prüfen
```powershell
uv --version            # empfohlen; sonst Python >= 3.10
"C:\Program Files\Unity Hub\Unity Hub.exe"   # Hub installiert?
```
Mindestens ein Editor muss über den Hub installiert sein.

## 2. Abhängigkeiten installieren
```powershell
cd "C:\Pfad\zu\Unity-Hub-MCP"
uv sync
```
`uv` legt automatisch eine isolierte `.venv` an und installiert `mcp` + `psutil` — ohne globale Python-
Umgebung zu verändern.

## 3. Funktionstest
```powershell
uv run python scripts\test_smoke.py      # schnell, datei-basiert
uv run python scripts\test_live.py       # Hub-CLI + Release-API (read-only)
```
Erwartet: `SMOKE TEST OK` bzw. `LIVE TEST DONE` mit echten Daten.

## 4a. Claude Code (CLI/IDE)
Registrierung per Befehl (User-Scope, gilt für alle Projekte):
```powershell
claude mcp add --scope user --transport stdio unity-control -- uv --directory "C:\Pfad\zu\Unity-Hub-MCP" run python -m unity_hub_mcp
```
oder projektweit per `.mcp.json` (Inhalt aus `claude_code.mcp.example.json`).

Erkennung prüfen:
```powershell
claude mcp list                 # zeigt 'unity-control' + Status
claude mcp get unity-control
```
In einer Session: `/mcp` zeigt den Server mit Tool-Anzahl. Ein projektweiter Server muss beim ersten Mal
**freigegeben** werden (`⏸ Pending approval`).

## 4b. Claude Desktop
1. Settings → Developer → **Edit Config** öffnet `%APPDATA%\Claude\claude_desktop_config.json`.
2. Inhalt aus `claude_desktop_config.example.json` übernehmen (Pfade prüfen).
3. Claude Desktop **komplett beenden und neu starten** (nicht nur Fenster schließen).
4. Unten im Eingabefeld erscheint ein Tools-Symbol → Server + Tools sichtbar.

## 4c. Claude Desktop als 1-Klick-Erweiterung (.mcpb) — EMPFOHLEN
Fertiges Bundle: **`dist\unity-hub-mcp.mcpb`** (per `npm run pack:mcpb` neu baubar, siehe unten).

1. Claude Desktop → **Einstellungen → Erweiterungen**.
2. **„Erweiterung installieren"** klicken und `dist\unity-hub-mcp.mcpb` auswählen.
3. Im Dialog die **„Erlaubte Projekt-Ordner"** setzen — die Ordner, in die der Server Projekte schreiben
   darf (leer lassen = Auto-Erkennung). Optional den Hub-Pfad setzen.
4. Erweiterung **aktivieren**. Beim ersten Start richtet `uv` automatisch die Python-Umgebung ein
   (~2–3 s); danach sind die 94 Tools verfügbar.

Voraussetzung: `uv` ist installiert und im PATH (das Manifest startet den Server über `uv`). Bundle neu bauen:
```powershell
# Quelle nach dist\mcpb kopieren und packen
npx -y @anthropic-ai/mcpb@latest pack dist\mcpb dist\unity-hub-mcp.mcpb
```

## 5. Konfiguration (optional)
`config.example.json` → `config.json` kopieren. Wichtigstes Feld: **`allowed_roots`** — die Ordner, in die
der Server schreiben/erstellen darf. Standardmäßig erlaubt: Default-Projektordner, Hub-AppData,
Server-Datenbereich. Beispiel, um eigene Ordner freizugeben:
```json
{ "allowed_roots": ["D:\\Projekte", "C:\\Users\\DeinName\\UnityProjects"] }
```
Alternativ per Umgebungsvariable in der MCP-Config:
`UNITY_HUB_MCP_ALLOWED_ROOTS=C:\Users\DeinName;D:\Projekte`

Weitere Variablen: `UNITY_HUB_EXE`, `UNITY_EDITOR_ROOT`, `UNITY_CLI_PATH`,
`UNITY_HUB_MCP_DATA_DIR`, `UNITY_EDITOR_CLI_TIMEOUT`, `UNITY_HUB_CLI_TIMEOUT`.

## 6. Erste Befehle in Claude
> „Zeig mir den Unity-Status" → `get_environment_status`
> „Welche Projekte kennt der Hub?" → `list_recent_projects`
> „Infos zu C:\Users\DeinName\My project" → `get_project_info`

## Fehlersuche
| Symptom | Ursache / Lösung |
|---|---|
| Server taucht nicht auf | Pfade absolut? JSON gültig? Claude Desktop wirklich neu gestartet? |
| `uv` nicht gefunden | Vollen Pfad zu `uv.exe` in `command` setzen (`where uv`). |
| „Pfad außerhalb erlaubter Roots" | `allowed_roots` / `UNITY_HUB_MCP_ALLOWED_ROOTS` erweitern. |
| Build/Test schlägt mit Lock-Fehler fehl | Projekt ist im GUI-Editor geöffnet → Editor schließen (nur **eine** Instanz pro Projekt). |
| Build-Job „läuft" sehr lange | Erststart kompiliert Skripte; Status via `get_job_status`, Log via `read_job_output`. |
| Hub-Schreibaktion wirkt nicht | Unity Hub war offen und hat die Datei überschrieben → Hub schließen, erneut. |
| stderr voller `disk_cache`-Zeilen | Harmloses Electron-Rauschen — wird vom Server gefiltert, kein Fehler. |

## Logs des Servers
- Eigenes Log: `%LOCALAPPDATA%\unity-hub-mcp\unity-hub-mcp.log`
- Audit-Log (jede Aktion, redigiert): `%LOCALAPPDATA%\unity-hub-mcp\actions.jsonl`
- Job-Ausgaben: `%LOCALAPPDATA%\unity-hub-mcp\jobs\<job_id>\`
- Backups: `%LOCALAPPDATA%\unity-hub-mcp\backups\`
- Claude Desktop MCP-Logs: `%APPDATA%\Claude\logs\mcp-server-unity-control.log`
