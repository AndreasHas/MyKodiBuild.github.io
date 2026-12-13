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
        "Your previous local build will be deleted after replacement."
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
            headers={"User-Agent": "Velnora-Wizard/1.2.2"}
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
            headers={"User-Agent": "Velnora-Wizard/1.2.2"}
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

        # Preserve the complete desktop add-on under our own identity.
        import xml.etree.ElementTree as ET
        import sqlite3
        old_id = "plugin.video.kodidesktop"
        new_id = "plugin.video.velnoradesktop"
        source = home / "addons" / old_id
        if not (source / "addon.xml").is_file():
            source = home / "addons" / new_id
        if not (source / "addon.xml").is_file():
            raise RuntimeError("The original Kodi Desktop add-on must be installed for this migration.")
        target = root / "addons" / new_id
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(source, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        for path in target.rglob("*"):
            if path.is_file() and path.suffix in (".py", ".xml", ".json"):
                data = path.read_text(encoding="utf-8")
                path.write_text(data.replace(old_id, new_id), encoding="utf-8")
        meta = ET.parse(target / "addon.xml")
        meta.getroot().set("id", new_id)
        meta.getroot().set("name", "Velnora Desktop")
        meta.write(target / "addon.xml", encoding="utf-8", xml_declaration=True)
        defaults = target / "resources" / "settings.xml"
        defaults.write_text(defaults.read_text(encoding="utf-8").replace('default="Ubuntu"', 'default="Dunkel"').replace('default="false"', 'default="true"'), encoding="utf-8")
        profile = root / "userdata" / "addon_data" / new_id
        profile.mkdir(parents=True, exist_ok=True)
        (profile / "settings.xml").write_text('<settings version="2"><setting id="desk_style">Dunkel</setting><setting id="kfe_autostart">true</setting></settings>', encoding="utf-8")
        original = root / "addons" / old_id
        if original.exists():
            shutil.rmtree(original)
        db = root / "userdata" / "Database" / "Addons33.db"
        if db.is_file():
            with sqlite3.connect(str(db)) as conn:
                conn.execute("INSERT OR IGNORE INTO installed (addonID, enabled) VALUES (?, 1)", (new_id,))
                conn.execute("UPDATE installed SET enabled=1 WHERE addonID=?", (new_id,))
                conn.execute("UPDATE installed SET enabled=0 WHERE addonID=?", (old_id,))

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

    installer = work / "install.cmd"
    launch_log = Path(os.environ["LOCALAPPDATA"]) / "Velnora-install.log"
    backup = home.with_name(home.name + "-backup-" + work.name)
    prepared = home.with_name("Velnora-new-" + work.name)
    installer.write_text(r'''@echo off
setlocal DisableDelayedExpansion
echo Installer started
:wait
tasklist /FI "PID eq %VELNORA_PID%" /NH | findstr /R /C:"[ ]%VELNORA_PID%[ ]" >nul
if errorlevel 1 goto prepare
timeout /t 2 /nobreak >nul
goto wait
:prepare
robocopy "%VELNORA_SOURCE%" "%VELNORA_PREPARED%" /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /XJ
if errorlevel 8 goto failed
if not exist "%VELNORA_PREPARED%\addons\" goto failed
if not exist "%VELNORA_PREPARED%\userdata\" goto failed
move "%VELNORA_HOME%" "%VELNORA_BACKUP%"
if errorlevel 1 goto failed
move "%VELNORA_PREPARED%" "%VELNORA_HOME%"
if errorlevel 1 goto rollback
if not exist "%VELNORA_HOME%\addons\plugin.video.velnoradesktop\addon.xml" goto failed
echo Retaining rollback backup.
if exist "%VELNORA_BACKUP%" echo WARNING: Old backup could not be fully removed.
echo Installation successful
echo Velnora installed successfully. You can now reopen Kodi.
pause
exit /b 0
:rollback
move "%VELNORA_BACKUP%" "%VELNORA_HOME%"
:failed
echo Installation failed. See Velnora-install.log.
pause
exit /b 1
''', encoding="ascii")
    env = os.environ.copy()
    env.update({
        "VELNORA_PID": str(os.getpid()),
        "VELNORA_SOURCE": str(root),
        "VELNORA_PREPARED": str(prepared),
        "VELNORA_HOME": str(home),
        "VELNORA_BACKUP": str(backup)
    })
    with launch_log.open("w", encoding="utf-8") as output:
        output.write("Starting batch installer 1.2.2\n")
        output.flush()
        process = subprocess.Popen(
            [os.environ["ComSpec"], "/d", "/c", str(installer)],
            cwd=str(work), env=env, stdout=output,
            stderr=subprocess.STDOUT, creationflags=0x00000010
        )
    xbmc.sleep(1500)
    if process.poll() is not None:
        raise RuntimeError("Installer exited early. See " + str(launch_log))
    dialog.ok("Velnora", "Kodi will close. Check Velnora-install.log for Installation successful before reopening Kodi.")
    xbmc.executebuiltin("Quit")


try:
    install_build()
except InterruptedError:
    dialog.ok("Velnora", "Installation cancelled.")
except Exception as error:
    xbmc.log("[Velnora] " + str(error), xbmc.LOGERROR)
    dialog.ok("Velnora - Installation failed", str(error))
