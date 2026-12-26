# -*- coding: utf-8 -*-
"""Full-screen channel picker. Stays open until the viewer saves or cancels."""
import xbmcaddon
import xbmcgui

LIST, TITLE, COUNT, SAVE, NONE, ALL, CANCEL = 50, 11, 10, 101, 102, 103, 104
BACK = (9, 10, 92)   # parent folder, previous menu, back


class Picker(xbmcgui.WindowXMLDialog):
    rows, hidden, title, result = (), (), '', None

    def onInit(self):
        self.getControl(TITLE).setLabel(self.title)
        # Asking Kodi about each row is slow, so the on/off state is kept here.
        self.shown = [row['id'] not in self.hidden for row in self.rows]
        self.items = []
        for row, on in zip(self.rows, self.shown):
            item = xbmcgui.ListItem(row['name'], offscreen=True)
            item.setArt({'thumb': row['logo']})
            item.select(on)
            self.items.append(item)
        self.list = self.getControl(LIST)
        self.list.reset()
        self.list.addItems(self.items)
        self.setFocusId(LIST)
        self.count()

    def count(self):
        self.getControl(COUNT).setLabel('{} מתוך {} ערוצים יוצגו'.format(sum(self.shown), len(self.rows)))

    def onClick(self, control):
        if control == LIST:
            row = self.list.getSelectedPosition()
            self.shown[row] = not self.shown[row]
            self.items[row].select(self.shown[row])
        elif control in (NONE, ALL):
            for row, item in enumerate(self.items):
                if self.shown[row] != (control == ALL):
                    self.shown[row] = control == ALL
                    item.select(self.shown[row])
            self.setFocusId(LIST)
        elif control == SAVE:
            hidden = [row['id'] for row, on in zip(self.rows, self.shown) if not on]
            if len(hidden) == len(self.rows):
                xbmcgui.Dialog().ok(self.title, 'צריך לבחור לפחות ערוץ אחד.')
                self.setFocusId(LIST)
                return
            self.result = hidden
            self.close()
            return
        elif control == CANCEL:
            self.close()
            return
        self.count()

    def onDoubleClick(self, control):
        # Kodi reports quick mouse clicks as double clicks; each one should still count.
        self.onClick(control)

    def onAction(self, action):
        if action.getId() in BACK:
            self.close()


def choose(rows, hidden, title='בחירת ערוצי השידור החי'):
    """The new list of hidden channel ids, or None if cancelled."""
    window = Picker('idanlite-channels.xml', xbmcaddon.Addon('plugin.video.idanlite').getAddonInfo('path'), 'Default', '1080i')
    window.rows, window.hidden, window.title = rows, hidden, title
    window.doModal()
    return window.result
