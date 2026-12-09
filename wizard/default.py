import os
import sys
import json
import shutil
import hashlib
import zipfile
import tempfile
import subprocess
import urllib.request
from pathlib import Path

import xbmc
import xbmcgui
import xbmcvfs

MANIFEST = (
    "https://raw.githubusercontent.com/"
    "AndreasHas/MyKodiBuild.github.io/main/builds.json"
)

dialog = xbmcgui.Dialog()


def install_build():
    if not xbmc.getCondVisibility("System.Platform.Windows"):
        raise RuntimeError("This installer requires Windows.")

    if not dialog.yesno(
        "Velnora - Fresh Install",
        "Replace your existing Kodi build?\n"
        "Your previous data will be backed up."
    ):
        return

    home = Path(xbmcvfs.translatePath("special://home/")).resolve()
    work = Path(tempfile.mkdtemp(prefix="Velnora-"))
    archive = work / "build.zip"
    staging = work / "build"
    staging.mkdir()

    progress = xbmcgui.DialogProgress()
    progress.create("Velnora", "Connecting...")

    try:
        request = urllib.request.Request(
            MANIFEST,
            headers={"User-Agent": "Velnora-Wizard/1.0.6"}
        )

        with urllib.request.urlopen(request, timeout=60) as response:
            manifest = json.load(response)

        url = manifest.get("url", "")
        expected = manifest.get("sha256", "").strip().lower()

        if not url.startswith("https://") or len(expected) != 64:
            raise RuntimeError("Invalid build manifest.")

        digest = hashlib.sha256()
        downloaded = 0

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Velnora-Wizard/1.0.6"}
        )

        with urllib.request.urlopen(request, timeout=120) as response:
            total = int(response.headers.get("Content-Length") or 0)

            with archive.open("wb") as output:
                while True:
                    if progress.iscanceled():
                        raise InterruptedError("Installation cancelled.")

                    chunk = response.read(1024 * 1024)

                    if not chunk:
                        break

                    output.write(chunk)
                    digest.update(chunk)
                    downloaded += len(chunk)

                    percent = min(100, int(downloaded * 100 / total)) if total else 0

                    progress.update(
                        percent,
                        "Downloading Velnora: %.1f MB" %
                        (downloaded / 1048576)
                    )

        if digest.hexdigest() != expected:
            raise RuntimeError("Build checksum does not match.")

        progress.update(0, "Extracting build...")

        with zipfile.ZipFile(archive) as z:
            members = z.infolist()

            for index, member in enumerate(members):
                if progress.iscanceled():
                    raise InterruptedError("Installation cancelled.")

                target = (staging / member.filename).resolve()

                try:
                    target.relative_to(staging.resolve())
                except ValueError:
                    raise RuntimeError("Unsafe ZIP path.")

                z.extract(member, staging)

                progress.update(
                    int((index + 1) * 100 / len(members)),
                    "Extracting Velnora..."
                )

        candidates = [staging]
        candidates.extend(p for p in staging.rglob("*") if p.is_dir())

        root = next(
            (
                p for p in candidates
                if (p / "addons").is_dir()
                and (p / "userdata").is_dir()
            ),
            None
        )

        if root is None:
            raise RuntimeError("Build folders not found.")

        progress.update(100, "Build verified.")

    finally:
        progress.close()

    if not dialog.yesno(
        "Velnora",
        "Build downloaded and verified.\n"
        "Close Kodi and apply the fresh installation?"
    ):
        shutil.rmtree(work, ignore_errors=True)
        return

    config = {
        "home": str(home),
        "source": str(root),
        "pid": os.getpid(),
        "work": str(work)
    }

    config_file = work / "install.json"
    config_file.write_text(json.dumps(config), encoding="utf-8")

    installer = work / "install.ps1"

    installer.write_text(r'''
param([string]$Config)

$ErrorActionPreference = "Stop"
$c = Get-Content -LiteralPath $Config -Raw | ConvertFrom-Json
$log = Join-Path $c.work "installation.log"

try {
    "Installer started" | Set-Content -LiteralPath $log
    Wait-Process -Id $c.pid -Timeout 180 -ErrorAction SilentlyContinue

    if (Get-Process -Id $c.pid -ErrorAction SilentlyContinue) {
        throw "Kodi is still running."
    }

    $backup = $c.home.TrimEnd('\') + "-backup-" + (Get-Date -Format "yyyyMMdd-HHmmss")

    $parent = Split-Path -Parent $c.home
    $prepared = Join-Path $parent ("Velnora-new-" + [guid]::NewGuid())

    New-Item -ItemType Directory -Path $prepared | Out-Null

    Get-ChildItem -LiteralPath $c.source -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $prepared -Recurse -Force
    }

    if (!(Test-Path (Join-Path $prepared "addons")) -or
        !(Test-Path (Join-Path $prepared "userdata"))) {
        throw "Prepared build is incomplete."
    }

    Move-Item -LiteralPath $c.home -Destination $backup

    try {
        Move-Item -LiteralPath $prepared -Destination $c.home
    }
    catch {
        Move-Item -LiteralPath $backup -Destination $c.home
        throw
    }

    "Installation successful. Backup: $backup" |
        Set-Content -LiteralPath $log

    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        "Velnora installed successfully. You can now open Kodi.",
        "Velnora"
    )
}
catch {
    $_.ToString() | Set-Content -LiteralPath $log

    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show(
        $_.ToString(),
        "Velnora installation failed"
    )
}
''', encoding="utf-8")

    launch_log = Path(os.environ["LOCALAPPDATA"]) / "Velnora-install.log"
    powershell = Path(os.environ["SystemRoot"]) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    with launch_log.open("w", encoding="utf-8") as output:
        output.write("Starting installer: " + str(installer) + "\n")
        output.flush()
        process = subprocess.Popen(
            [str(powershell), "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(installer),
             "-Config", str(config_file)],
            cwd=str(work), stdout=output, stderr=subprocess.STDOUT,
            creationflags=0x00000010 | 0x01000000
        )
    xbmc.sleep(1500)
    if process.poll() is not None:
        raise RuntimeError("Installer exited early. See " + str(launch_log))
    dialog.ok("Velnora", "Kodi will close. Wait for the Windows success message before reopening Kodi.")
    xbmc.executebuiltin("Quit")


try:
    install_build()
except InterruptedError:
    dialog.ok("Velnora", "Installation cancelled.")
except Exception as error:
    xbmc.log("[Velnora] " + str(error), xbmc.LOGERROR)
    dialog.ok("Velnora - Installation failed", str(error))
