import xbmc
import xbmcgui

class Desktop(xbmcgui.Window):
    def __init__(self):
        w, h = self.getWidth(), self.getHeight()
        self.buttons = []
        self.actions = {}
        bg = xbmcgui.ControlImage(0, 0, w, h, "white.png", colorDiffuse="FF090B15")
        self.addControl(bg)
        self.addControl(xbmcgui.ControlLabel(int(w*.06), int(h*.05), int(w*.88), 55, "VELNORA  /  DESKTOP", textColor="FF43E8DA", font="font30"))
        entries = [
            ("LIVE TV", "ActivateWindow(TVChannels)"),
            ("MOVIES", "ActivateWindow(Videos,MovieTitles,return)"),
            ("SERIES", "ActivateWindow(Videos,TVShowTitles,return)"),
            ("VIDEO ADD-ONS", "ActivateWindow(Videos,addons://sources/video/,return)"),
            ("FAVOURITES", "ActivateWindow(Favourites)"),
            ("MUSIC", "ActivateWindow(Music)"),
            ("SETTINGS", "ActivateWindow(Settings)"),
            ("EXIT KODI", "Quit"),
        ]
        for i, (label, action) in enumerate(entries):
            x = int(w*(.06 + (i%4)*.23))
            y = int(h*(.23 + (i//4)*.28))
            button = xbmcgui.ControlButton(x,y,int(w*.20),int(h*.22),label, textColor="FFFFFFFF", focusedColor="FF43E8DA")
            self.addControl(button)
            self.buttons.append(button)
            self.actions[button.getId()] = action
        for i, button in enumerate(self.buttons):
            button.controlLeft(self.buttons[(i//4)*4+(i-1)%4])
            button.controlRight(self.buttons[(i//4)*4+(i+1)%4])
            button.controlUp(self.buttons[(i+4)%8])
            button.controlDown(self.buttons[(i+4)%8])
        self.setFocus(self.buttons[0])
    def onControl(self, control):
        action = self.actions.get(control.getId())
        if action:
            self.close()
            xbmc.executebuiltin(action)
    def onAction(self, action):
        if action.getId() in (9,10,92):
            return

window = Desktop()
window.doModal()
del window
