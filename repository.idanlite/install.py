# -*- coding: utf-8 -*-
"""Offers the skin once after this add-on is installed, then switches to it."""
import json
import os

import xbmc
import xbmcgui
import xbmcvfs

SKIN = 'skin.idanlite'
HEBREW = 'resource.language.he_il'
DONE = xbmcvfs.translatePath('special://profile/addon_data/repository.idanlite/done')
MONITOR = xbmc.Monitor()


def rpc(method, **params):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result')


def installed():
    return xbmc.getCondVisibility('System.HasAddon({})'.format(SKIN))


def tell(text):
    xbmcgui.Dialog().notification('Idan Lite', text, xbmcgui.NOTIFICATION_INFO, 6000, False)


def install():
    """Kodi asks the viewer to confirm, then brings the skin and everything it needs."""
    tell('מכין את ההתקנה')
    asked = False
    for second in range(600):
        if installed():
            return True
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)'):
            asked = True
        elif not asked:
            if second % 30 == 0:
                xbmc.executebuiltin('UpdateAddonRepos')
            elif second % 6 == 0:
                xbmc.executebuiltin('InstallAddon({})'.format(SKIN))
            if second > 120:
                tell('ההתקנה לא הצליחה. בדקו את החיבור לאינטרנט והפעילו מחדש את Kodi')
                return False
        elif not xbmc.getCondVisibility('Window.IsActive(progressdialog) | Window.IsActive(extendedprogressdialog)'):
            # Answered: either Kodi is about to finish, or the viewer said no.
            if MONITOR.waitForAbort(8):
                return False
            if not installed() and not xbmc.getCondVisibility('Window.IsActive(progressdialog) | Window.IsActive(extendedprogressdialog)'):
                return False
        if MONITOR.waitForAbort(1):
            return False
    return False


def settle():
    """Wait until the home screen has been up, with nothing over it, for a few seconds."""
    calm = 0
    for _ in range(120):
        quiet = xbmc.getCondVisibility('Window.IsActive(home) + !System.HasActiveModalDialog')
        calm = calm + 1 if quiet else 0
        if calm == 5 or MONITOR.waitForAbort(1):
            break


def switch():
    # Language first, then the skin, never together: Kodi reloads its whole interface
    # for each, and two reloads at the same moment can crash it.
    settle()
    if (rpc('Settings.GetSettingValue', setting='locale.language') or {}).get('value') != HEBREW:
        rpc('Settings.SetSettingValue', setting='locale.language', value=HEBREW)
        settle()
    if MONITOR.abortRequested() or xbmc.getSkinDir() == SKIN:
        return
    rpc('Settings.SetSettingValue', setting='lookandfeel.skin', value=SKIN)
    # Kodi asks whether to keep the new skin and goes back after 10 seconds.
    # The viewer has just agreed to install it, so answer yes.
    for _ in range(40):
        if MONITOR.waitForAbort(0.5):
            return
        if xbmc.getCondVisibility('Window.IsActive(yesnodialog)') and xbmc.getSkinDir() == SKIN:
            xbmc.executebuiltin('SendClick(yesnodialog,11)')
            return


def main():
    if os.path.exists(DONE) or MONITOR.waitForAbort(3):
        return
    if installed() or install():
        switch()
    if MONITOR.abortRequested():
        return
    # Offered once. Afterwards the skin can still be installed from this repository.
    xbmcvfs.mkdirs(os.path.dirname(DONE))
    with open(DONE, 'w') as f:
        f.write('1')


main()
