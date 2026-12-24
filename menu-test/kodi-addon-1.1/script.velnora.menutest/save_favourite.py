"""Context menu: save the currently selected item to a chosen local list."""
import sys
import os
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs
from favourites_store import GROUPS, Store, record, is_supported_path

TITLE = "Velnora favourites"

def local_store():
    profile = xbmcvfs.translatePath(xbmcaddon.Addon("script.velnora.menutest").getAddonInfo("profile"))
    return Store(os.path.join(profile, "favourites.json"))

def save_selected():
    selected = getattr(sys, "listitem", None)
    if selected is None:
        xbmcgui.Dialog().ok(TITLE, "No selected Kodi item was supplied.")
        return
    label = selected.getLabel() or xbmc.getInfoLabel("ListItem.Label")
    folder = xbmc.getCondVisibility("ListItem.IsFolder")
    try:
        # Kodi releases with isFolder() provide the value directly.
        if hasattr(selected, "isFolder"):
            folder = bool(selected.isFolder())
    except Exception:
        pass
    playable = str(selected.getProperty("IsPlayable") or "").lower() == "true"
    if playable:
        folder = False
    candidates = [selected.getPath(), xbmc.getInfoLabel("ListItem.FileNameAndPath"),
                  xbmc.getInfoLabel("ListItem.FolderPath")]
    # Use the exact path given by Kodi; never manufacture provider URLs.
    path = next((p for p in candidates if is_supported_path(p)), "")
    if not path:
        xbmcgui.Dialog().ok(TITLE, "This item does not expose a reusable Kodi path.")
        return
    art = {}
    for key in ("thumb", "icon", "fanart"):
        try:
            art[key] = selected.getArt(key)
        except Exception:
            pass
    item = record(label, path, folder, art)
    chosen = xbmcgui.Dialog().select("Save to which favourites list?", [name for key,name in GROUPS])
    if chosen < 0:
        return
    key, name = GROUPS[chosen]
    if local_store().add(key, item):
        xbmcgui.Dialog().notification(TITLE, "Saved to " + name)
    else:
        xbmcgui.Dialog().notification(TITLE, "Already saved in " + name)

if __name__ == "__main__":
    try:
        save_selected()
    except Exception:
        # Do not log paths or private provider credentials.
        xbmcgui.Dialog().ok(TITLE, "Could not save this item. Your existing favourites were not overwritten.")
