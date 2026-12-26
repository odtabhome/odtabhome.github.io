# -*- coding: utf-8 -*-
"""Tells the skin which VOD page is open. Kodi itself only knows the add-on's name."""
import re
from urllib.parse import parse_qsl

import xbmc
import xbmcgui

from guide import shorten

IDAN = 'plugin://plugin.video.idanplus/'
TAGS = re.compile(r'\[/?(?:B|I|CR|LIGHT|COLOR|UPPERCASE|LOWERCASE|CAPITALIZE)\b[^\]]*\]', re.IGNORECASE)
WIDTH = 700   # the title's room, measured in the guide's smaller letters


def name_of(path):
    values = dict(parse_qsl(path.partition('?')[2]))
    name = ' '.join(TAGS.sub('', values.get('name', '')).replace('|||', '?').split())
    return name or ('חיפוש' if values.get('mode') == '4' else 'עידן+ פלוס')


class Trail:
    def __init__(self):
        self.home = xbmcgui.Window(10000)
        self.pages, self.path = [], None

    def follow(self):
        """Called several times a second, so it does nothing until the page changes."""
        if xbmc.getCondVisibility('Window.IsActive(home)'):
            self.pages, self.path = [], None
            return
        if not xbmc.getCondVisibility('Window.IsActive(videos)'):
            return
        path = xbmc.getInfoLabel('Container.FolderPath')
        if path == self.path or not path.startswith(IDAN):
            return
        self.path = path
        known = [page for page, _ in self.pages]
        if path in known:                       # went back
            self.pages = self.pages[:known.index(path) + 1]
        else:
            self.pages.append((path, name_of(path)))
        title = self.pages[-1][1]
        if len(self.pages) > 1 and self.pages[-2][1] not in title:
            title = '{} / {}'.format(self.pages[-2][1], title)
        self.home.setProperty('idanlite.title', shorten(title, WIDTH))
        self.home.setProperty('idanlite.titlepath', path)
