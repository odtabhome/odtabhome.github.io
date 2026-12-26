# -*- coding: utf-8 -*-
"""Offers the skin once after this add-on is installed, then switches to it."""
import json
import os
import time

import xbmc
import xbmcgui
import xbmcvfs

SKIN = 'skin.idanlite'
HEBREW = 'resource.language.he_il'
# What gets downloaded, for the progress bar.
PARTS = ('script.module.requests', 'script.module.xmltodict', HEBREW, 'inputstream.adaptive',
         'plugin.video.idanplus', 'plugin.video.idanlite', SKIN)
DONE = xbmcvfs.translatePath('special://profile/addon_data/repository.idanlite/done')
KEEP_OTHER = DONE + '_keep_other'
MONITOR = xbmc.Monitor()
YES, NO = 11, 10
DOWNLOADING = 'Window.IsActive(progressdialog) | Window.IsActive(extendedprogressdialog)'


class Bar:
    """Progress in the corner. Kodi drops it when it reloads its interface, so show() can bring it back."""
    bar, percent = None, 0

    def show(self, percent, text, fresh=False):
        self.percent = max(self.percent, percent)
        if fresh:
            self.close()
        if not self.bar:
            self.bar = xbmcgui.DialogProgressBG()
            self.bar.create('Idan Lite', text)
        self.bar.update(self.percent, 'Idan Lite', text + '. נא לא לסגור')

    def close(self):
        if self.bar:
            self.bar.close()
            self.bar = None


BAR = Bar()


def rpc(method, **params):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result')


def setting(name):
    return (rpc('Settings.GetSettingValue', setting=name) or {}).get('value')


def has(addon):
    return xbmc.getCondVisibility('System.HasAddon({})'.format(addon))


def save():
    """Kodi keeps changed settings in memory until it closes properly, which a TV rarely lets it do.
    Changing any skin setting makes it write everything to disk."""
    xbmc.executebuiltin('Skin.SetBool(idanlite_saved)', True)


def answer():
    """Answer the questions Kodi adds by itself. True if one was open.

    It offers to switch to the new language and skin (we do that, one at a time), and then
    asks whether to keep the skin, going back after 10 seconds. The viewer has already agreed.
    """
    if not xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
        return False
    text = xbmc.getInfoLabel('Control.GetLabel(9)')
    for number, button in ((24099, NO), (24132, NO), (13111, YES)):
        if text and xbmc.getLocalizedString(number) in text:
            xbmc.executebuiltin('SendClick(yesnodialog,{})'.format(button), True)
            return True
    return False


def wait(seconds, until):
    """Answer Kodi's questions until until() is true. False if time ran out or Kodi is closing."""
    end = time.time() + seconds
    while time.time() < end:
        answer()
        if until():
            return True
        if MONITOR.waitForAbort(0.3):
            break
    return False


def update_automatically():
    """Without this Kodi neither installs updates nor refreshes its lists. It covers all add-ons."""
    if setting('general.addonupdates') != 0:
        rpc('Settings.SetSettingValue', setting='general.addonupdates', value=0)
        save()


def install():
    """Kodi asks the viewer to confirm, then brings the skin and everything it needs.
    True when installed, False if the viewer said no, None if it could not be downloaded."""
    asked, start, idle, tried = False, time.time(), 0, {}
    while time.time() - start < 900:
        if has(SKIN):
            return True
        now = time.time()
        BAR.show(5 + 60 * sum(map(has, PARTS)) // len(PARTS), 'מוריד רכיבים' if asked else 'מכין את ההתקנה')
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            idle = 0
            if not answer():
                asked = True
        elif not asked:
            for command, every in (('UpdateAddonRepos', 30), ('InstallAddon({})'.format(SKIN), 6)):
                if now - tried.get(command, 0) >= every:
                    tried[command] = now
                    xbmc.executebuiltin(command)
                    break
            if now - start > 120:
                return None
        elif any(map(has, PARTS[3:])) or xbmc.getCondVisibility('Window.IsActive(progressdialog)'):
            idle = 0   # downloading; our own bar hides Kodi's, so look at what has arrived
            if now - start > 600:
                return None
        else:
            idle = idle or now
            if now - idle > 25:   # nothing arrived: the viewer said no
                return False
        if MONITOR.waitForAbort(0.4):
            return None
    return None


def settle():
    """Go to the home screen and wait until it has been up, with nothing over it, for a few seconds."""
    calm = []

    def quiet():
        if not xbmc.getCondVisibility('Window.IsActive(home) + !System.HasActiveModalDialog'):
            calm.clear()
            return False
        calm.append(time.time())
        return calm[-1] - calm[0] > 3

    if not xbmc.getCondVisibility('System.HasActiveModalDialog | Window.IsActive(home)'):
        xbmc.executebuiltin('ActivateWindow(home)')
    return wait(60, quiet)


def switch():
    # Language first, then the skin, never together: Kodi reloads its whole interface
    # for each, and two reloads at the same moment can crash it.
    BAR.show(70, 'מחליף לעברית')
    settle()
    if setting('locale.language') != HEBREW:
        rpc('Settings.SetSettingValue', setting='locale.language', value=HEBREW)
        settle()
        save()
    BAR.show(85, 'מפעיל את Idan Lite', fresh=True)
    if xbmc.getSkinDir() != SKIN:
        rpc('Settings.SetSettingValue', setting='lookandfeel.skin', value=SKIN)
        wait(120, lambda: xbmc.getSkinDir() == SKIN)
    # Kodi's "keep this skin?" question comes once the skin has loaded, which is slow on a TV.
    settle()
    if MONITOR.abortRequested() or xbmc.getSkinDir() != SKIN or setting('lookandfeel.skin') != SKIN:
        return False
    BAR.show(95, 'שומר', fresh=True)
    save()
    return not MONITOR.waitForAbort(2)


def finish():
    # Offered once. Afterwards the skin can still be installed from this repository.
    xbmcvfs.mkdirs(os.path.dirname(DONE))
    with open(DONE, 'w') as f:
        f.write('1')


def main():
    if MONITOR.waitForAbort(3):
        return
    if os.path.exists(DONE):
        # Installed before, but Kodi opened with another skin: lost, or changed on purpose.
        if not has(SKIN) or xbmc.getSkinDir() == SKIN or os.path.exists(KEEP_OTHER):
            return
        if not xbmcgui.Dialog().yesno('Idan Lite', 'Idan Lite לא פעיל. להפעיל אותו שוב?', nolabel='לא, ולא לשאול שוב', yeslabel='כן'):
            with open(KEEP_OTHER, 'w') as f:
                f.write('1')
            return
    update_automatically()
    result = has(SKIN) or install()
    if result is False:
        finish()
    elif result:
        # Not finished until the skin is really in use and saved; if Kodi is closed before
        # that, this carries on the next time it opens.
        for _ in range(3):
            if switch():
                finish()
                BAR.close()
                xbmcgui.Dialog().ok('Idan Lite', 'ההתקנה הסתיימה. אפשר להתחיל לצפות.')
                return
            if MONITOR.abortRequested():
                return
    if result is not False and not MONITOR.abortRequested():
        BAR.close()
        xbmcgui.Dialog().ok('Idan Lite', 'ההתקנה לא הסתיימה. בדקו את החיבור לאינטרנט, ואז סגרו ופתחו את Kodi כדי להמשיך.')


try:
    main()
finally:
    BAR.close()
