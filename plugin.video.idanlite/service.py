# -*- coding: utf-8 -*-
"""Keeps the skin's channel list fresh and tells the skin when live TV is playing."""
import json
import os
import time
from urllib.parse import quote_plus, unquote_plus

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import idandata
import nextup
import prefs
import ready
import trail
import upkeep

IDAN = 'plugin.video.idanplus'
SKIN = 'skin.idanlite'
HOME = xbmcgui.Window(10000)
MINE = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.idanlite/')


LITE_PLAY = 'plugin://plugin.video.idanlite/?play='
START_LIMIT = 25    # seconds to wait for a picture before trying the next backup
WATCHED_AFTER = 10  # seconds of viewing before a channel counts as recently watched
STABLE_AFTER = 60   # seconds of playback after which a later drop gets a full new round of attempts
ZAP_AFTER = 1.5     # seconds after the last channel button press before the channel opens
PAUSE_FROM = 300    # seconds of video a channel must keep online for a pause to make sense
BEHIND_FROM = 30    # seconds behind the broadcast before the viewer is told
BUSY = 'Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)'
WATCHING = '[Window.IsActive(fullscreenvideo) | Window.IsActive(videoosd)] + ![{}]'.format(BUSY)
LIST_READY = 'Window.IsActive(videoosd) + Integer.IsGreater(Container(1150).NumItems,0)'
REMEMBER_FOR = 1800  # seconds to go straight to a backup that worked, before trying the main link again


def delay_text(seconds):
    minutes = int(seconds // 60)
    if minutes < 1:
        return 'באיחור של פחות מדקה'
    if minutes < 3:
        return 'באיחור של ' + ('דקה', 'שתי דקות')[minutes - 1]
    return 'באיחור של {} דקות'.format(minutes) if minutes < 60 else 'באיחור של יותר משעה'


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
        self.channel = None   # the live channel on screen, or on its way
        self.zap = None       # the channel the viewer is moving to with the channel buttons
        self.rows = []
        self.tuning = 0       # until when a channel chosen that way may still be opening
        self.card_until = 0
        self.list_until = 0
        self.moves = 0        # channel button presses the list on screen has not followed yet
        self.moves_until = 0
        self.picked = None    # the row those presses reached, and when
        self.edge = None      # how far from the end of the stream the live picture normally is
        self.paused_at = 0
        self.measured = 0

    def onAVStarted(self):
        path = xbmc.getInfoLabel('Player.FilenameAndPath')
        lite = path.startswith(LITE_PLAY)
        self.tuning = 0
        self.edge, self.paused_at = None, 0
        HOME.clearProperty('idanlite.behind')
        if lite:
            self.channel = unquote_plus(path[len(LITE_PLAY):])
        if self.card_until and not self.zap:
            self.card_until = time.time() + 2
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
        HOME.clearProperty('idanlite.behind')
        if self.started:   # stopped by the viewer, or replaced by another channel
            self.attempt = None
            self.started = 0

    def onPlayBackEnded(self):
        HOME.clearProperty('idanlite.next')
        HOME.clearProperty('idanlite.live')
        HOME.clearProperty('idanlite.behind')
        if self.started:   # live channels do not end by themselves
            self.failed = True

    def onPlayBackError(self):
        HOME.clearProperty('idanlite.next')
        HOME.clearProperty('idanlite.live')
        HOME.clearProperty('idanlite.behind')
        self.failed = True

    def onPlayBackPaused(self):
        self.paused_at = time.time()

    def onPlayBackResumed(self):
        self.paused_at = 0

    def measure(self):
        """After a pause or a rewind, tell the skin how far behind the broadcast the viewer is."""
        now = time.time()
        if now - self.measured < 1:
            return
        self.measured = now
        text = short = ''
        if HOME.getProperty('idanlite.live') and self.isPlaying() and xbmc.getCondVisibility('Player.SeekEnabled'):
            try:
                gap = self.getTotalTime() - self.getTime()
            except RuntimeError:   # just stopped
                return
            if 0 < self.getTotalTime() < PAUSE_FROM:
                short = '1'
            elif self.getTotalTime() > 0:
                if self.paused_at:   # the stream's length stands still too
                    gap += now - self.paused_at
                self.edge = gap if self.edge is None else min(self.edge, gap)
                if gap - self.edge >= BEHIND_FROM:
                    text = delay_text(gap - self.edge)
        if short != HOME.getProperty('idanlite.short'):
            HOME.setProperty('idanlite.short', short)
        if text != HOME.getProperty('idanlite.behind'):
            HOME.setProperty('idanlite.behind', text)

    def go_live(self):
        if self.edge is not None and self.isPlaying():
            self.seekTime(self.getTotalTime() - self.edge)
            if xbmc.getCondVisibility('Player.Paused'):
                self.pause()

    def key(self, name):
        """A channel button. It opens the channel list and moves in it, and the channel opens once the viewer
        stops pressing. Holding the button only opens the list."""
        if name == 'live':
            self.go_live()
            return
        up = name.endswith('up')
        if not (HOME.getProperty('idanlite.live') or self.zap or time.time() < self.tuning):
            xbmc.executebuiltin('Action({})'.format('StepForward' if up else 'StepBack'))
        elif self.zap or not xbmc.getCondVisibility(WATCHING):   # a channel is still opening: no list to show
            if not name.startswith('hold'):
                self.step(-1 if up else 1)
        else:
            if name.startswith('hold'):
                self.list_until = time.time() + 5
            else:
                self.moves += -1 if up else 1
                self.moves_until = time.time() + 5
            if not xbmc.getCondVisibility('Window.IsActive(videoosd)'):
                xbmc.executebuiltin('ActivateWindow(videoosd)')
            self.move()

    def row_id(self, place):
        path = xbmc.getInfoLabel('Container(1150).ListItemAbsolute({}).FileNameAndPath'.format(place))
        return unquote_plus(path[len(LITE_PLAY):]) if path.startswith(LITE_PLAY) else ''

    def watching_row(self, count):
        return next((n for n in range(count) if self.row_id(n) == self.channel), 0)

    def move(self):
        """Move in the list on screen, from the channel being watched or from wherever the viewer already is."""
        if not self.moves:
            return
        if not xbmc.getCondVisibility(LIST_READY):   # still opening
            if time.time() > self.moves_until:
                self.moves = 0
            return
        count = int(xbmc.getInfoLabel('Container(1150).NumItems'))
        if xbmc.getCondVisibility('Control.HasFocus(1150)'):
            start = int(xbmc.getInfoLabel('Container(1150).CurrentItem') or 1) - 1
        else:
            start = self.watching_row(count)
        place, self.moves = (start + self.moves) % count, 0
        xbmc.executebuiltin('SetFocus(1150,{},absolute)'.format(place), True)
        self.picked = {'id': self.row_id(place), 'time': time.time(),
                       'name': xbmc.getInfoLabel('Container(1150).ListItemAbsolute({}).Label'.format(place)),
                       'logo': xbmc.getInfoLabel('Container(1150).ListItemAbsolute({}).Art(thumb)'.format(place)),
                       'show': xbmc.getInfoLabel('Container(1150).ListItemAbsolute({}).Property(programme)'.format(place))}

    def choose(self):
        """Open the row the channel buttons reached, unless the viewer closed the list or moved on with the arrows."""
        picked, self.picked = self.picked, None
        if not picked['id'] or not xbmc.getCondVisibility(LIST_READY + ' + Control.HasFocus(1150)') or \
                self.row_id(int(xbmc.getInfoLabel('Container(1150).CurrentItem') or 1) - 1) != picked['id']:
            return
        xbmc.executebuiltin('Dialog.Close(videoosd)')
        if picked['id'] != self.channel:
            self.show_card(picked['name'], picked['logo'], picked['show'])
            self.zap = picked
            self.tune()

    def show_card(self, name, logo, show):
        self.card_until = time.time() + 8
        HOME.setProperty('idanlite.zaplogo', logo)
        HOME.setProperty('idanlite.zapshow', show)
        HOME.setProperty('idanlite.zap', name)

    def step(self, places):
        """Only shows the next channel's name; it opens once the viewer stops pressing."""
        if not self.zap:
            folder = xbmcvfs.translatePath(xbmcaddon.Addon(IDAN).getAddonInfo('profile'))
            self.rows = prefs.arrange(idandata.live_channels(folder), prefs.load(MINE))
        if not self.rows:
            return
        ids = [row['id'] for row in self.rows]
        current = self.zap['id'] if self.zap else self.channel
        row = self.rows[(ids.index(current) + places) % len(ids) if current in ids else 0]
        self.zap = {'id': row['id'], 'name': row['name'], 'time': time.time()}
        self.show_card(row['name'], row['logo'], row['now']['name'].strip() if row['now'] else '')

    def due(self):
        """Something is waiting that should not wait for the main loop's next round."""
        return bool(self.list_until or self.moves or any(
            press and time.time() - press['time'] > ZAP_AFTER for press in (self.zap, self.picked)))

    def tune(self):
        target, self.zap = self.zap, None
        now = time.time()
        busy = xbmc.getCondVisibility('Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)')
        left = not xbmc.getCondVisibility(WATCHING)   # with Back, which also means: never mind the new channel
        if not busy and self.isPlaying() and (left or target['id'] == self.channel):
            self.card_until = now
            return
        self.channel, self.tuning = target['id'], now + START_LIMIT
        if self.isPlaying() and not busy and not self.waiting:
            xbmc.executebuiltin('PlayMedia({}{})'.format(LITE_PLAY, quote_plus(target['id'])))
            return
        # Another channel is still opening: cancel it, and start this one once Kodi is quiet.
        self.attempt, self.started, self.failed = None, 0, False
        if busy:
            xbmc.executebuiltin('Action(Back,busydialog)')
        if self.isPlaying():
            xbmc.executebuiltin('PlayerControl(Stop)')
        self.waiting = {'id': target['id'], 'name': target['name'], 'zap': True, 'since': now}
        self.idle_since = 0

    def buttons(self):
        now = time.time()
        self.move()
        if self.picked and now - self.picked['time'] > ZAP_AFTER:
            self.choose()
        if self.zap and now - self.zap['time'] > ZAP_AFTER:
            self.tune()
        if self.card_until and now > self.card_until:
            self.card_until = 0
            HOME.clearProperty('idanlite.zap')
        if self.list_until:
            if now > self.list_until:
                self.list_until = 0
            elif xbmc.getCondVisibility(LIST_READY):
                self.list_until = 0
                row = self.watching_row(int(xbmc.getInfoLabel('Container(1150).NumItems')))
                xbmc.executebuiltin('SetFocus(1150,{},absolute)'.format(row))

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
        if not self.attempt.get('ready'):   # if an address found earlier fails, try the same link afresh
            self.tried.add(self.attempt['number'])

    def check(self):
        """Called often from the main loop. Returns True while a channel is still opening."""
        now = time.time()
        fresh = {k: v for k, v in self.good.items() if now - v[1] < REMEMBER_FOR}
        self.good = fresh
        HOME.setProperty('idanlite.good', json.dumps({k: v[0] for k, v in fresh.items()}))
        self.read_attempt()
        self.buttons()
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
                self.tried = set() if self.attempt.get('ready') else {self.attempt['number']}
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
        if attempt.get('ready'):
            ready.reject(attempt['id'])
        left = [n for n in range(attempt['count']) if n not in self.tried]
        xbmc.log('idanlite: {} link {} failed, left {}'.format(attempt['id'], attempt['number'], left), xbmc.LOGINFO)
        if not left:
            return   # Kodi's own error message stays on screen
        xbmc.executebuiltin('Dialog.Close(okdialog,true)')
        if left[0]:
            xbmcgui.Dialog().notification(attempt['name'], 'עובר לשידור גיבוי', xbmcgui.NOTIFICATION_INFO, 3000, False)
        if xbmc.getCondVisibility('Window.IsActive(busydialog)'):
            xbmc.executebuiltin('Action(Back,busydialog)')   # still opening: cancel it properly
        if self.isPlaying():
            xbmc.executebuiltin('PlayerControl(Stop)')
        self.waiting = dict(attempt, number=left[0], retry=True, ready=False, since=time.time())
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
        if following.get('zap'):
            self.tuning = now + START_LIMIT
            xbmc.executebuiltin('PlayMedia({}{})'.format(LITE_PLAY, quote_plus(following['id'])))
            return
        HOME.setProperty('idanlite.try', json.dumps({'id': following['id'], 'number': following['number']}))
        self.attempt = dict(following, time=now)
        self.tried.add(following['number'])
        self.failed = False
        self.quiet_since = 0
        xbmc.executebuiltin('PlayMedia({}{})'.format(LITE_PLAY, following['id']))


class Monitor(xbmc.Monitor):
    def __init__(self, player, finder):
        super().__init__()
        self.player, self.finder = player, finder

    def onNotification(self, sender, method, data):
        if sender == 'idanlite':
            name = method.rpartition('.')[2]
            if name == 'find':
                self.finder.ask(json.loads(data))
            else:
                self.player.key(name)


def stamps(folder):
    found = []
    for name in ('displayChannels.json', 'epg.json'):
        try:
            found.append(os.path.getmtime(os.path.join(folder, name)))
        except OSError:
            found.append(0)
    return found


def main():
    player = Player()
    finder = ready.Finder(LITE_PLAY)
    monitor = Monitor(player, finder)
    title = trail.Trail()

    def channels():
        rows = idandata.live_channels(folder, programmes=False)
        return [row['id'] for row in prefs.arrange(rows, prefs.load(MINE))]

    def pause(seconds):
        """Wait, but keep the VOD title and the channel buttons quick. True when Kodi is closing."""
        end = time.time() + seconds
        while time.time() < end:
            if monitor.waitForAbort(0.2):
                return True
            title.follow()
            player.measure()
            try:
                finder.follow()
                if not player.waiting and not (player.attempt and not player.started) \
                        and not xbmc.getCondVisibility(BUSY):
                    finder.round(channels)   # never while a channel is opening
            except Exception as error:   # only a shortcut: it must never stop the rest of this service
                finder.next_round = time.time() + 60
                xbmc.log('idanlite: finder: {!r}'.format(error), xbmc.LOGWARNING)
            if player.due():
                break
        return False

    tidied = False
    updated = upkeep.updated(os.path.join(MINE, 'version'))
    upkeep.enable_parts()
    upkeep.channel_keys()
    folder = xbmcvfs.translatePath(xbmcaddon.Addon(IDAN).getAddonInfo('profile'))
    flag = os.path.join(MINE, 'hebrew_kept')
    seen, refreshed, asked, focused, started = None, 0, False, False, time.time()
    next_round = 0
    calm_since = 0
    while not monitor.abortRequested():
        opening = player.check()
        if time.time() < next_round and not pause(0.5 if opening else 1):
            continue
        now = time.time()
        next_round = now + (3 if focused else 0.5)
        current = stamps(folder)
        # Idan Plus downloads its lists at startup; ask again if they never arrived.
        if not all(current) and not asked and now - started > 30:
            asked = True
            xbmc.executebuiltin('RunPlugin(plugin://{}/?mode=7)'.format(IDAN))
        on_screen = xbmc.getCondVisibility('Window.IsVisible(home) | Window.IsVisible(videoosd)')
        moving = player.moves or player.picked   # a refresh now would move the list under the viewer
        if not moving and (current != seen or (on_screen and now - refreshed >= 60)):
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
                elif not tidied:
                    tidied = True
                    upkeep.tidy()
            upkeep.hebrew_keyboard(os.path.join(MINE, 'keyboard_set'))
            upkeep.silence(os.path.join(MINE, 'sounds_off'))
            upkeep.clock_24(os.path.join(MINE, 'clock_24_set'))
            upkeep.plain_rows(os.path.join(MINE, 'plain_rows_set'))
            upkeep.hide_parent_row(os.path.join(MINE, 'parent_row_set'))
            # The list is empty while the home screen opens, so it cannot take the focus by itself.
            if not focused and xbmc.getCondVisibility(
                    'Window.IsActive(home) + Integer.IsGreater(Container(50).NumItems,0)'):
                focused = True
                if xbmc.getCondVisibility('Control.HasFocus(201)'):
                    xbmc.executebuiltin('SetFocus(50)')
        if pause(0.5):
            break


main()