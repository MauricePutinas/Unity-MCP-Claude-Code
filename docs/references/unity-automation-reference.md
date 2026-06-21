# Unity-Automations-Referenz (verifiziert)

Verdichtete, gegen offizielle Quellen verifizierte Fakten, auf denen dieser Server beruht.
Ziel: Unity Hub 3.18 + Editor 6000.4.10f1 (Unity 6), Windows 11.

## Hub-CLI (deprecated in 3.18, aber funktional)
Aufruf: `"C:\Program Files\Unity Hub\Unity Hub.exe" -- --headless <cmd>` (das führende `--` ist unter
Windows erforderlich). Befehle:
- `editors [--installed|-i] [--releases|-r] [--all|-a] [--json|-j]`
- `install-path [--get|-g] [--set|-s <pfad>]`
- `install --version <v> [--changeset <c>] [--module <m> ...] [--childModules]`
- `install-modules --version <v> --module <m> ... [--childModules]`

Es gibt **keinen** Projekt-Befehl. stderr enthält harmloses Electron-Rauschen bei Exit-Code 0.
(In 3.18 lieferte `editors -i --json` hier real strukturiertes JSON: `version`, `architecture`, `location`.)

## Neue `unity`-CLI (Hub 3.18+, experimentell)
Eigenständiges Binary mit `open <pfad>`, `projects`, `editors --json`, dokumentierten Exit-Codes
(0/1/130). **Auf dieser Maschine nicht installiert** → Server nutzt Fallback (Hub-CLI + Editor-CLI) und
erkennt die CLI automatisch, falls später vorhanden (`UNITY_CLI_PATH` oder PATH).

## Editor-CLI (`Unity.exe`)
| Flag | Zweck |
|---|---|
| `-createProject <pfad>` | leeres Projekt anlegen |
| `-projectPath <pfad>` | Projekt öffnen |
| `-batchmode` / `-nographics` / `-quit` | headless / ohne GPU / danach beenden |
| `-executeMethod <NS.Klasse.Methode>` | statische Editor-Methode ausführen |
| `-importPackage <pkg>` | .unitypackage headless importieren |
| `-logFile <pfad>` (oder `-`) | Log-Ziel (Datei oder stdout) |
| `-version` | Version ausgeben, ohne zu starten |
| `-silent-crashes`, `-accept-apiupdate`, `-forgetProjectPath` | nützliche Zusätze |

**`-buildTarget`-CLI-Strings** (klein): `win64`, `win`, `linux64`, `osxuniversal`, `android`, `ios`,
`tvos`, `webgl`, `windowsstoreapps`. Im C#-`-executeMethod` dagegen `BuildTarget`-Enum
(`StandaloneWindows64` …) — der Server mappt freundliche Namen automatisch.

### Kritische Gotchas (im Server berücksichtigt)
1. **Unity-6-Zombie-Regression:** `EditorApplication.Exit()` kann verhindern, dass der Exit-Code beim
   Parent ankommt. → C# setzt nur `Environment.ExitCode`, Editor beendet via `-quit`; Erfolg wird aus der
   Result-Datei gelesen; jeder Job hat einen Watchdog-Timeout.
2. **Build-Exit-Code:** ein fehlgeschlagener `BuildPipeline.BuildPlayer` setzt **nicht** automatisch
   einen Fehlercode → `BuildReport.summary.result` auswerten (macht das C#-Skript).
3. **`-createProject`/`-importPackage`:** mit `-batchmode -quit` headless.

## Test Framework (Batchmode)
`Unity.exe -runTests -batchmode [-nographics] -projectPath <p> -testPlatform <EditMode|PlayMode|
StandaloneWindows64> -testResults <xml> -logFile <log> -forgetProjectPath`
- **Niemals `-quit` mit `-runTests`** (sonst wird die XML nicht geschrieben).
- Erfolg = `/test-run/@result == "Passed"` in der NUnit3-XML (Exit-Code ist nicht verlässlich).
- `-playerHeartbeatTimeout` für Player-Läufe; nur **eine** Editor-Instanz pro Projekt (Lock).

## Dateiformate
| Datei | Format | Schreiben? |
|---|---|---|
| `Packages/manifest.json` | JSON | ja (Pakete) |
| `Packages/packages-lock.json` | JSON | nein (nur löschen zum Neu-Auflösen) |
| `ProjectSettings/ProjectVersion.txt` | YAML (2 Keys) | nur lesen |
| `ProjectSettings/EditorBuildSettings.asset` | Unity-YAML | nur lesen / via Editor-API |
| `ProjectSettings/ProjectSettings.asset` | Unity-YAML | Skalare lesen / Schreiben via `PlayerSettings` |
| `*.unitypackage` | gzip-tar | nur über `AssetDatabase` |
| `%APPDATA%\UnityHub\projects-v1.json` | JSON | ja (Hub geschlossen) |

`projects-v1.json`-Eintrag (Schlüssel = absoluter Pfad): `title`, `path`, `version`, `changeset`,
`architecture`, `lastModified` (ms), `isFavorite`, `buildTarget`, `renderPipeline`, `containingFolderPath`,
Cloud-Felder optional.

## Deep-Links
- Editor installieren: `unityhub://<version>/<changeset>` (z.B. `unityhub://6000.4.10f1/feeafc12a938`)
- Neues-Projekt-UI: `unityhub://editor/project/new`
- Paket installieren: `unityhub://editor/package-manager/install/<paket@version>`

## Release-API (Changeset/Deep-Link)
`GET https://services.api.unity.com/unity/editor/release/v1/releases?version=<v>` →
`results[0].shortRevision` (= Changeset), `unityHubDeepLink`, `stream`, `recommended`, `releaseDate`.

## Pfade
- Editor.log: `%LOCALAPPDATA%\Unity\Editor\Editor.log`
- Hub-Logs: `%APPDATA%\UnityHub\logs\{info-log.json, install-log.json}`
- Hub-Config: `%APPDATA%\UnityHub\` (sensibel: `encryptedTokens.json`, `userInfoKey.json` — nie auslesen)
- Lizenz-Client: `…\Unity Hub\UnityLicensingClient_V1\Unity.Licensing.Client.exe`
  (`--showEntitlements` = read-only Status)

## Module-IDs (Auswahl, Unity 6)
`android` (+`android-sdk-ndk-tools`,`android-open-jdk`), `ios`, `appletv`, `webgl`, `windows-il2cpp`,
`windows-mono`, `windows-server`, `mac-mono`, `mac-il2cpp`, `mac-server`, `linux-il2cpp`, `linux-mono`,
`universal-windows-platform`, `documentation`, `language-ja|ko|zh-cn|zh-hant|zh-hans`.
Authoritativ pro Version: (neue CLI) `unity install-modules -e <v> -l`.
