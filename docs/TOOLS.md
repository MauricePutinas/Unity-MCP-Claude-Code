# Tool-Katalog (94 Tools)

Legende Annotation: **RO** = read-only · **RO-NET** = read-only + Netzwerk · **W** = schreibend
(`confirm=true` bei verändernden/zerstörenden Aktionen) · Schreibende Datei-Tools prüfen zusätzlich
die Pfad-Sandbox (`allowed_roots`).

## 1 · Status & Prozesse
| Tool | Zweck | Ann. |
|---|---|---|
| `get_environment_status` | Komplettstatus: Hub-Pfad/-Version, installierte Editoren, neue unity-CLI, Default-Ordner, erlaubte Roots, Blender/Krita, ob Hub/Editor laufen | RO |
| `check_hub_running` | Läuft Unity Hub? | RO |
| `list_unity_processes` | Laufende Unity-Prozesse (Hub/Editor getrennt) | RO |
| `launch_hub` | Startet die Hub-GUI (losgelöst) | W |
| `close_hub` | Beendet alle Hub-Prozesse (nicht die Editoren) | W |
| `stop_editor` | Beendet Editor-Prozesse (nicht den Hub) | W |

## 2 · Editoren & Installation (Hub-CLI)
| Tool | Zweck | Ann. |
|---|---|---|
| `list_installed_editors` | Installierte Editoren (`editors --installed`) | RO |
| `list_available_releases` | Von Unity beworbene Releases (online) | RO-NET |
| `resolve_editor_changeset` | Version → Changeset + `unityhub://`-Deep-Link (Release-API) | RO-NET |
| `get_editor_install_path` | Aktuelles Editor-Installationsverzeichnis | RO |
| `set_editor_install_path` | Editor-Installationsverzeichnis setzen | W |
| `install_editor` | Editor (+ Module) als Hintergrund-Job installieren | W |
| `install_editor_modules` | Module zu installiertem Editor hinzufügen (Job) | W |
| `add_existing_editor` | Außerhalb installierten Editor einbinden | W |
| `install_editor_via_deeplink` | Editor-Installation über Deep-Link in der Hub-GUI | W |

## 3 · Projekte (Hub-Liste + Dateien)
| Tool | Zweck | Ann. |
|---|---|---|
| `list_recent_projects` | Im Hub bekannte Projekte (aus `projects-v1.json`) | RO |
| `get_project_info` | Projekt-Metadaten aus Dateien (Version, Pakete, Build-Szenen, Assets-Größe) | RO |
| `get_project_info_live` | Editor headless: aktives BuildTarget, Scripting-Defines, aktive Szenen (Job) | W |
| `create_project` | Neues, leeres Projekt (`-createProject`) als Job | W |
| `open_project` | Projekt in der Editor-GUI öffnen | W |
| `register_project_in_hub` | Vorhandenes Projekt in die Hub-Recents eintragen | W |
| `unregister_project_from_hub` | Projekt aus der Hub-Liste entfernen (Dateien bleiben) | W |
| `set_project_favorite` | Favoriten-Stern setzen/entfernen | W |

## 4 · Editor-Automation (Build / Test / Import / Export / Methode)
| Tool | Zweck | Ann. |
|---|---|---|
| `build_player` | Player/`.exe` bauen (`BuildPipeline.BuildPlayer`) als Job | W |
| `run_tests` | Unity-Tests (EditMode/PlayMode), schreibt NUnit-XML (Job) | W |
| `get_test_results` | NUnit3-XML parsen → Pass/Fail + Fehlerdetails | RO |
| `check_compile` | Skripte headless kompilieren (Schreiben→Prüfen→Auto-Fix) | W |
| `get_compile_result` | Compiler-Fehler/Warnungen aus Log (Datei/Zeile/Spalte/CS-Code) | RO |
| `import_unitypackage` | `.unitypackage` headless importieren (Job) | W |
| `export_unitypackage` | Assets als `.unitypackage` exportieren (Job) | W |
| `run_editor_method` | Beliebige statische Editor-Methode (`-executeMethod`) — riskant | W |
| `remove_automation_script` | Injiziertes C#-Automationsskript wieder entfernen | W |

## 5 · Pakete (manifest.json)
| Tool | Zweck | Ann. |
|---|---|---|
| `list_project_packages` | Direkte Paket-Abhängigkeiten aus `Packages/manifest.json` | RO |
| `add_project_package` | Paket hinzufügen / Version ändern (mit Backup) | W |
| `remove_project_package` | Paket entfernen (mit Backup) | W |

## 6 · Hub-Einstellungen
| Tool | Zweck | Ann. |
|---|---|---|
| `get_hub_settings` | Hub-Einstellungen lesen (Theme, Tray, Download-Limit, Channel) | RO |
| `update_hub_setting` | Einstellungswert setzen (verschachtelt per `.`), mit Backup | W |
| `get_default_project_dir` | Standardordner für neue Projekte lesen | RO |
| `set_default_project_dir` | Standardordner für neue Projekte setzen | W |

## 7 · Logs, Jobs & Diagnose
| Tool | Zweck | Ann. |
|---|---|---|
| `read_editor_log` | `Editor.log` / `Editor-prev.log` lesen (Tail) | RO |
| `read_hub_logs` | Hub-Logs lesen (`info`/`install`) | RO |
| `detect_errors_in_log` | Log auf Fehler/Exceptions scannen (`editor`/`hub`/`job`) | RO |
| `get_job_status` | Status eines Hintergrund-Jobs | RO |
| `read_job_output` | Job-Ausgabe lesen (`stdout`/`stderr`) | RO |
| `list_jobs` | Letzte Hintergrund-Jobs mit Status | RO |
| `stop_job` | Laufenden Job abbrechen | W |
| `get_build_result` | Ergebnis-JSON von Build/Export/Info lesen | RO |

## 8 · Lizenz (sicher, ohne Passwort-Handling)
| Tool | Zweck | Ann. |
|---|---|---|
| `get_license_status` | Best-effort Lizenzstatus (Unity Licensing Client, read-only) | RO |
| `create_manual_activation_file` | Aktivierungsdatei `.alf` erzeugen (Upload auf license.unity3d.com) | W |
| `apply_license_file` | Heruntergeladene `.ulf`-Lizenzdatei anwenden | W |

## 9 · Deep-Links / GUI-Brücke
| Tool | Zweck | Ann. |
|---|---|---|
| `open_create_project_ui` | „Neues Projekt"-Oberfläche im Hub öffnen | W |
| `open_package_install_ui` | Package-Manager-Install im aktiven Editor öffnen | W |
| `open_deep_link` | Beliebigen `unityhub://`-Deep-Link öffnen | W |
| `screenshot_desktop` | Desktop-Screenshot (PNG) zur GUI-Sichtprüfung | RO |

## 10 · Backups & Sicherheit
| Tool | Zweck | Ann. |
|---|---|---|
| `list_backups` | Server-Datei-Backups auflisten (neueste zuerst) | RO |
| `restore_backup` | Gesicherte Datei wiederherstellen (aktuelle vorher sichern) | W |

## 11 · Game-Authoring (Code & Szenen — „Game from scratch")
| Tool | Zweck | Ann. |
|---|---|---|
| `write_script` | C#-Skript (MonoBehaviour …) ins Projekt schreiben (Backup, Sandbox) | W |
| `write_text_asset` | Beliebige Textdatei (JSON/.asmdef/.shader …) schreiben | W |
| `read_project_file` | Projektdatei als Text lesen (sensible Hub-Dateien werden verweigert) | RO |
| `import_external_asset` | Externe Datei (Modell/Textur/Audio) nach `Assets/` kopieren | W |
| `list_project_assets` | Asset-Dateien auflisten (rekursiv, Pattern z.B. `*.cs`) | RO |
| `create_project_folder` | Ordner im Projekt anlegen (Sandbox) | W |
| `delete_project_asset` | Asset-Datei (+ `.meta`) nach Backup löschen | W |
| `build_scene` | **Komplette `.unity`-Szene aus JSON** (GameObjects, URP/PBR-Material, Physics, Komponenten-Properties, Prefabs, Environment, Post-Processing) | W |
| `configure_project` | PlayerSettings, Quality-Level, Tags, Layer setzen (Job) | W |
| `capture_scene_render` | Szene-Kamera → PNG (visuelle KI-Prüfung) | W |
| `analyze_scene_performance` | Statische Analyse: Dreiecke/Vertices, Renderer, Materialien, Lichter | W |
| `profile_play` | Laufzeit-Profiling Schritt 1: Development-Player mit Profiling-Probe bauen | W |
| `run_profiled_player` | Laufzeit-Profiling Schritt 2: Player messen (Frame-Zeit/FPS/Draw Calls/Speicher) | W |
| `get_profile_result` | Profiling-Ergebnis lesen (avgFps, maxMemMB, GC-Alloc …) | RO |
| `configure_asset_import` | Import-Einstellungen setzen (Textur/Modell/Audio) + Reimport | W |
| `create_animation_clip` | `.anim` aus Keyframe-Kurven (prozedurale Animation) | W |
| `build_animator_controller` | `.controller` mit States/Parametern/Transitions | W |
| `create_sprite` | Prozeduralen Platzhalter-Sprite (PNG → Sprite) für 2D | W |
| `list_animation_clips` | AnimationClip-Namen aus FBX/`.anim` (für den Animator) | W |

## 12 · GUI-Automation (echte Klicks/Tastatur)
| Tool | Zweck | Ann. |
|---|---|---|
| `gui_list_windows` | Sichtbare Top-Level-Fenster (Titel/Klasse/Handle/Position) | RO |
| `gui_inspect_window` | UIA-Steuerelementbaum eines Fensters (ideal für den Hub) | RO |
| `gui_focus_window` | Fenster in den Vordergrund holen | W |
| `gui_click` | An Bildschirmkoordinaten klicken (`left`/`right`/`middle`, `double`) | W |
| `gui_type_text` | Literalen Text ins fokussierte Fenster tippen | W |
| `gui_send_keys` | Rohe Tastenfolgen (pywinauto-Syntax, z.B. `^s`, `{ENTER}`) | W |

## 13 · Asset-Erstellung — Blender (headless)
| Tool | Zweck | Ann. |
|---|---|---|
| `blender_status` | Blender-Verfügbarkeit (Version, Python, glTF/FBX-Export) | RO |
| `blender_run_python` | **bpy-Skript headless** → eigene 3D-Assets (Mesh/Material/UV/Bake/Export GLB+FBX/Render) | W |
| `blender_render_preview` | 3D-Modell-Vorschau rendern (CYCLES) zur Bildprüfung | W |
| `blender_bake_pbr` | **Prozedural tileable PBR-Textursatz backen** (baseColor/normal/roughness/ao; Presets brick/rock/wood/metal) | W |

## 14 · 2D-Atlas (free-tex-packer)
| Tool | Zweck | Ann. |
|---|---|---|
| `pack_sprite_atlas` | PNGs eines Ordners zu kohärentem Sprite-Atlas packen (POT, getrimmt) | W |

## 15 · Figma-UI-Export (REST-API)
| Tool | Zweck | Ann. |
|---|---|---|
| `figma_export_images` | Figma-Frames/Components als PNG/SVG exportieren (Game-UI) | RO-NET |
| `figma_get_outline` | Obere Struktur einer Figma-Datei (Frame-/Node-IDs finden) | RO-NET |

## 16 · Krita (Konvertierung + Hand-Polish)
| Tool | Zweck | Ann. |
|---|---|---|
| `krita_export` | `.kra`/`.psd`/`.tiff` → PNG/JPG konvertieren | W |
| `krita_open` | Krita-GUI zum Hand-Polieren von 2D-Art öffnen | W |

## 17 · Premium-Texturen — CC0-PBR (ambientCG / Poly Haven)
| Tool | Zweck | Ann. |
|---|---|---|
| `search_pbr_materials` | CC0-PBR-Materialien auf ambientCG suchen | RO-NET |
| `download_pbr_material` | CC0-PBR-Set (ambientCG) laden + Maps entpacken (baseColor/normal/roughness/ao/height/metallic) | RO-NET |
| `search_polyhaven_textures` | CC0-Texturen auf Poly Haven suchen | RO-NET |
| `download_polyhaven_texture` | CC0-PBR-Set (Poly Haven) laden + klassifizieren (inkl. `arm`) | RO-NET |

## 18 · Vision & Verify — sehen / verstehen / prüfen
| Tool | Zweck | Ann. |
|---|---|---|
| `dump_scene` | Szene als strukturiertes JSON zurücklesen (Hierarchie/Transforms/Komponenten[+Werte]) | W |
| `inspect_gameobject` | Ein GameObject (Name/Pfad) mit voller Property-Tiefe als JSON | W |
| `get_ui_layout` | Canvases + RectTransforms als JSON (Anker/Pivot/sizeDelta/berechnete Screen-Rects) | W |
| `assert_scene` | Soll/Ist-Regeln gegen ein dump_scene-JSON prüfen (hasComponent/prop==/exists …) | RO |
| `play_and_capture` | Echte Gameplay-Frames im Editor-PlayMode als PNG-Serie aufnehmen (Bewegung sichtbar) | W |
| `render_scene_multi` | Szene aus N Winkeln (Turntable) rendern, optional Wireframe (Lücken/Z-Fighting) | W |
| `render_animation_strip` | AnimationClip als Posen-Serie (N Samples) auf ein Ziel rendern | W |
| `run_play_scenario` | PlayMode-Zustand messen: beobachtete Objekte (Bewegung/Distanz) + [MCP_EVENT]-Logs | W |
| `read_image` | Bilddatei als echtes MCP-Bild-Inhaltselement zurückgeben (Claude sieht es direkt) | RO |
| `visual_diff` | Zwei Renders pixelweise vergleichen (mean/max/Anteil geändert) + Heatmap schreiben | RO |
