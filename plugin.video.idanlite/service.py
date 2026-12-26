# -*- coding: utf-8 -*-
"""Keeps the skin's channel list fresh and tells the skin when live TV is playing."""
import json
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import nextup
import prefs
import upkeep

IDAN = 'plugin.video.idanplus'
SKIN = 'skin.idanlite'
HOME = xbmcgui.Window(10000)
MINE = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.idanlite/')


LITE_PLAY = 'plugin://plugin.video.idanlite/?play='
START_LIMIT = 25    # seconds to wait for a picture before trying the next backup
WATCHED_AFTER = 10  # seconds of viewing before a channel counts as recently watched
STABLE_AFTER = 60   # seconds of playback after which a later drop gets a full new round of attempts
REMEMBER_FOR = 1800  # seconds to go straight to a backup that worked, before trying the main link again


class Player(xbmc.Player):
    """Watches live channels and moves to the next backup link when one fails."""

    def __init__(self):
        super().__init__()
        self.attempt = None   # what plugin.py last handed to Kodi
        self.started = 0      # when its picture appeared; 0 while still opening
        self.failed = False
        self.tried = set()
        self.quiet_since = 0
        self.good = {}
        self.counted = False
        self.waiting = None   # a backup link to start once the failed player has fully closed
        self.idle_since = 0

    def onAVStarted(self):
        path = xbmc.getInfoLabel('Player.FilenameAndPath')
        lite = path.startswith(LITE_PLAY)
        if lite or (path.startswith('plugin://' + IDAN) and 'mode=10' in path):
            HOME.setProperty('idanlite.live', '1')
        else:
            HOME.clearProperty('idanlite.live')
        self.offer_next()
        self.read_attempt()
        if not lite:
            self.attempt = None
        elif self.attempt:
            self.started = time.time()
            self.failed = False
            self.counted = False
            if self.attempt['number']:
                self.good[self.attempt['id']] = (self.attempt['number'], time.time())
            else:
                self.good.pop(self.attempt['id'], None)

    def offer_next(self):
        """Tell the skin which episode its "next" button plays; no episode, no button."""
        found = None
        try:
            found = nextup.find(self.getPlayingItem())
        except Exception as error:   # Idan Plus changed, or playback just stopped: only the button is lost
            xbmc.log('idanlite: next episode: {!r}'.format(error), xbmc.LOGWARNING)
        HOME.setProperty('idanlite.nextname', found[0] if found else '')
        HOME.setProperty('idanlite.next', found[1] if found else '')

    def onPlayBackStopped(self):
        HOME.clearProperty('idanlite.next')
        HOME.clearProperty('idanlite.live')
        if self.started:   # stopped by the viewer, or replaced by another channel
            self.attempt = None
            self.started = 0

    def onPlayBackEnded(self):
        HOME.clearProperty('idanlite.next')
        HOME.clearProperty('idanlite.live')
        if self.started:   # live channels do not end by themselves
            self.failed = True

    def onPlayBackError(self):
        HOME.clearProperty('idanlite.next')
        HOME.clearProperty('idanlite.live')
        self.failed = True

    def read_attempt(self):
        text = HOME.getProperty('idanlite.attempt')
        if not text:
            return
        HOME.clearProperty('idanlite.attempt')
        self.attempt = json.loads(text)
        self.waiting = None
        self.started = 0
        self.failed = False
        self.quiet_since = 0
        if not self.attempt['retry']:
            self.tried = set()
        self.tried.add(self.attempt['number'])

    def check(self):
        """Called often from the main loop. Returns True while a channel is still opening."""
        now = time.time()
        fresh = {k: v for k, v in self.good.items() if now - v[1] < REMEMBER_FOR}
        self.good = fresh
        HOME.setProperty('idanlite.good', json.dumps({k: v[0] for k, v in fresh.items()}))
        self.read_attempt()
        if self.waiting:
            self.start_backup()
            return True
        if not self.attempt:
            self.failed = False
            return False
        if self.started:
            if not self.failed:
                if not self.counted and now - self.started > WATCHED_AFTER:
                    self.counted = True
                    prefs.watched(MINE, self.attempt['id'])
                    HOME.setProperty('idanlite.tick', str(now))
                return False
            if now - self.started > STABLE_AFTER:
                self.tried = {self.attempt['number']}
        elif not self.failed:
            error = xbmc.getCondVisibility('Window.IsActive(okdialog)')
            busy = xbmc.getCondVisibility('Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)')
            if not error and now - self.attempt['time'] < START_LIMIT:
                if busy or self.isPlaying():
                    self.quiet_since = 0
                elif not self.quiet_since:
                    self.quiet_since = now
                elif now - self.quiet_since > 4:   # nothing is opening any more: the viewer cancelled
                    self.attempt = None
                    return False
                return True
        self.next_link()
        return self.waiting is not None

    def next_link(self):
        attempt, self.attempt, self.failed, self.started = self.attempt, None, False, 0
        self.good.pop(attempt['id'], None)
        left = [n for n in range(attempt['count']) if n not in self.tried]
        xbmc.log('idanlite: {} link {} failed, left {}'.format(attempt['id'], attempt['number'], left), xbmc.LOGINFO)
        if not left:
            return   # Kodi's own error message stays on screen
        xbmc.executebuiltin('Dialog.Close(okdialog,true)')
        xbmcgui.Dialog().notification(attempt['name'], 'עובר לשידור גיבוי', xbmcgui.NOTIFICATION_INFO, 3000, False)
        if xbmc.getCondVisibility('Window.IsActive(busydialog)'):
            xbmc.executebuiltin('Action(Back,busydialog)')   # still opening: cancel it properly
        if self.isPlaying():
            xbmc.executebuiltin('PlayerControl(Stop)')
        self.waiting = dict(attempt, number=left[0], retry=True, since=time.time())
        self.idle_since = 0

    def start_backup(self):
        """Opening a stream while the failed one is still closing can crash Kodi, so wait for quiet first."""
        now = time.time()
        if self.isPlaying() or xbmc.getCondVisibility(
                'Player.HasMedia | Window.IsActive(busydialog) | Window.IsActive(busydialognocancel) | Window.IsActive(okdialog)'):
            self.idle_since = 0
            xbmc.executebuiltin('Dialog.Close(okdialog,true)')
            if now - self.waiting['since'] > 20:
                self.waiting = None
            return
        self.idle_since = self.idle_since or now
        if now - self.idle_since < 1:
            return
        following, self.waiting = self.waiting, None
        HOME.setProperty('idanlite.try', json.dumps({'id': following['id'], 'number': following['number']}))
        self.attempt = dict(following, time=now)
        self.tried.add(following['number'])
        self.failed = False
        self.quiet_since = 0
        xbmc.executebuiltin('PlayMedia({}{})'.format(LITE_PLAY, following['id']))


def stamps(folder):
    found = []
    for name in ('displayChannels.json', 'epg.json'):
        try:
            found.append(os.path.getmtime(os.path.join(folder, name)))
        except OSError:
            found.append(0)
    return found


def main():
    monitor = xbmc.Monitor()
    player = Player()
    updated = upkeep.updated(os.path.join(MINE, 'version'))
    upkeep.enable_parts()
    folder = xbmcvfs.translatePath(xbmcaddon.Addon(IDAN).getAddonInfo('profile'))
    flag = os.path.join(MINE, 'hebrew_set')
    seen, refreshed, asked, focused, started = None, 0, False, False, time.time()
    next_round = 0
    calm_since = 0
    while not monitor.abortRequested():
        opening = player.check()
        if time.time() < next_round and not monitor.waitForAbort(0.5 if opening else 1):
            continue
        now = time.time()
        next_round = now + (3 if focused else 0.5)
        current = stamps(folder)
        # Idan Plus downloads its lists at startup; ask again if they never arrived.
        if not all(current) and not asked and now - started > 30:
            asked = True
            xbmc.executebuiltin('RunPlugin(plugin://{}/?mode=7)'.format(IDAN))
        on_screen = xbmc.getCondVisibility('Window.IsVisible(home) | Window.IsVisible(videoosd)')
        if current != seen or (on_screen and now - refreshed >= 60):
            seen, refreshed = current, now
            HOME.setProperty('idanlite.tick', str(int(now)))
        if xbmc.getSkinDir() == SKIN:
            # Changing the language reloads the whole interface, which can crash Kodi while
            # the skin itself is still loading, so wait for a settled home screen.
            if not xbmc.getCondVisibility('Window.IsActive(home) + !System.HasActiveModalDialog'):
                calm_since = 0
            elif not calm_since:
                calm_since = now
            elif now - calm_since > 5:
                upkeep.use_hebrew(flag)
                if updated:
                    updated = False
                    upkeep.after_update()
            upkeep.hebrew_keyboard(os.path.join(MINE, 'keyboard_set'))
            upkeep.silence(os.path.join(MINE, 'sounds_off'))
            upkeep.hide_parent_row(os.path.join(MINE, 'parent_row_set'))
            # The list is empty while the home screen opens, so it cannot take the focus by itself.
            if not focused and xbmc.getCondVisibility(
                    'Window.IsActive(home) + Integer.IsGreater(Container(50).NumItems,0)'):
                focused = True
                if xbmc.getCondVisibility('Control.HasFocus(201)'):
                    xbmc.executebuiltin('SetFocus(50)')
        if monitor.waitForAbort(0.5):
            break


main()