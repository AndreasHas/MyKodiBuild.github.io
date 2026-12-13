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
            headers={"User-Agent": "Velnora-Wizard/1.1.0"}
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
            headers={"User-Agent": "Velnora-Wizard/1.1.0"}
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

        # Test migration: copy only the explicitly selected desktop addon.
        desktop_id = "plugin.video.kodidesktop"
        desktop = home / "addons" / desktop_id
        if not (desktop / "addon.xml").is_file():
            raise RuntimeError("Install Kodi Desktop before running this test wizard.")
        target = root / "addons" / desktop_id
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(desktop, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        settings = root / "userdata" / "addon_data" / desktop_id
        if settings.exists():
            shutil.rmtree(settings)
        settings.mkdir(parents=True)
        (settings / "settings.xml").write_text(
            '<settings version="2"><setting id="desk_style">Dunkel</setting>'
            '<setting id="kfe_autostart">true</setting></settings>', encoding="utf-8")
        # Set the defaults as well, so startup works with a fresh profile.
        defaults = target / "resources" / "settings.xml"
        s = defaults.read_text(encoding="utf-8")
        s = s.replace('default="Ubuntu"', 'default="Dunkel"').replace('default="false"', 'default="true"')
        defaults.write_text(s, encoding="utf-8")
        # Focus a real taskbar button before the dynamic desktop panel is populated.
        import re
        import xml.etree.ElementTree as ET
        for layout in (target / "resources" / "skins" / "Default" / "1080i").glob("*.xml"):
            tree = ET.parse(layout)
            default = tree.getroot().find("defaultcontrol")
            if default is None:
                continue
            controls = tree.getroot().find("controls")
            if controls is None:
                continue
            buttons = [c.get("id") for c in controls.findall("control")
                       if c.get("type") == "button" and c.get("id")]
            if default.text == "100" and buttons:
                original = layout.read_text(encoding="utf-8")
                original = re.sub(r'(<defaultcontrol[^>]*>)100(</defaultcontrol>)',
                                  lambda m: m.group(1) + buttons[0] + m.group(2), original)
                layout.write_text(original, encoding="utf-8")
        service = target / "service.py"
        service_text = service.read_text(encoding="utf-8")
        service_text = re.sub(r'(?m)^DELAY\s*=\s*\d+', 'DELAY = 10', service_text)
        service.write_text(service_text, encoding="utf-8")
        # Hide the legacy home menu while retaining a recovery and exit route.
        skin_home = root / "addons" / "skin.aeon.nox.silvo" / "16x9" / "Home.xml"
        if not skin_home.is_file():
            raise RuntimeError("Expected base skin home not found.")
        skin_home.write_text("""<window id="10000">
    <defaultcontrol always="true">9001</defaultcontrol>
    <controls>
        <control type="label" id="9002">
            <left>0</left><top>440</top><width>1920</width><height>80</height>
            <align>center</align><font>font30</font><label>VELNORA</label>
        </control>
        <control type="button" id="9001">
            <left>710</left><top>540</top><width>500</width><height>80</height>
            <label>Open Velnora Desktop</label>
            <onclick>RunPlugin(plugin://plugin.video.kodidesktop/)</onclick>
            <onup>9003</onup><ondown>9003</ondown>
        </control>
        <control type="button" id="9003">
            <left>710</left><top>630</top><width>500</width><height>80</height>
            <label>Exit Kodi</label><onclick>Quit</onclick>
            <onup>9001</onup><ondown>9001</ondown>
        </control>
    </controls>
</window>""", encoding="utf-8")
        service.write_text("""import xbmc
import xbmcgui

monitor = xbmc.Monitor()
while not monitor.abortRequested():
    if (xbmcgui.getCurrentWindowId() == 10000
            and not xbmc.getCondVisibility('System.HasActiveModalDialog')
            and not xbmc.Player().isPlaying()):
        xbmc.executebuiltin('RunPlugin(plugin://plugin.video.kodidesktop/?autostart=1)')
        if monitor.waitForAbort(3):
            break
    if monitor.waitForAbort(0.25):
        break
""", encoding="utf-8")
        # Enable the desktop in the staged Kodi addon database, if present.
        import sqlite3
        db = root / "userdata" / "Database" / "Addons33.db"
        if db.is_file():
            with sqlite3.connect(str(db)) as conn:
                cols = {r[1] for r in conn.execute("PRAGMA table_info(installed)")}
                if {"addonID", "enabled"}.issubset(cols):
                    conn.execute("INSERT OR IGNORE INTO installed (addonID, enabled) VALUES (?, 1)", (desktop_id,))
                    conn.execute("UPDATE installed SET enabled=1 WHERE addonID=?", (desktop_id,))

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
if not exist "%VELNORA_HOME%\addons\plugin.video.kodidesktop\addon.xml" goto failed
rmdir /s /q "%VELNORA_BACKUP%"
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
        output.write("Starting batch installer 1.1.0\n")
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
