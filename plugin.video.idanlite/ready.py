# -*- coding: utf-8 -*-
"""Finds a channel's stream address before it is needed. Idan Plus does that itself each time a channel is opened,
which on a TV takes most of the waiting time. This runs the same Idan Plus code, but once and in the background."""
import importlib
import json
import sys
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui

IDAN = 'plugin.video.idanplus'
HOME = xbmcgui.Window(10000)
NAME = 'idanlite.ready.'
STUCK = 'idanlite.finder_stuck'   # set when an answer never came, so that no other channel waits for one
KEEP = 600         # seconds an address is good for; the shortest-lived ones (Keshet) last 15 minutes
RESERVE = 30       # seconds behind the broadcast, so that a short network problem does not stop the picture
REFRESH = 480      # seconds after which the background round finds it again
REJECTED = 900     # seconds to leave alone a channel whose address did not play
TRY_AGAIN = 60     # seconds before asking again for one that was not found
IDLE = 600         # seconds without a button press, and nothing playing, after which the round stops
DWELL = 0.5        # seconds on a channel before its address is worth finding
LISTS = ('50', '90', '1150')   # home screen channels, home screen guide, channels over live video
lock = threading.Lock()
loaded = None      # the version of Idan Plus in memory


def load():
    """Idan Plus' shared code, loaded again after it is updated."""
    global loaded
    addon = xbmcaddon.Addon(IDAN)
    version, path = addon.getAddonInfo('version'), addon.getAddonInfo('path')
    if loaded != version:
        for name in [n for n in sys.modules if n == 'resources' or n.startswith('resources.')]:
            del sys.modules[name]
        if path not in sys.path:
            sys.path.insert(0, path)
        requests = importlib.import_module('requests')
        if not hasattr(requests.Session, 'idanlite'):   # Idan Plus would wait for ever
            ask = requests.Session.request
            requests.Session.idanlite = True
            requests.Session.request = lambda self, method, url, **more: ask(
                self, method, url, **dict(more, timeout=more.get('timeout') or 8))
        importlib.import_module('resources.lib.common')
        loaded = version
    return sys.modules['resources.lib.common']


def find(channel_id):
    """What Idan Plus would hand to Kodi for this channel: an address and the settings that go with it."""
    with lock:
        common = load()
        channel = common.GetChannel(channel_id)
        found = []

        def catch(url, quality='best', name='', iconimage='', adaptive=False, props=None, *_, **__):
            settings = dict(props or {})
            if adaptive or '.m3u8' in url:   # Kodi's own player starts these slower and keeps less in reserve
                url, _, headers = url.partition('|')
                settings.update({'inputstream': 'inputstream.adaptive',
                                 'inputstream.adaptive.manifest_headers': headers,
                                 'inputstream.adaptive.stream_headers': headers})
                if int(xbmc.getInfoLabel('System.BuildVersion').split('.')[0]) >= 22:
                    settings['inputstream.adaptive.manifest_config'] = json.dumps({'live_delay': RESERVE})
                else:
                    settings['inputstream.adaptive.live_delay'] = str(RESERVE)
            if url.startswith('http'):   # anything else means Idan Plus has changed
                found.append({'path': url, 'settings': settings})

        original, common.PlayStream = common.PlayStream, catch
        try:
            module = importlib.import_module('resources.lib.' + channel['module'])
            watch = getattr(module, 'WatchLive', None) or module.Watch
            watch(channel_id, common_name(channel), '', channel.get('my_bitrate') or 'best')
        finally:
            common.PlayStream = original
        return found[0] if found else None


def common_name(channel):
    return channel.get('my_name') or channel['name']


def known(channel_id):
    """What was found lately, {} if nothing could be found, or None if it is not known."""
    text = HOME.getProperty(NAME + channel_id)
    found = json.loads(text) if text else None
    if not found or time.time() - found['time'] > (KEEP if found.get('path') else TRY_AGAIN):
        return None
    return found if found.get('path') else {}


def age(channel_id):
    text = HOME.getProperty(NAME + channel_id)
    return time.time() - json.loads(text)['time'] if text else float('inf')


def reject(channel_id):
    """The address did not play: open the channel through Idan Plus for a while."""
    HOME.setProperty(NAME + channel_id, json.dumps({'time': time.time() + REJECTED}))


class Finder:
    """Runs in the service: finds the address of the channel under the viewer's hand."""

    def __init__(self, prefix):
        self.prefix = prefix
        self.busy = set()
        self.at, self.since, self.done = None, 0, None
        self.next_round = time.time() + 10   # let Kodi finish starting

    def ask(self, channel_id, again=False):
        if channel_id in self.busy or (known(channel_id) is not None and not again):
            return
        self.busy.add(channel_id)
        threading.Thread(target=self.work, args=(channel_id,), daemon=True).start()

    def work(self, channel_id):
        found = None
        try:
            found = find(channel_id)
        except Exception as error:   # Idan Plus changed, or there is no connection: opening it the usual way still works
            xbmc.log('idanlite: address of {}: {!r}'.format(channel_id, error), xbmc.LOGWARNING)
        if found or known(channel_id) is None:   # keep one that still works
            HOME.setProperty(NAME + channel_id, json.dumps(dict(found or {}, time=time.time())))
        HOME.clearProperty(STUCK)
        self.busy.discard(channel_id)

    def round(self, channels):
        """Keep the addresses of the viewer's channels fresh, one at a time, for as long as Kodi is in use."""
        now = time.time()
        if now < self.next_round or self.busy:
            return
        self.next_round = now + 2
        if not xbmc.getCondVisibility('Player.HasMedia') and xbmc.getGlobalIdleTime() > IDLE:
            return
        old = [(age(c), c) for c in channels()]
        old = [c for seconds, c in old if seconds > REFRESH]
        if old:
            self.ask(old[0], True)
        else:
            self.next_round = now + 30

    def follow(self):
        """Called several times a second."""
        now, here = time.time(), None
        for number in LISTS:
            if xbmc.getCondVisibility('Control.HasFocus({})'.format(number)):
                path = xbmc.getInfoLabel('Container({}).ListItem.FileNameAndPath'.format(number))
                here = path[len(self.prefix):] if path.startswith(self.prefix) else None
                break
        if here != self.at:
            self.at, self.since, self.done = here, now, None
        elif here and here != self.done and now - self.since > DWELL:
            self.done = here   # once per visit, not every ten minutes on an idle screen
            self.ask(here)
