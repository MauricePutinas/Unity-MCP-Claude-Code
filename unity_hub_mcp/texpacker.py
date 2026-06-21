"""Sprite-Atlas-Packing via free-tex-packer-core (Node-Helper, headless).

Packt einen Ordner mit PNGs in einen kohärenten Atlas (atlas.png + atlas.json/JsonHash) —
für 2D-Kohärenz + weniger Draw Calls. Die CLI taugt nur mit .ftpp-Projekt; die Core-Lib ist
der zuverlässige headless-Weg. Helper + npm-Install werden einmalig im Datenbereich angelegt.
"""
from __future__ import annotations

import os
from pathlib import Path

from .core import run_capture


def _node(cmd_args, cwd, timeout):
    """Führt einen node/npm-Befehl aus — unter Windows über 'cmd /c' (npm ist .cmd)."""
    if os.name == "nt":
        return run_capture("cmd", ["/c"] + cmd_args, cwd=cwd, timeout=timeout, filter_stderr=False)
    return run_capture(cmd_args[0], cmd_args[1:], cwd=cwd, timeout=timeout, filter_stderr=False)

_PACKAGE_JSON = '{"name":"mcp-texpacker","version":"1.0.0","private":true,' \
                '"dependencies":{"free-tex-packer-core":"^0.3.8"}}'

_PACK_JS = r'''// headless atlas packing with free-tex-packer-core
const fs = require("fs"), path = require("path");
const texturePacker = require("free-tex-packer-core");
const inDir = process.argv[2], outDir = process.argv[3], name = process.argv[4] || "atlas";
function walk(dir, base) {
  let out = [];
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const fp = path.join(dir, e.name);
    if (e.isDirectory()) out = out.concat(walk(fp, path.join(base, e.name)));
    else if (/\.(png|jpg|jpeg)$/i.test(e.name)) out.push({ path: path.join(base, e.name).replace(/\\/g, "/"), contents: fs.readFileSync(fp) });
  }
  return out;
}
const images = walk(inDir, "");
if (!images.length) { console.error("No images in " + inDir); process.exit(1); }
const options = { textureName: name, width: 2048, height: 2048, powerOfTwo: true,
  padding: 2, extrude: 1, allowRotation: false, allowTrim: true, detectIdentical: true,
  removeFileExtension: true, prependFolderName: false, textureFormat: "png", exporter: "JsonHash" };
fs.mkdirSync(outDir, { recursive: true });
texturePacker(images, options, (files, err) => {
  if (err) { console.error("pack failed:", err); process.exit(1); }
  for (const f of files) { fs.writeFileSync(path.join(outDir, f.name), f.buffer); console.log("wrote " + f.name + " " + f.buffer.length); }
  console.log("DONE " + images.length + " sprites");
});
'''


def _ensure_helper(settings):
    d = settings.data_dir / "texpacker"
    d.mkdir(parents=True, exist_ok=True)
    (d / "package.json").write_text(_PACKAGE_JSON, encoding="utf-8")
    (d / "pack.js").write_text(_PACK_JS, encoding="utf-8")
    if not (d / "node_modules" / "free-tex-packer-core").exists():
        _node(["npm", "install", "--no-audit", "--no-fund"], cwd=d, timeout=300)
    if not (d / "node_modules" / "free-tex-packer-core").exists():
        return None, "npm install (free-tex-packer-core) fehlgeschlagen — Node/npm prüfen."
    return d, None


def pack_atlas(settings, input_dir: str, output_dir: str, name: str = "atlas") -> dict:
    if not Path(input_dir).is_dir():
        return {"ok": False, "error": f"Eingabeordner fehlt: {input_dir}"}
    d, err = _ensure_helper(settings)
    if err:
        return {"ok": False, "error": err}
    r = _node(["node", str(d / "pack.js"), input_dir, output_dir, name], cwd=d, timeout=180)
    od = Path(output_dir)
    pages = sorted(str(p) for p in od.glob(f"{name}*.png"))   # ein- oder mehrseitig (name-0.png …)
    datas = sorted(str(j) for j in od.glob(f"{name}*.json"))
    return {"ok": bool(pages), "atlas_png": pages[0] if pages else None, "pages": pages,
            "atlas_json": datas, "page_count": len(pages),
            "stdout": (r.stdout or "")[-600:], "stderr": (r.stderr or "")[-400:],
            "note": "Unity: PNG als Sprite (Multiple) auto-slicen, oder JSON via "
                    "AssetPostprocessor/TexturePacker-Importer. Mehrere Seiten bei großen Sprites."}
