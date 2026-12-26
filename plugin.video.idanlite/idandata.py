# -*- coding: utf-8 -*-
"""Reads the channel list and TV guide that Idan Plus keeps on disk. No network access."""
import json
import os
import re
import time
from urllib.parse import quote_plus, urlencode

IDAN = 'plugin.video.idanplus'
IDAN_URL = 'plugin://plugin.video.idanplus/'
VARIANT = re.compile(r'\s*-\s*(גיבוי.*|לקויי שמיעה)$')


def load(folder, name):
    try:
        with open(os.path.join(folder, name), encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def play_url(channel_id, channel, folder):
    # Idan Plus quotes these values twice in its own links, so do the same.
    return IDAN_URL + '?' + urlencode({
        'name': name_of(channel),
        'url': quote_plus(channel_id),
        'mode': channel['mode'],
        'iconimage': quote_plus(logo_of(channel, folder)),
        'module': channel['module'],
        'moredata': quote_plus(channel.get('my_bitrate') or 'best'),
    })


def name_of(channel):
    return channel.get('my_name') or channel['name']


def logo_of(channel, folder):
    if channel.get('my_image'):
        return os.path.join(folder, 'logos', 'channels', channel['my_image'])
    return channel['image']


def now_next(programmes, now):
    """Current programme (or None if there is a gap) and the one after it."""
    upcoming = [p for p in programmes if p['end'] > now][:2]
    if upcoming and upcoming[0]['start'] > now:
        return None, upcoming[0]
    return (upcoming + [None, None])[0], (upcoming + [None, None])[1]


def live_channels(folder, now=None, programmes=True):
    """Visible TV channels in order. Backups and accessible versions are folded into 'variants'."""
    now = now or time.time()
    guide = load(folder, 'epg.json') if programmes else {}   # a big file, slow to read on a TV
    groups = {}
    for channel_id, channel in load(folder, 'displayChannels.json').items():
        index = channel.get('my_index', channel.get('index', 0))
        if channel.get('type') != 'tv' or index == 0:
            continue
        match = VARIANT.search(channel['name'])
        base = VARIANT.sub('', channel['name'])
        groups.setdefault(base, []).append(
            (index, bool(match), match.group(1) if match else '', channel_id, channel))
    rows = []
    for members in groups.values():
        members.sort(key=lambda m: (m[1], m[0]))
        index, _, _, channel_id, channel = members[0]
        tvg = channel.get('my_tvgID') or channel.get('tvgID', '')
        current, following = now_next(guide.get(tvg, []) if tvg else [], now)
        rows.append({
            'index': index,
            'id': channel_id,
            'name': name_of(channel),
            'logo': logo_of(channel, folder),
            'url': play_url(channel_id, channel, folder),
            'tvg': tvg,
            'now': current,
            'next': following,
            'variants': [(label, play_url(cid, ch, folder)) for _, _, label, cid, ch in members[1:]],
        })
    rows.sort(key=lambda r: r['index'])
    return rows


def sources(folder, channel_id):
    """Name and links to try for a channel: the main one, then its backups in order."""
    for row in live_channels(folder, programmes=False):
        if row['id'] == channel_id:
            return row['name'], [row['url']] + [url for label, url in row['variants'] if label.startswith('גיבוי')]
    return '', []
