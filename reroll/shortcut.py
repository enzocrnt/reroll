"""Puts a Reroll icon on the Windows desktop and in the Start menu."""

import os
import subprocess
import sys

from reroll.paths import PACKAGE_DIR

# Values arrive as environment variables, so folder names never need quoting.
_SCRIPT = """
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$folders = $env:REROLL_FOLDER
if (-not $folders) { $folders = [Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs') }
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in $folders) {
    $path = Join-Path $folder 'Reroll.lnk'
    $link = $shell.CreateShortcut($path)
    $link.TargetPath = $env:REROLL_PYTHON
    $link.Arguments = '-P -m reroll'
    $link.WorkingDirectory = $env:USERPROFILE
    $link.IconLocation = $env:REROLL_ICON
    $link.Description = 'Turn your photos into Instagram carousels'
    $link.Save()
    $path
}
"""


def create_shortcuts(folder=""):
    """Create the shortcuts and return their paths. `folder` replaces the usual two places."""
    if sys.platform != "win32":
        raise OSError("Shortcuts can only be made on Windows. Start Reroll with: python3 -m reroll")
    python = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")  # Runs without a console.
    if not os.path.isfile(python):
        raise OSError("This Python has no pythonw.exe. Install Python from python.org, then try again.")
    result = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _SCRIPT],
        env={
            **os.environ,
            "REROLL_FOLDER": str(folder),
            "REROLL_PYTHON": python,
            "REROLL_ICON": os.path.join(PACKAGE_DIR, "reroll.ico"),
        },
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode:
        raise OSError(f"Windows couldn't create the shortcut. {result.stderr.strip()}")
    return result.stdout.split("\n")[:-1]
