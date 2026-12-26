# -*- coding: utf-8 -*-
import json
import sys
import time
from urllib.parse import parse_qsl, quote_plus, urlencode

import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

import idandata
import prefs

HANDLE = int(sys.argv[1])
IMAGES = 'https://raw.githubusercontent.com/Fishenzon/repo/master/plugin.video.idanplus/images/'
COLUMNS = 4
ME = 'plugin://plugin.video.idanlite/'
MINE = xbmcvfs.translatePath('special://profile/addon_data/plugin.video.idanlite/')

# Same sections, in the same order, as Idan Plus' own VOD menu.
VOD = [
    ('כאן', 'kan', 0, '', 'kan.jpg'),
    ('קשת', 'keshet', 0, '', 'mako.png'),
    ('רשת', 'reshet', -1, '', '13tv.jpg'),
    ('עכשיו 14', '14tv', -1, '', '14tv.png'),
    ('כאן חינוכית', 'kan', 5, 'https://www.kankids.org.il', '23tv.jpg'),
    ('כאן ארכיון', 'kan', 41, 'https://www.kan.org.il/lobby/archive/', 'kan.jpg'),
    ('ערוץ 24', 'keshet', 1, 'https://www.mako.co.il/mako-vod-index?filter=provider&vcmId=3377c13070733210VgnVCM2000002a0c10acRCRD', '24tv.jpg'),
    ('i24news', 'i24news', -1, '', 'i24news.png'),
    ('ערוץ 9', '9tv', 0, '', '9tv.png'),
    ('ספורט 5', 'sport5', -1, '', 'Sport5.png'),
    ('ספורט 1', 'sport1', -1, '', 'sport1.jpg'),
]


def clock(stamp):
    return time.strftime('%H:%M', time.localtime(stamp))


def idan_folder():
    return xbmcvfs.translatePath(xbmcaddon.Addon(idandata.IDAN).getAddonInfo('profile'))


def play(channel_id):
    """Hand Kodi one of the channel's links. The service picks which, and moves on if it fails."""
    home = xbmcgui.Window(10000)
    name, urls = idandata.sources(idan_folder(), channel_id)
    wanted = json.loads(home.getProperty('idanlite.try') or '{}')
    home.clearProperty('idanlite.try')
    retry = wanted.get('id') == channel_id
    number = wanted['number'] if retry else json.loads(home.getProperty('idanlite.good') or '{}').get(channel_id, 0)
    if not urls:
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    number %= len(urls)
    home.setProperty('idanlite.attempt', json.dumps({
        'id': channel_id, 'name': name, 'number': number, 'count': len(urls), 'retry': retry, 'time': time.time()}))
    xbmcplugin.setResolvedUrl(HANDLE, True, xbmcgui.ListItem(name, path=urls[number], offscreen=True))


def refresh():
    xbmcgui.Window(10000).setProperty('idanlite.tick', str(time.time()))


def hide(channel_id):
    prefs.change(MINE, hidden=prefs.load(MINE)['hidden'] + [channel_id])
    refresh()
    xbmcgui.Dialog().notification('הערוץ הוסר', 'אפשר להחזיר אותו דרך "עריכת ערוצים"', xbmcgui.NOTIFICATION_INFO, 4000, False)


def manage():
    dialog = xbmcgui.Dialog()
    recent = prefs.load(MINE)['order'] == 'recent'
    choice = dialog.select('עריכת ערוצים', [
        'בחירת הערוצים שיוצגו',
        'סדר הרשימה: ' + ('נצפו לאחרונה' if recent else 'לפי מספר ערוץ')])
    if choice == 1:
        order = dialog.select('סדר הרשימה', ['נצפו לאחרונה', 'לפי מספר ערוץ'], preselect=0 if recent else 1)
        if order >= 0:
            prefs.change(MINE, order=('recent', 'number')[order])
            refresh()
    elif choice == 0:
        rows = idandata.live_channels(idan_folder())
        hidden = prefs.load(MINE)['hidden']
        shown = dialog.multiselect('סמנו את הערוצים שיוצגו', [r['name'] for r in rows],
                                   preselect=[i for i, r in enumerate(rows) if r['id'] not in hidden])
        if shown is None:
            return
        if not shown:
            dialog.ok('עריכת ערוצים', 'צריך להשאיר לפחות ערוץ אחד ברשימה.')
            return
        prefs.change(MINE, hidden=[r['id'] for i, r in enumerate(rows) if i not in shown])
        refresh()


def live():
    folder = idan_folder()
    now = time.time()
    items = []
    for row in prefs.arrange(idandata.live_channels(folder, now), prefs.load(MINE)):
        item = xbmcgui.ListItem(row['name'], offscreen=True)
        item.setArt({'thumb': row['logo'], 'icon': row['logo']})
        item.setProperty('IsPlayable', 'true')
        tag = item.getVideoInfoTag()
        tag.setTitle(row['name'])
        current, following = row['now'], row['next']
        if current:
            length = max(1, current['end'] - current['start'])
            item.setProperties({
                'programme': current['name'].strip(),
                'end': clock(current['end']),
                'times': '{} עד {}'.format(clock(current['start']), clock(current['end'])),
                'progress': str(int(100 * (now - current['start']) / length)),
            })
            tag.setPlot((current.get('description') or '').strip())
        if following:
            item.setProperty('next', '{}  {}'.format(clock(following['start']), following['name'].strip()))
        item.addContextMenuItems([(label, 'PlayMedia({})'.format(url)) for label, url in row['variants']] + [
            ('הסרת הערוץ מהרשימה', 'RunPlugin({}?do=hide&id={})'.format(ME, quote_plus(row['id']))),
            ('עריכת ערוצים', 'RunPlugin({}?do=manage)'.format(ME))])
        items.append(('plugin://plugin.video.idanlite/?play=' + quote_plus(row['id']), item, False))
    xbmcplugin.addDirectoryItems(HANDLE, items, len(items))
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def vod():
    tiles = []
    for name, module, mode, url, image in VOD:
        tiles.append((name, IMAGES + image, idandata.IDAN_URL + '?' + urlencode({
            'name': name, 'url': quote_plus(url), 'mode': mode,
            'iconimage': quote_plus(IMAGES + image), 'module': module, 'moredata': ''})))
    tiles.append(('חיפוש', 'DefaultAddonsSearch.png', idandata.IDAN_URL + '?mode=4'))
    # Kodi fills grids from the left, so reverse each row to read right to left.
    ordered = []
    for start in range(0, len(tiles), COLUMNS):
        ordered += reversed(tiles[start:start + COLUMNS])
    for name, image, url in ordered:
        item = xbmcgui.ListItem(name, offscreen=True)
        item.setArt({'thumb': image, 'icon': image})
        xbmcplugin.addDirectoryItem(HANDLE, url, item, True)
    xbmcplugin.endOfDirectory(HANDLE)


ARGS = dict(parse_qsl(sys.argv[2].lstrip('?')))
if 'play' in ARGS:
    play(ARGS['play'])
elif ARGS.get('do') == 'hide':
    hide(ARGS['id'])
elif ARGS.get('do') == 'manage':
    manage()
elif ARGS.get('view') == 'vod':
    vod()
else:
    live()