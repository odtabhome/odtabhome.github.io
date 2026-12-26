# Lite Kodi skin for Idan Plus

A minimal skin that turns Kodi into a TV app for one add-on: `plugin.video.idanplus`
(Fishenzon repo). Scope: live channels and VOD.

Target: Kodi 21 Omega (`xbmc.gui` 5.17.0). Add-on version reviewed: 4.0.6 (source read, not run).

## What the add-on gives us

| Section | Path (`plugin://plugin.video.idanplus/...`) |
|---|---|
| Live TV | `?mode=1` |
| VOD providers | `?mode=2` |
| Continue watching | `?mode=27` |
| Favourites | `?mode=10` |
| Search | `?mode=4` |

- 48 TV entries, including backup and hearing-impaired versions of the same channel.
- 11 VOD entries: Kan, Keshet, Reshet, 14, Kan kids, Kan archive, 24, i24news, 9, Sport 5, Sport 1.

### Constraints found in the source
- Channel name, current programme and time arrive as ONE label, with colours baked in.
  The skin cannot cleanly split them. The colours are changeable in add-on settings.
- The plot holds: current programme, description, then the next programme.
- No start/end data on list items, so no progress bar from the add-on alone.
- Fanart is just the logo or thumbnail again, so full-screen artwork would look bad.
- Logos are a mix of JPG and PNG, so they need a uniform tile behind them.
- Most lists declare content type `episodes`; some Reshet lists use `tvshows`.
- The add-on has its own pop-ups (resume, chooser, up next) with their own layouts.

## Concept
- Right-to-left, Hebrew first. Dark flat background, one accent colour, no fanart.
- Opens directly on live channels.

    +--------------------------------------------------------------+
    |  21:04                  search | favourites | continue | VOD | LIVE |
    |--------------------------------------------------------------|
    |                              |  channel + programme   [logo] |
    |  NOW: programme              |  channel + programme   [logo] |
    |  description                 | >channel + programme   [logo]<|
    |                              |  channel + programme   [logo] |
    |  NEXT: 22:00 programme       |  channel + programme   [logo] |
    +--------------------------------------------------------------+

- VOD: provider tiles, then one shared list view for series and episodes.
- During playback: simple controls, plus a channel list overlay for quick switching.

## Out of scope (proposed)
Radio, podcasts, music, movie/TV library, weather, games, pictures, skin colour options.

## Must keep
Settings, add-on manager, keyboard, dialogs and context menu, plus a way back to Estuary.

## Build approach
Trim Estuary instead of starting from zero: new home, one list view, one tile view and
new player controls; simplified versions of the required system windows.
Estuary licence: CC BY-SA 4.0 and GPL 2.0; check obligations before publishing.

## To prove first
1. Add-on list loads inside the home window and plays on select.
2. Channel overlay can switch channels during playback.
3. Hebrew text and right-to-left layout render properly.

## Open questions
1. Device and remote?
2. Hide backup / hearing-impaired channels? (needs an add-on setting change or a small helper)
3. Include radio?
4. Personal or published?
5. Name?
