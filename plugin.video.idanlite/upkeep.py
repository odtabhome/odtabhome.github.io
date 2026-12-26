# -*- coding: utf-8 -*-
"""Keeps Hebrew, the keyboard and the add-ons the skin needs in working order."""
import json
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

HEBREW = 'resource.language.he_il'
KEYBOARD = 'Hebrew ABC'
PARTS = ('inputstream.adaptive', 'plugin.video.idanplus', HEBREW)
KEYMAP = 'special://profile/keymaps/idanlite.xml'
# Kodi treats the remote's channel buttons as "skip" during a video. Hand them to service.py, which changes
# channel during live TV (or opens the channel list when held) and jumps 10 seconds or more in anything else.
KEYS = '<keymap>{}</keymap>'.format(''.join(
    '<{0}><keyboard>'
    '<pageup>NotifyAll(idanlite,up)</pageup><pagedown>NotifyAll(idanlite,down)</pagedown>'
    '<pageup mod="longpress">NotifyAll(idanlite,hold_up)</pageup>'
    '<pagedown mod="longpress">NotifyAll(idanlite,hold_down)</pagedown>'
    '</keyboard></{0}>'.format(window) for window in ('FullscreenVideo', 'VideoOSD', 'BusyDialog')))
MISSING_TEXT = 'משלים רכיבים אחרי העדכון'
MINE = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.idanlite/')


def rpc(method, **params):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    return json.loads(xbmc.executeJSONRPC(json.dumps(request))).get('result')


def save():
    """Kodi keeps changed settings in memory until it closes properly, which a TV rarely lets it do.
    Changing any skin setting makes it write everything to disk."""
    xbmc.executebuiltin('Skin.SetBool(idanlite_saved)', True)


def hebrew_keyboard(flag):
    """Add the Hebrew keyboard once, and open every keyboard in Hebrew for as long as it is in the viewer's list."""
    if xbmc.getCondVisibility('Window.IsActive(virtualkeyboard)'):
        return
    layouts = (rpc('Settings.GetSettingValue', setting='locale.keyboardlayouts') or {}).get('value') or []
    first = not os.path.exists(flag)
    if first and KEYBOARD not in layouts:
        layouts = [KEYBOARD] + layouts[:2]   # Kodi allows three
        if not rpc('Settings.SetSettingValue', setting='locale.keyboardlayouts', value=layouts):
            return
    active = (rpc('Settings.GetSettingValue', setting='locale.activekeyboardlayout') or {}).get('value')
    if KEYBOARD in layouts and active != KEYBOARD:
        rpc('Settings.SetSettingValue', setting='locale.activekeyboardlayout', value=KEYBOARD)
        save()
    if first:
        save()
        xbmcvfs.mkdirs(os.path.dirname(flag))
        with open(flag, 'w') as f:
            f.write('1')


def enabled(addon):
    """True or False, or None if it is not installed."""
    details = (rpc('Addons.GetAddonDetails', addonid=addon, properties=['enabled']) or {}).get('addon')
    return details['enabled'] if details else None


def enable_parts():
    """Some devices ship the stream add-on switched off, and Keshet 12 among others needs it."""
    for addon in PARTS:
        if enabled(addon) is False:
            rpc('Addons.SetAddonEnabled', addonid=addon, enabled=True)


def updated(path):
    """True once after each new version of this add-on (not on a first install)."""
    version = xbmcaddon.Addon('plugin.video.idanlite').getAddonInfo('version')
    old = ''
    if os.path.exists(path):
        with open(path) as f:
            old = f.read()
    if old != version:
        xbmcvfs.mkdirs(os.path.dirname(path))
        with open(path, 'w') as f:
            f.write(version)
    # Versions before 0.4.4 did not keep this file.
    return old != version and (bool(old) or os.path.exists(os.path.join(os.path.dirname(path), 'hebrew_set')))


def after_update():
    missing = [addon for addon in PARTS if enabled(addon) is None]
    if missing:
        repair(MISSING_TEXT)
    else:
        save()
        xbmcgui.Dialog().notification('Idan Lite', 'העדכון הותקן', xbmcgui.NOTIFICATION_INFO, 5000, False)


def repair(text='בודק את הרכיבים'):
    """Bring back anything missing or switched off, and set and save Hebrew, the keyboard and the lists."""
    monitor, bar = xbmc.Monitor(), xbmcgui.DialogProgressBG()
    bar.create('Idan Lite', text)
    try:
        enable_parts()
        missing = [addon for addon in PARTS if enabled(addon) is None]
        if missing:
            xbmc.executebuiltin('UpdateAddonRepos')
        for number, addon in enumerate(missing):
            bar.update(10 + 50 * number // len(missing), 'Idan Lite', 'מתקין רכיב חסר')
            for second in range(90):
                if second % 30 == 3:   # Kodi asks the viewer to agree
                    if not xbmc.getCondVisibility('System.HasActiveModalDialog'):
                        xbmc.executebuiltin('InstallAddon({})'.format(addon))
                if enabled(addon) is not None or monitor.waitForAbort(1):
                    break
        enable_parts()
        bar.update(60, 'Idan Lite', 'מגדיר עברית')
        for name in ('hebrew_set', 'keyboard_set', 'parent_row_set', 'plain_rows_set'):
            path = os.path.join(MINE, name)
            if os.path.exists(path):
                os.remove(path)
        use_hebrew(os.path.join(MINE, 'hebrew_set'))
        hebrew_keyboard(os.path.join(MINE, 'keyboard_set'))
        hide_parent_row(os.path.join(MINE, 'parent_row_set'))
        if enabled('plugin.video.idanplus'):
            plain_rows(os.path.join(MINE, 'plain_rows_set'))
        channel_keys()
        bar.update(80, 'Idan Lite', 'מרענן את רשימת הערוצים')
        xbmc.executebuiltin('RunPlugin(plugin://plugin.video.idanplus/?mode=7)', True)
        xbmcgui.Window(10000).setProperty('idanlite.tick', str(time.time()))
        save()
        monitor.waitForAbort(1)
        left = [addon for addon in PARTS if not enabled(addon)]
    finally:
        bar.close()
    if left:
        xbmcgui.Dialog().ok('Idan Lite', 'חלק מהרכיבים עדיין חסרים. בדקו את החיבור לאינטרנט ונסו שוב.')
    else:
        xbmcgui.Dialog().notification('Idan Lite', 'הכול תקין', xbmcgui.NOTIFICATION_INFO, 5000, False)


def use_hebrew(flag):
    """Switch Kodi to Hebrew the first time the skin runs. Later changes by the user are kept."""
    if os.path.exists(flag):
        return
    current = rpc('Settings.GetSettingValue', setting='locale.language') or {}
    if current.get('value') != HEBREW:
        if not rpc('Settings.SetSettingValue', setting='locale.language', value=HEBREW):
            return  # language pack not ready yet; try again next time round
    save()
    xbmcvfs.mkdirs(os.path.dirname(flag))
    with open(flag, 'w') as f:
        f.write('1')


def silence(flag):
    """Turn Kodi's menu sounds off once. The viewer can turn them on again in Kodi's sound settings."""
    if not os.path.exists(flag) and rpc('Settings.SetSettingValue', setting='audiooutput.guisoundmode', value=0):
        save()
        xbmcvfs.mkdirs(os.path.dirname(flag))
        with open(flag, 'w') as f:
            f.write('1')


def clock_24(flag):
    """Show 24-hour times everywhere in Kodi, once. The viewer can change it in Kodi's regional settings."""
    if not os.path.exists(flag) and rpc('Settings.SetSettingValue', setting='locale.use24hourclock', value='24hours'):
        save()
        xbmcvfs.mkdirs(os.path.dirname(flag))
        with open(flag, 'w') as f:
            f.write('1')


def plain_rows(flag):
    """Idan Plus colours its rows orange and yellow, unreadable on the blue bar, and adds a sorting row to the
    favourites that makes an empty list look full. Change that once; its settings can bring them back."""
    if os.path.exists(flag):
        return
    idan = xbmcaddon.Addon('plugin.video.idanplus')
    for name in ('chColor', 'prColor', 'timesColor'):
        idan.setSetting(name, 'none')
    idan.setSetting('showFavSort', 'false')
    xbmcvfs.mkdirs(os.path.dirname(flag))
    with open(flag, 'w') as f:
        f.write('1')


def channel_keys():
    path = xbmcvfs.translatePath(KEYMAP)
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            if f.read() == KEYS:
                return
    xbmcvfs.mkdirs(os.path.dirname(path))
    with open(path, 'w', encoding='utf-8') as f:
        f.write(KEYS)
    xbmc.executebuiltin('Action(reloadkeymaps)')


def hide_parent_row(flag):
    """At an add-on's first page Kodi's ".." row leads to an error, so the skin has its own Back button."""
    if not os.path.exists(flag) and rpc('Settings.SetSettingValue', setting='filelists.showparentdiritems', value=False):
        save()
        xbmcvfs.mkdirs(os.path.dirname(flag))
        with open(flag, 'w') as f:
            f.write('1')
