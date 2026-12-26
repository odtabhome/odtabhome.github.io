# -*- coding: utf-8 -*-
"""Which VOD episode follows the one playing, using the episode order Idan Plus saves."""
import importlib.util
import json
import os

import xbmcaddon
import xbmcvfs

IDAN = 'plugin.video.idanplus'


def find(item):
    """(name, play url) of the episode after the playing item, or None if there is none."""
    key = item.getProperty('idanplus_key')
    if not key:
        return None
    addon = xbmcaddon.Addon(IDAN)
    path = os.path.join(xbmcvfs.translatePath(addon.getAddonInfo('path')), 'resources', 'lib', 'watch_store.py')
    spec = importlib.util.spec_from_file_location('idan_watch_store', path)
    store = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(store)
    seasons = store.SeasonIndex(store.watch_folder(xbmcvfs.translatePath(addon.getAddonInfo('profile')))).load()
    hint = json.loads(item.getProperty('idanplus_prompt') or '{}').get('next')
    entry = store.choose_entry(hint, seasons, key)
    if not entry:
        return None
    return entry['name'], store.play_url(IDAN, entry, addon.getSetting(key.split(':')[0] + '_res'))
