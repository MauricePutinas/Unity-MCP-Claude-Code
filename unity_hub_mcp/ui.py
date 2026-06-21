"""Best-effort GUI-Brücke: Desktop-Screenshot via PowerShell/.NET (keine Extra-Dependency).

Für echte UI-Automation (Klicks, Logins) nutzt Claude die separaten
computer-use-/Windows-MCP-Server; dieser Helfer liefert nur einen Schnappschuss
des aktuellen Zustands.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from .core import run_capture

_PS_SCRIPT = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$b = [System.Windows.Forms.SystemInformation]::VirtualScreen
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
$bmp.Save('{OUT}', [System.Drawing.Imaging.ImageFormat]::Png)
$g.Dispose(); $bmp.Dispose()
Write-Output 'OK'
"""


def screenshot(settings) -> dict:
    out_dir = settings.data_dir / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"screen-{datetime.now():%Y%m%d-%H%M%S}.png"
    script = _PS_SCRIPT.replace("{OUT}", str(out).replace("\\", "\\\\"))
    r = run_capture("powershell", ["-NoProfile", "-NonInteractive", "-Command", script],
                    timeout=30, filter_stderr=False)
    ok = out.exists()
    return {"ok": ok, "path": str(out) if ok else None,
            "error": None if ok else (r.stderr.strip() or "Screenshot fehlgeschlagen")}
