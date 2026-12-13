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
        "A rollback backup will be retained."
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
            headers={"User-Agent": "Velnora-Wizard/1.3.0"}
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
            headers={"User-Agent": "Velnora-Wizard/1.3.0"}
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

        # Install independent desktop and a native home with matching navigation.
        import xml.etree.ElementTree as ET
        import sqlite3
        base = "https://raw.githubusercontent.com/AndreasHas/MyKodiBuild.github.io/main/"
        new_id = "plugin.video.velnoradesktop"
        target = root / "addons" / new_id
        if target.exists():
            shutil.rmtree(target)
        target.mkdir()
        for filename in ("addon.xml", "default.py"):
            with urllib.request.urlopen(base + "desktop/" + filename, timeout=60) as response:
                (target / filename).write_bytes(response.read())
        compile((target / "default.py").read_text(encoding="utf-8"), "default.py", "exec")
        skin_id = "skin.velnora.desktop"
        native = root / "addons" / skin_id
        if native.exists():
            shutil.rmtree(native)
        shutil.copytree(root / "addons" / "skin.aeon.nox.silvo", native)
        meta = ET.parse(native / "addon.xml")
        meta.getroot().set("id", skin_id)
        meta.getroot().set("name", "Velnora Desktop")
        meta.write(native / "addon.xml", encoding="utf-8", xml_declaration=True)
        window = ET.Element("window", id="10000")
        ET.SubElement(window, "defaultcontrol", always="true").text = "9100"
        controls = ET.SubElement(window, "controls")
        def control(kind, cid, fields):
            c = ET.SubElement(controls, "control", type=kind, id=str(cid))
            for key, value in fields.items():
                ET.SubElement(c, key).text = str(value)
            return c
        control("image", 9000, {"left":0,"top":0,"width":1920,"height":1080,"texture":"white.png","colordiffuse":"FF090B15"})
        control("label", 9001, {"left":110,"top":65,"width":1700,"height":90,"font":"font30","textcolor":"FF43E8DA","label":"VELNORA / DESKTOP"})
        entries = [
            ("LIVE TV","ActivateWindow(TVChannels)"),
            ("MOVIES","ActivateWindow(Videos,MovieTitles,return)"),
            ("SERIES","ActivateWindow(Videos,TVShowTitles,return)"),
            ("VIDEO ADD-ONS","ActivateWindow(Videos,addons://sources/video/,return)"),
            ("FAVOURITES","ActivateWindow(Favourites)"),
            ("MUSIC","ActivateWindow(Music)"),
            ("SETTINGS","ActivateWindow(Settings)"),
            ("EXIT KODI","Quit"),
        ]
        for i,(label,action) in enumerate(entries):
            control("button",9100+i,{"left":110+(i%4)*440,"top":250+(i//4)*300,"width":390,"height":230,"font":"font30","label":label,"align":"center","aligny":"center","texturefocus":"white.png","texturenofocus":"white.png","colordiffuse":"FF42365F","textcolor":"FFFFFFFF","focusedcolor":"FF43E8DA","onclick":action,"onleft":9100+(i//4)*4+(i-1)%4,"onright":9100+(i//4)*4+(i+1)%4,"onup":9100+(i+4)%8,"ondown":9100+(i+4)%8})
        ET.ElementTree(window).write(native / "16x9" / "Home.xml", encoding="utf-8", xml_declaration=True)
        gui = root / "userdata" / "guisettings.xml"
        gt = ET.parse(gui)
        for key,value in (("lookandfeel.skin",skin_id),("lookandfeel.startupwindow","10000")):
            setting = gt.getroot().find(".//setting[@id='"+key+"']")
            if setting is None:
                setting = ET.SubElement(gt.getroot(),"setting",id=key)
            setting.attrib.pop("default",None)
            setting.text = value
        gt.write(gui,encoding="utf-8",xml_declaration=True)
        old_id = "plugin.video.kodidesktop"
        original = root / "addons" / old_id
        if original.exists():
            shutil.rmtree(original)
        db = root / "userdata" / "Database" / "Addons33.db"
        if db.is_file():
            with sqlite3.connect(str(db)) as conn:
                for aid in (new_id,skin_id):
                    conn.execute("INSERT OR IGNORE INTO installed (addonID, enabled) VALUES (?, 1)",(aid,))
                    conn.execute("UPDATE installed SET enabled=1 WHERE addonID=?",(aid,))
                conn.execute("UPDATE installed SET enabled=0 WHERE addonID=?",(old_id,))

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
        output.write("Starting batch installer 1.3.0\n")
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
