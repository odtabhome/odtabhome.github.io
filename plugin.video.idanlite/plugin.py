# -*- coding: utf-8 -*-
import json
import sys
import time
from urllib.parse import parse_qsl, quote_plus, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

import idandata
import prefs
import ready

# guide, picker and upkeep are only loaded where they are needed: on a TV that shortens the wait for a channel.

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


def address(channel_id):
    """The channel's address from the service, which has Idan Plus loaded and often found it already."""
    found, end = ready.known(channel_id), time.time() + 10
    if found is None and not xbmcgui.Window(10000).getProperty(ready.STUCK):
        rpc = {'jsonrpc': '2.0', 'id': 1, 'method': 'JSONRPC.NotifyAll',
               'params': {'sender': 'idanlite', 'message': 'find', 'data': channel_id}}
        xbmc.executeJSONRPC(json.dumps(rpc))
        while found is None and time.time() < end:
            xbmc.sleep(50)
            found = ready.known(channel_id)
        if found is None:
            xbmcgui.Window(10000).setProperty(ready.STUCK, '1')
    return found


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
    found = None if retry or number else address(channel_id)
    home.setProperty('idanlite.attempt', json.dumps({
        'id': channel_id, 'name': name, 'number': number, 'count': len(urls), 'retry': retry, 'time': time.time(),
        'ready': bool(found)}))
    item = xbmcgui.ListItem(name, path=found['path'] if found else urls[number], offscreen=True)
    if found:
        item.getVideoInfoTag().setTitle(name)
        item.setProperties(found['settings'])
        if '.m3u8' in found['path']:
            item.setMimeType('application/vnd.apple.mpegurl')
            item.setContentLookup(False)   # one request less
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


def refresh():
    xbmcgui.Window(10000).setProperty('idanlite.tick', str(time.time()))


def hide(channel_id):
    prefs.change(MINE, hidden=prefs.load(MINE)['hidden'] + [channel_id])
    refresh()
    xbmcgui.Dialog().notification('הערוץ הוסר', 'אפשר להחזיר אותו דרך "עריכת ערוצים"', xbmcgui.NOTIFICATION_INFO, 4000, False)


def manage_live():
    import picker
    hidden = picker.choose(idandata.live_channels(idan_folder()), prefs.load(MINE)['hidden'])
    if hidden is not None:
        prefs.change(MINE, hidden=hidden)
        refresh()


def order():
    recent = prefs.load(MINE)['order'] == 'recent'
    choice = xbmcgui.Dialog().select('סדר הרשימה', ['נצפו לאחרונה', 'לפי מספר ערוץ'], preselect=0 if recent else 1)
    if choice >= 0:
        prefs.change(MINE, order=('recent', 'number')[choice])
        refresh()


def manage():
    choice = xbmcgui.Dialog().select('עריכת ערוצים', ['בחירת ערוצי השידור החי', 'בחירת ערוצי VOD', 'סדר הרשימה'])
    if choice >= 0:
        (manage_live, manage_vod, order)[choice]()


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


def guide_rows():
    """What is on each channel now, next and after that. Choosing one plays it."""
    folder = idan_folder()
    guide_data = idandata.load(folder, 'epg.json')
    now = time.time()
    for row in prefs.arrange(idandata.live_channels(folder, now), prefs.load(MINE)):
        coming = [p for p in guide_data.get(row['tvg'], []) if p['end'] > now and p['name'].strip()][:3]
        if not coming or coming[0]['start'] > now:   # nothing known for this moment
            coming = [None] + coming[:2]
        item = xbmcgui.ListItem(row['name'], offscreen=True)
        item.setArt({'thumb': row['logo'], 'icon': row['logo']})
        item.setProperty('IsPlayable', 'true')
        item.getVideoInfoTag().setTitle(row['name'])
        item.addContextMenuItems([('לוח השידורים המלא', 'RunPlugin({}?do=guide)'.format(ME))])
        for place, show in zip(('now', 'next', 'later'), coming):
            item.setProperty(place, show['name'].strip() if show else 'אין מידע')
            if show:
                item.setProperty(place + '_time', '{} - {}'.format(clock(show['start']), clock(show['end'])))
        if coming[0]:
            length = max(1, coming[0]['end'] - coming[0]['start'])
            item.setProperty('progress', str(int(100 * (now - coming[0]['start']) / length)))
        xbmcplugin.addDirectoryItem(HANDLE, ME + '?play=' + quote_plus(row['id']), item, False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def vod_rows():
    return [{'id': '{}:{}'.format(module, mode), 'name': name, 'logo': IMAGES + image, 'url': idandata.IDAN_URL + '?' + urlencode({
        'name': name, 'url': quote_plus(url), 'mode': mode,
        'iconimage': quote_plus(IMAGES + image), 'module': module, 'moredata': ''})} for name, module, mode, url, image in VOD]


def vod():
    hidden = prefs.load(MINE)['hidden_vod']
    tiles = [row for row in vod_rows() if row['id'] not in hidden]
    tiles.append({'id': '', 'name': 'חיפוש', 'logo': 'DefaultAddonsSearch.png', 'url': idandata.IDAN_URL + '?mode=4'})
    # Kodi fills grids from the left, so reverse each row to read right to left. A short last row
    # starts with empty tiles; "skip" is the first real tile's position, where the skin moves the focus.
    for start in range(0, len(tiles), COLUMNS):
        row = tiles[start:start + COLUMNS]
        empty = COLUMNS - len(row)
        for number in range(empty):
            item = xbmcgui.ListItem('', offscreen=True)
            item.setProperty('skip', str(start + empty))
            xbmcplugin.addDirectoryItem(HANDLE, ME + '?do=nothing&n={}'.format(number), item, False)
        for tile in reversed(row):
            item = xbmcgui.ListItem(tile['name'], offscreen=True)
            item.setArt({'thumb': tile['logo'], 'icon': tile['logo']})
            menu = [('עריכת ערוצי VOD', 'RunPlugin({}?do=manage_vod)'.format(ME))]
            if tile['id']:
                menu.insert(0, ('הסרת הערוץ מהרשימה', 'RunPlugin({}?do=hide_vod&id={})'.format(ME, quote_plus(tile['id']))))
            item.addContextMenuItems(menu)
            xbmcplugin.addDirectoryItem(HANDLE, tile['url'], item, True)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def refresh_vod():
    xbmcgui.Window(10000).setProperty('idanlite.vodtick', str(time.time()))


def hide_vod(channel_id):
    prefs.change(MINE, hidden_vod=prefs.load(MINE)['hidden_vod'] + [channel_id])
    refresh_vod()
    xbmcgui.Dialog().notification('הערוץ הוסר', 'אפשר להחזיר אותו דרך "עריכת ערוצים"', xbmcgui.NOTIFICATION_INFO, 4000, False)


def manage_vod():
    import picker
    hidden = picker.choose(vod_rows(), prefs.load(MINE)['hidden_vod'], 'בחירת ערוצי VOD')
    if hidden is not None:
        prefs.change(MINE, hidden_vod=hidden)
        refresh_vod()


ARGS = dict(parse_qsl(sys.argv[2].lstrip('?')))
if 'play' in ARGS:
    play(ARGS['play'])
elif ARGS.get('do') == 'hide':
    hide(ARGS['id'])
elif ARGS.get('do') == 'manage':
    manage()
elif ARGS.get('do') == 'hide_vod':
    hide_vod(ARGS['id'])
elif ARGS.get('do') == 'manage_vod':
    manage_vod()
elif ARGS.get('do') == 'manage_live':
    manage_live()
elif ARGS.get('do') == 'order':
    order()
elif ARGS.get('do') == 'repair':
    import upkeep
    upkeep.repair()
elif ARGS.get('do') == 'update':
    import upkeep
    upkeep.check_updates()
elif ARGS.get('do') == 'guide':
    import guide
    guide.show(prefs.arrange(idandata.live_channels(idan_folder()), prefs.load(MINE)), idandata.load(idan_folder(), 'epg.json'))
elif ARGS.get('do') == 'nothing':
    pass
elif ARGS.get('view') == 'guide':
    guide_rows()
elif ARGS.get('view') == 'vod':
    vod()
else:
    live()
