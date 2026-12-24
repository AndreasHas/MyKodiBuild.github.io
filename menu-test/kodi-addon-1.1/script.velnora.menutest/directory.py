"""Normal Kodi video directory; no Programs window, overlay or playback resolver."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode
import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs
from favourites_store import GROUPS, GROUP_LABELS, Store, is_supported_path

TITLE = "Velnora"
ADDON_ID = "script.velnora.menutest"
BASE = "plugin://" + ADDON_ID + "/"
def link(**kwargs): return BASE + "?" + urlencode(kwargs)
def local_store():
    path = xbmcvfs.translatePath(xbmcaddon.Addon(ADDON_ID).getAddonInfo("profile"))
    return Store(os.path.join(path, "favourites.json"))
def list_item(handle,label,url,folder=True,art=None,context=None):
    item=xbmcgui.ListItem(label=label, path=url)
    if art: item.setArt(art)
    if not folder: item.setProperty("IsPlayable","true")
    if context: item.addContextMenuItems(context)
    xbmcplugin.addDirectoryItem(handle,url,item,isFolder=folder)

def show(handle, args):
    view=args.get("view","tv")
    group=args.get("group","")
    tv=json.loads((Path(__file__).parent/"resources"/"tv_groups.json").read_text(encoding="utf-8"))
    xbmcplugin.setContent(handle,"videos")
    if view=="tv":
        xbmcplugin.setPluginCategory(handle,"TV")
        for gid, info in tv.items():
            list_item(handle,info["label"],link(view="tv-group",group=gid),art={"icon":"DefaultFolder.png"})
    elif view=="tv-group" and group in tv:
        xbmcplugin.setPluginCategory(handle,tv[group]["label"])
        for entry in tv[group]["entries"]:
            list_item(handle,entry["label"],entry["url"],art={"thumb":entry["thumb"],"icon":entry["thumb"]})
    elif view=="favourites":
        xbmcplugin.setPluginCategory(handle,"Favourites")
        for key,label in GROUPS:
            list_item(handle,label,link(view="favourites-list",group=key),art={"icon":"DefaultFolder.png"})
    elif view=="favourites-list" and group in GROUP_LABELS:
        xbmcplugin.setPluginCategory(handle,GROUP_LABELS[group])
        for item in local_store().read()[group]:
            if not is_supported_path(item.get("path")):
                continue
            context=[
                ("Move to another favourites list", "RunPlugin("+link(action="move",group=group,id=item["id"])+")"),
                ("Remove from this favourites list", "RunPlugin("+link(action="remove",group=group,id=item["id"])+")"),
            ]
            list_item(handle,item["label"],item["path"],bool(item["folder"]),item.get("art",{}),context)
    else:
        xbmcplugin.endOfDirectory(handle,succeeded=False,cacheToDisc=False)
        return
    xbmcplugin.endOfDirectory(handle,succeeded=True,cacheToDisc=False)

def manage(args):
    group, ident=args.get("group"),args.get("id")
    if group not in GROUP_LABELS or not ident:
        return
    store=local_store()
    item=next((x for x in store.read()[group] if x.get("id")==ident),None)
    if item is None:return
    if args["action"]=="remove":
        if not xbmcgui.Dialog().yesno("Velnora favourites","Remove "+item["label"]+" from "+GROUP_LABELS[group]+"?"):
            return
        changed=store.remove(group,ident)
    elif args["action"]=="move":
        targets=[(key,label) for key,label in GROUPS if key!=group]
        choice=xbmcgui.Dialog().select("Move to which list?",[label for _,label in targets])
        if choice<0:return
        changed=store.move(group,ident,targets[choice][0])
    else:return
    if changed:xbmc.executebuiltin("Container.Refresh")

def run():
    handle=int(sys.argv[1])
    args={k:v[0] for k,v in parse_qs(sys.argv[2].lstrip("?")).items()}
    if args.get("action"):
        manage(args)
    else:
        show(handle,args)

if __name__=="__main__":
    try:
        run()
    except Exception:
        xbmcgui.Dialog().ok(TITLE,"This directory could not be opened.")
        try:
            if int(sys.argv[1])>=0: xbmcplugin.endOfDirectory(int(sys.argv[1]),succeeded=False,cacheToDisc=False)
        except Exception:
            pass
