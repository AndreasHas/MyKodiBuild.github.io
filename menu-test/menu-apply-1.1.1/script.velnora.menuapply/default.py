"""Reversible test installer for the user's existing Windows Kodi setup."""
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

TITLE = "Velnora Menu Apply"
REQUIRED = (
    "skin.aeon.nox.silvo", "script.skinshortcuts", "script.velnora.menutest",
    "plugin.video.RomyLive", "plugin.video.playlistbee", "plugin.video.griffin.TV.mac",
    "plugin.video.alivegr", "plugin.video.alphatv.gr", "plugin.video.antenna.gr",
    "plugin.video.ert.gr", "plugin.video.megatv.com", "plugin.video.skai.gr",
    "plugin.video.star.gr", "plugin.video.GreekTV", "plugin.video.ontv",
    "plugin.video.vav", "plugin.video.vavooto", "plugin.video.wltvhelper",
    "plugin.video.atlas", "plugin.video.cartoonsgr", "plugin.video.sporthdme",
)


def same_path(a, b):
    return os.path.normcase(os.path.realpath(str(a))) == os.path.normcase(os.path.realpath(str(b)))


def preflight(root):
    missing = [addon for addon in REQUIRED if not (root / "addons" / addon / "addon.xml").is_file()]
    if missing:
        raise RuntimeError("The configured Kodi build is missing: " + ", ".join(missing))
    helper = root / "addons" / "script.velnora.menutest"
    ver = ET.parse(str(helper / "addon.xml")).getroot().get("version", "0")
    if tuple(int(x) for x in ver.split(".")[:3]) < (1, 1, 0) or not (helper / "directory.py").is_file():
        raise RuntimeError("Install Velnora Menu Test 1.1.0 or newer first, then run this installer.")
    settings = ET.parse(str(root / "userdata" / "guisettings.xml"))
    active_skin = settings.find(".//setting[@id='lookandfeel.skin']")
    if active_skin is None or active_skin.text != "skin.aeon.nox.silvo":
        raise RuntimeError("The active skin is not Aeon Nox: SiLVO. Nothing was changed.")


def start():
    dialog = xbmcgui.Dialog()
    if not xbmc.getCondVisibility("System.Platform.Windows"):
        dialog.ok(TITLE, "This test installer is for Windows Kodi.")
        return

    appdata = os.environ.get("APPDATA")
    if not appdata:
        dialog.ok(TITLE, "Windows APPDATA was not found. Nothing was changed.")
        return
    root = Path(appdata) / "Kodi"
    home = xbmcvfs.translatePath("special://home/")
    if not same_path(home, root) or not root.is_dir():
        dialog.ok(TITLE, "This installer only supports the standard Windows Kodi data folder. Nothing was changed.")
        return
    backup = root.parent / "Kodi.Velnora-Original"

    if backup.exists():
        options = [("Update", "Apply menu update 1.1.1 (keep original and previous test)"),
                   ("Restore", "Restore original Kodi")]
        if any(root.parent.glob("Kodi.Velnora-Test-Previous-*")):
            options.append(("RestorePrevious", "Restore previous test menu"))
        options.append(("Cancel", "Cancel"))
        choice = dialog.select(TITLE, [label for _,label in options])
        if choice < 0 or options[choice][0] == "Cancel":
            return
        mode = options[choice][0]
        if mode == "Update":
            preflight(root)
            message = "Kodi will close. A new copy with updated TV navigation and favourites will be created. Both your original Kodi folder and your current test menu will be retained. Continue?"
        elif mode == "RestorePrevious":
            message = "Kodi will close. The previous working test copy will be restored; the current test copy and your original backup will be kept. Continue?"
        else:
            message = "Kodi will close. Your original Kodi folder will be restored and the test folder will be kept separately. Continue?"
    else:
        preflight(root)
        choice = dialog.select(TITLE, ["Apply menu update 1.1.1 (keep original)", "Cancel"])
        if choice != 0:
            return
        mode = "Install"
        message = "Kodi will close. A separate copy will be created before applying the new menu. Your original will be kept intact. Continue?"

    if not dialog.yesno(TITLE, message):
        return

    # Stage only our own installer payload outside the folder being renamed.
    addon_dir = Path(xbmcvfs.translatePath(xbmcaddon.Addon("script.velnora.menuapply").getAddonInfo("path")))
    resources = addon_dir / "resources"
    stage = Path(tempfile.mkdtemp(prefix="VelnoraMenuTest-"))
    helper = stage / "Menu-Test.ps1"
    shutil.copy2(str(resources / helper.name), str(helper))
    if mode in ("Install", "Update"):
        shutil.copytree(str(resources / "overlay"), str(stage / "overlay"))
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if not powershell.is_file():
        raise RuntimeError("Windows PowerShell was not found. Kodi is still open; nothing was changed.")
    # Use process-local policy only. The new console waits until Kodi actually exits,
    # and keeps the result visible. No system execution policy is changed.
    command = [
        str(powershell), "-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(helper), "-Mode", mode, "-WaitForKodi", "-KeepWindowOpen",
    ]
    process = subprocess.Popen(
        command, cwd=str(stage), shell=False,
        creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10),
    )
    if process.poll() is not None:
        raise RuntimeError("The installer could not start. Kodi is still open.")
    dialog.notification(TITLE, "Kodi is closing. Wait for the installer result before reopening.")
    xbmc.executebuiltin("Quit")


if __name__ == "__main__":
    try:
        start()
    except Exception as exc:
        xbmc.log("Velnora Menu Test: " + str(exc), xbmc.LOGERROR)
        xbmcgui.Dialog().ok(TITLE, str(exc))
