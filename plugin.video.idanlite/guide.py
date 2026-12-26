# -*- coding: utf-8 -*-
"""TV guide drawn right to left: channels on the right, later programmes further left.

Kodi's own guide grid only runs left to right. This one uses the same channels, in the same
order, as the home screen, and needs no PVR add-on.
"""
import os
import time

import xbmc
import xbmcaddon
import xbmcgui

DAYS = ('יום שני', 'יום שלישי', 'יום רביעי', 'יום חמישי', 'יום שישי', 'שבת', 'יום ראשון')
LEFT, RIGHT, TOP = 64, 1530, 212      # the programme area, in 1920x1080 pixels
ROW, ROWS = 80, 8
SPAN = 150 * 60                       # seconds shown at once
STEP = 30 * 60
DAY = 24 * 3600
HOLDER, DATE, TITLE, TIMES, PLOT = 100, 20, 21, 22, 23
NOW, NEXT_DAY, LAST_DAY, CLOSE = 201, 202, 203, 204
MOVE_LEFT, MOVE_RIGHT, UP, DOWN, PAGE_UP, PAGE_DOWN = 1, 2, 3, 4, 5, 6
WHEEL_UP, WHEEL_DOWN = 104, 105
BACK = (9, 10, 92)
RIGHT_MIDDLE = 0x1 | 0x4              # align right, centre vertically
# Width in pixels of each letter in the skin's font27, to know how much of a title fits.
WIDTHS = {letter: width for width, letters in {
    5: "'",
    6: 'ijl',
    7: '|וין',
    8: ' !,./:;I[\\]ft',
    9: '()-`r{}ז',
    10: '"׳',
    11: '*גנ',
    13: '^',
    14: 'Jcksvxyzךכלץר',
    15: '#$0123456789?L_abdeghnopquדצ–',
    16: '+<=>~בעפק״',
    17: 'FTZאהף',
    18: '&ABEKPSVXYחטםס',
    19: 'מת',
    20: 'CDHNRUwש',
    21: 'GOQ',
    22: 'Mm',
    24: '%',
    25: 'W',
    27: '@…',
}.items() for letter in letters}


def clock(stamp):
    return time.strftime('%H:%M', time.localtime(stamp))


def day_name(stamp):
    day = time.localtime(stamp)
    return '{}, {}.{}'.format(DAYS[day.tm_wday], day.tm_mday, day.tm_mon)


def fill(programmes, start, end):
    """Programmes between start and end, with every gap filled by an entry that has no name."""
    cells, at = [], start
    for show in programmes:
        if show['end'] <= at:
            continue
        if show['start'] >= end:
            break
        if show['start'] > at:
            cells.append({'start': at, 'end': show['start'], 'name': '', 'description': ''})
        cells.append(show)
        at = show['end']
    if at < end:
        cells.append({'start': at, 'end': end, 'name': '', 'description': ''})
    return cells


def shorten(text, width):
    """Kodi drops the beginning of long right-aligned text, so cut the end instead."""
    room = width - 32
    if sum(WIDTHS.get(letter, 24) for letter in text) <= room:
        return text
    room -= WIDTHS['…']
    for count, letter in enumerate(text):
        room -= WIDTHS.get(letter, 24)
        if room < 0:
            return text[:count].rstrip(' -.,:') + '…' if count > 1 else ''
    return text


class Guide(xbmcgui.WindowXMLDialog):
    channels, guide, media, play = (), {}, '', None
    cells = {}

    def onInit(self):
        self.row = self.first = 0       # chosen channel, and the one at the top
        self.drawn, self.cells = [], {}
        self.go_to_now()

    def go_to_now(self):
        self.at = time.time()           # the moment the cursor is on
        self.start = self.at - self.at % STEP
        self.draw()

    def programmes(self, row):
        return self.guide.get(self.channels[row]['tvg']) or []

    def picture(self, name):
        return os.path.join(self.media, name + '.png')

    def x(self, stamp):
        return int(RIGHT - (stamp - self.start) * (RIGHT - LEFT) / SPAN)

    def draw(self):
        now, end = time.time(), self.start + SPAN
        self.first = min(max(self.first, self.row - ROWS + 1), self.row)
        self.setFocusId(HOLDER)         # something must hold the focus while the grid is replaced
        if self.drawn:
            self.removeControls(self.drawn)
        labels, buttons, details = [], [], []
        for stamp in range(int(self.start), int(end), STEP):
            right = self.x(stamp)
            labels.append(xbmcgui.ControlLabel(right - 200, TOP - 46, 200, 40, clock(stamp), 'font27', '0xFFA9B2C0', alignment=RIGHT_MIDDLE))
        for line, row in enumerate(range(self.first, min(self.first + ROWS, len(self.channels)))):
            channel, top = self.channels[row], TOP + line * ROW
            labels.append(xbmcgui.ControlImage(1746, top, 110, ROW - 6, self.picture('cell')))
            labels.append(xbmcgui.ControlImage(1754, top + 6, 94, ROW - 18, channel['logo'], 2))
            labels.append(xbmcgui.ControlLabel(1540, top, 194, ROW - 6, shorten(channel['name'], 226), 'font27', '0xFFFFFFFF', alignment=RIGHT_MIDDLE))
            for show in fill(self.programmes(row), self.start, end):
                left, right = self.x(min(show['end'], end)), self.x(max(show['start'], self.start))
                if right - left < 8:
                    continue
                on_air = show['start'] <= now < show['end']
                name = (show['name'] or '').strip() or 'אין מידע'
                buttons.append(xbmcgui.ControlButton(
                    left + 4, top, right - left - 4, ROW - 6, shorten(name, right - left),
                    self.picture('focus'), self.picture('now' if on_air else 'cell'),
                    textOffsetX=14, alignment=RIGHT_MIDDLE, font='font27',
                    textColor='0xFFFFFFFF' if on_air else '0xFFA9B2C0', focusedColor='0xFFFFFFFF'))
                details.append((row, show))
        marker = []
        if self.start <= now < end:
            height = ROW * min(ROWS, len(self.channels)) - 6
            marker = [xbmcgui.ControlImage(self.x(now), TOP, 3, height, self.picture('focus'))]
        self.drawn = labels + buttons + marker
        self.addControls(self.drawn)
        self.cells = {button.getId(): detail for button, detail in zip(buttons, details)}
        self.buttons = list(zip(buttons, details))
        self.getControl(DATE).setLabel(day_name(self.start))
        self.focus()

    def focus(self):
        """Put the cursor on the programme at the chosen channel and time."""
        for button, (row, show) in self.buttons:
            if row == self.row and show['end'] > self.at:
                self.setFocus(button)
                self.describe(row, show)
                return

    def describe(self, row, show):
        self.getControl(TITLE).setLabel((show['name'] or '').strip() or 'אין מידע')
        self.getControl(TIMES).setLabel('{}   {} עד {}'.format(self.channels[row]['name'], clock(show['start']), clock(show['end'])))
        self.getControl(PLOT).setText((show['description'] or '').strip())

    def onFocus(self, control):
        if control in self.cells:       # also when the mouse moves over a programme
            row, show = self.cells[control]
            if row != self.row or not show['start'] <= self.at < show['end']:
                self.row, self.at = row, max(show['start'], self.start)
            self.describe(row, show)

    def move_time(self, seconds):
        earliest = time.time() - time.time() % STEP
        latest = max([p[-1]['end'] for p in self.guide.values() if p] or [earliest])
        start = max(earliest, min(self.start + seconds, latest - latest % STEP - STEP))
        if start == self.start:
            return False
        self.at += start - self.start
        self.start = start
        return True

    def move_row(self, rows):
        row = max(0, min(len(self.channels) - 1, self.row + rows))
        if row == self.row:
            return
        self.row = row
        if self.first <= row < self.first + ROWS:
            self.focus()
        else:
            self.draw()

    def onAction(self, action):
        key, focused = action.getId(), self.getFocusId()
        if key in BACK:
            self.close()
            return
        if focused in (NOW, NEXT_DAY, LAST_DAY, CLOSE):
            if key == DOWN:
                self.focus()
            return
        if key == UP and self.row == 0:
            self.setFocusId(NOW)
        elif key in (UP, DOWN):
            self.move_row(-1 if key == UP else 1)
        elif key in (PAGE_UP, WHEEL_UP, PAGE_DOWN, WHEEL_DOWN):
            self.move_row(-ROWS if key in (PAGE_UP, WHEEL_UP) else ROWS)
        elif key in (MOVE_LEFT, MOVE_RIGHT) and focused in self.cells:
            show = self.cells[focused][1]
            if key == MOVE_LEFT:        # later
                if show['end'] < self.start + SPAN:
                    self.at = show['end']
                    self.focus()
                elif self.move_time(2 * STEP):
                    self.at = max(self.start, min(show['end'], self.start + SPAN - 1))
                    self.draw()
            elif show['start'] > self.start:
                self.at = show['start'] - 1
                self.focus()
            elif self.move_time(-2 * STEP):
                self.at = max(self.start, show['start'] - 1)
                self.draw()

    def onClick(self, control):
        if control == NOW:
            self.go_to_now()
        elif control in (NEXT_DAY, LAST_DAY):
            if self.move_time(DAY if control == NEXT_DAY else -DAY):
                self.draw()
                self.setFocusId(control)
        elif control == CLOSE:
            self.close()
        elif control in self.cells:
            row, show = self.cells[control]
            if show['start'] > time.time() and not xbmcgui.Dialog().yesno(
                    self.channels[row]['name'], 'התוכנית תתחיל ב-{}.[CR]לעבור לערוץ עכשיו?'.format(clock(show['start'])),
                    nolabel='לא', yeslabel='כן'):
                return
            self.play = self.channels[row]['id']
            self.close()


def show(channels, programmes):
    """Open the guide; plays the channel the viewer picks."""
    if not channels:
        xbmcgui.Dialog().notification('לוח שידורים', 'רשימת הערוצים עדיין נטענת', xbmcgui.NOTIFICATION_INFO, 4000, False)
        return
    path = xbmcaddon.Addon('plugin.video.idanlite').getAddonInfo('path')
    window = Guide('idanlite-guide.xml', path, 'Default', '1080i')
    window.channels, window.guide = channels, programmes
    window.media = os.path.join(path, 'resources', 'media')
    window.doModal()
    if window.play:
        monitor = xbmc.Monitor()
        for _ in range(50):             # two "busy" windows at once make Kodi quit
            if not xbmc.getCondVisibility('Window.IsActive(busydialog) | Window.IsActive(busydialognocancel)'):
                break
            monitor.waitForAbort(0.1)
        xbmc.executebuiltin('PlayMedia(plugin://plugin.video.idanlite/?play={})'.format(window.play))
