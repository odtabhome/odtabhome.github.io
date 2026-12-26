# Idan Lite

A light, Hebrew, right-to-left Kodi 21 skin for the Idan Plus add-on (live channels and VOD).

- `skin.idanlite`: the skin, based on Estuary
- `plugin.video.idanlite`: a helper that supplies channels, TV guide data and playback

## Features
- Opens on live channels with the current programme, progress and what is next
- Switches to a channel's backup streams automatically when one fails
- Choose which channels appear. Only removed channels are saved, so new Idan Plus channels show up by themselves
- Recently watched channels first (can be changed to channel number order)

## Install
On any device with Kodi 21:
1. Settings > System > Add-ons: turn on **Unknown sources**.
2. Settings > File manager > Add source: `https://odtabhome.github.io/kodi-skin-idanlite/`
3. Settings > Add-ons > Install from zip file: pick that source, then `repository.idanlite-1.0.0.zip`.
4. Answer **Yes** when Kodi offers Idan Lite. It brings Idan Plus and the Hebrew language pack, then switches the language and skin.

Updates arrive through Kodi by themselves.

## Releasing a change
Raise the version in the changed `addon.xml`, run `python tools/build.py`, commit and push. GitHub Pages serves `docs/`.

## Licences
The skin is based on Estuary by phil65 and Ichabod Fletchman (Team Kodi): CC BY-SA 4.0 and GPL 2.0, see `skin.idanlite/LICENSE.txt`.
The helper is GPL-2.0-only. Liberation Sans is under the SIL Open Font License, see `skin.idanlite/fonts/liberation_license.txt`.
Not affiliated with Idan Plus or Team Kodi.
