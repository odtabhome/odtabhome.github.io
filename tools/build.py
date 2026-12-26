"""Builds docs/, the web page Kodi installs and updates from. Run: python tools/build.py

Raise the version in an add-on's addon.xml before building, or Kodi will not see an update.
"""
import hashlib
import pathlib
import re
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
ADDONS = ('plugin.video.idanlite', 'skin.idanlite')
REPO = 'repository.idanlite'
KEEP = 3   # versions of each add-on to leave online
PAGE = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<title>Idan Lite</title>
<style>body{background:#0e1116;color:#fff;font:20px/1.7 Arial,sans-serif;max-width:720px;margin:40px auto;padding:0 20px}a{color:#6f9bff}bdi{color:#a9b2c0}</style>
</head>
<body>
<h1>Idan Lite</h1>
<p>ערוצים בשידור חי, VOD ולוח שידורים בעברית, ל-Kodi 21.</p>
<ol>
<li>הגדרות &larr; מערכת &larr; הרחבות: להפעיל <b>מקורות לא ידועים</b> <bdi>(Settings &gt; System &gt; Add-ons &gt; Unknown sources)</bdi></li>
<li>הגדרות &larr; מנהל הקבצים &larr; הוספת מקור: <b dir="ltr">https://odtabhome.github.io</b> <bdi>(File manager &gt; Add source)</bdi></li>
<li>הגדרות &larr; הרחבות &larr; התקנה מקובץ ZIP: לבחור את המקור ואז את הקובץ שלמטה <bdi>(Add-ons &gt; Install from zip file)</bdi></li>
<li>לענות <b>כן</b> <bdi>(Yes)</bdi> כש-Kodi מציע להתקין את Idan Lite, ולחכות להודעה שההתקנה הסתיימה</li>
</ol>
<p><a href="idanlite.zip">idanlite.zip</a></p>
</body>
</html>
"""


def pack(name, target):
    """Zip one add-on folder. Fixed dates, so unchanged add-ons give identical files."""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, 'w') as archive:
        for path in sorted((ROOT / name).rglob('*')):
            if path.is_file() and '__pycache__' not in path.parts:
                info = zipfile.ZipInfo(path.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0))
                info.external_attr = 0o644 << 16
                archive.writestr(info, path.read_bytes(), zipfile.ZIP_DEFLATED)


def manifest(name):
    text = (ROOT / name / 'addon.xml').read_text(encoding='utf-8')
    return re.sub(r'<\?xml.*?\?>\s*', '', text).strip(), re.search(r'<addon[^>]*\sversion="([^"]+)"', text).group(1)


def main():
    listing = []
    for name in ADDONS + (REPO,):
        text, version = manifest(name)
        listing.append(text)
        pack(name, DOCS / 'repo' / name / f'{name}-{version}.zip')
        # A device may still have yesterday's list, which points at the previous files.
        zips = sorted((DOCS / 'repo' / name).glob('*.zip'), key=lambda z: [int(n) for n in re.findall(r'\d+', z.stem)])
        for old in zips[:-KEEP]:
            old.unlink()
        print(name, version, 'online:', len(zips[-KEEP:]))
        for icon in ('icon.png', 'resources/icon.png', 'resources/fanart.jpg'):
            if (ROOT / name / icon).exists():
                target = DOCS / 'repo' / name / icon
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name / icon, target)
    index = ('<?xml version="1.0" encoding="UTF-8"?>\n<addons>\n' + '\n'.join(listing) + '\n</addons>\n').encode('utf-8')
    (DOCS / 'repo' / 'addons.xml').write_bytes(index)
    (DOCS / 'repo' / 'addons.xml.md5').write_text(hashlib.md5(index).hexdigest())
    shutil.copy(DOCS / 'repo' / REPO / f'{REPO}-{version}.zip', DOCS / 'idanlite.zip')
    (DOCS / 'index.html').write_text(PAGE, encoding='utf-8', newline='\n')
    (DOCS / '.nojekyll').write_text('')


if __name__ == '__main__':
    main()
