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
            headers={"User-Agent": "Velnora-Wizard/1.2.1"}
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
            headers={"User-Agent": "Velnora-Wizard/1.2.1"}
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

        # Native home window: reuse the desktop layout and Kodi's static content.
        import xml.etree.ElementTree as ET
        desktop = home / "addons" / "plugin.video.kodidesktop"
        assets = desktop / "resources" / "skins" / "Default"
        layout = assets / "1080i" / "page_6.xml"
        if not layout.is_file():
            raise RuntimeError("Kodi Desktop dark layout is missing.")
        skin = root / "addons" / "skin.aeon.nox.silvo"
        tree = ET.parse(layout)
        window = tree.getroot()
        window.set("id", "10000")
        controls = window.find("controls")
        panel = controls.find("control[@id='100']")
        content = ET.SubElement(panel, "content")
        entries = [
            ("Video add-ons", "ActivateWindow(Videos,addons://sources/video/,return)", "DefaultVideo.png"),
            ("Movies", "ActivateWindow(Videos,MovieTitles,return)", "DefaultMovies.png"),
            ("TV shows", "ActivateWindow(Videos,TVShowTitles,return)", "DefaultTVShows.png"),
            ("Live TV", "ActivateWindow(TVChannels)", "DefaultTVShows.png"),
            ("Music", "ActivateWindow(Music)", "DefaultMusic.png"),
            ("Favourites", "ActivateWindow(Favourites)", "DefaultFavourites.png"),
            ("Add-ons", "ActivateWindow(AddonBrowser)", "DefaultAddon.png"),
            ("Settings", "ActivateWindow(Settings)", "DefaultSettings.png"),
        ]
        for i, (label, action, icon) in enumerate(entries, 1):
            item = ET.SubElement(content, "item", id=str(i))
            ET.SubElement(item, "label").text = label
            ET.SubElement(item, "onclick").text = action
            ET.SubElement(item, "thumb").text = icon
        actions = {1003:"ActivateWindow(AddonBrowser)",104:"ActivateWindow(Favourites)",
                   106:"ActivateWindow(Videos)",111:"ActivateWindow(Settings)",
                   113:"ActivateWindow(FileManager)",115:"ActivateWindow(ShutdownMenu)"}
        for control in controls.findall("control"):
            cid = int(control.get("id", "0"))
            if cid in actions and control.get("type") == "button":
                ET.SubElement(control, "onclick").text = actions[cid]
            for texture in control.iter():
                if texture.tag in ("texture", "texturefocus", "texturenofocus"):
                    if texture.text and (assets / "media" / texture.text).is_file():
                        texture.text = "velnora-desktop/" + texture.text
                    diffuse = texture.get("diffuse")
                    if diffuse and (assets / "media" / diffuse).is_file():
                        texture.set("diffuse", "velnora-desktop/" + diffuse)
                if texture.tag == "label" and texture.text == "$INFO[Window.Property(desk.status)]":
                    texture.text = "VELNORA"
        shutil.copytree(assets / "media", skin / "media" / "velnora-desktop", dirs_exist_ok=True)
        native = root / "addons" / "skin.velnora.desktop"
        shutil.copytree(skin, native, dirs_exist_ok=True)
        meta = ET.parse(native / "addon.xml")
        meta.getroot().set("id", "skin.velnora.desktop")
        meta.getroot().set("name", "Velnora Desktop")
        meta.write(native / "addon.xml", encoding="utf-8", xml_declaration=True)
        tree.write(native / "16x9" / "Home.xml", encoding="utf-8", xml_declaration=True)
        # Explicitly select the native home skin and disable any old overlay.
        gui = root / "userdata" / "guisettings.xml"
        gt = ET.parse(gui)
        for key, value in (("lookandfeel.skin", "skin.velnora.desktop"), ("lookandfeel.startupwindow", "10000")):
            setting = gt.getroot().find(".//setting[@id='" + key + "']")
            if setting is None:
                setting = ET.SubElement(gt.getroot(), "setting", id=key)
            setting.attrib.pop("default", None)
            setting.text = value
        gt.write(gui, encoding="utf-8", xml_declaration=True)
        overlay = root / "addons" / "plugin.video.kodidesktop"
        if overlay.exists():
            shutil.rmtree(overlay)
        import sqlite3
        db = root / "userdata" / "Database" / "Addons33.db"
        if db.is_file():
            with sqlite3.connect(str(db)) as conn:
                conn.execute("INSERT OR IGNORE INTO installed (addonID, enabled) VALUES (?, 1)", ("skin.velnora.desktop",))
                conn.execute("UPDATE installed SET enabled=1 WHERE addonID=?", ("skin.velnora.desktop",))
                conn.execute("UPDATE installed SET enabled=0 WHERE addonID=?", ("plugin.video.kodidesktop",))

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
if not exist "%VELNORA_HOME%\addons\skin.velnora.desktop\16x9\Home.xml" goto failed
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
        output.write("Starting batch installer 1.2.1\n")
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
