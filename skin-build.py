import pathlib, shutil, zipfile, tempfile, hashlib, json, urllib.request
import xml.etree.ElementTree as ET
manifest=json.loads(pathlib.Path("builds.json").read_text())
with tempfile.TemporaryDirectory() as tmp:
    work=pathlib.Path(tmp)
    archive=work/"build.zip"
    urllib.request.urlretrieve(manifest["url"],archive)
    assert hashlib.sha256(archive.read_bytes()).hexdigest()==manifest["sha256"]
    with zipfile.ZipFile(archive) as z:
        for member in z.infolist():
            if "skin.aeon.nox.silvo/" in member.filename:
                z.extract(member,work)
    source=next(work.rglob("skin.aeon.nox.silvo"))
    root=source.parent.parent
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
    meta=ET.parse(native/"addon.xml")
    meta.getroot().set("version","1.0.0")
    meta.write(native/"addon.xml",encoding="utf-8",xml_declaration=True)
    assert meta.getroot().find("extension[@point='xbmc.gui.skin']") is not None
    dest=pathlib.Path(skin_id)
    dest.mkdir(exist_ok=True)
    package=dest/(skin_id+"-1.0.0.zip")
    with zipfile.ZipFile(package,"w",zipfile.ZIP_DEFLATED) as z:
        for file in native.rglob("*"):
            if file.is_file():
                z.write(file,skin_id+"/"+file.relative_to(native).as_posix())
    with zipfile.ZipFile(package) as z:
        assert z.testzip() is None
    index=pathlib.Path("addons.xml")
    tree=ET.parse(index)
    for old in list(tree.getroot()):
        if old.get("id") in (skin_id,"plugin.video.velnoradesktop"):
            tree.getroot().remove(old)
    tree.getroot().append(meta.getroot())
    ET.indent(tree)
    tree.write(index,encoding="utf-8",xml_declaration=True)
    pathlib.Path("addons.xml.md5").write_text(hashlib.md5(index.read_bytes()).hexdigest()+"\n")
