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
PAGE = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head><meta charset="utf-8"><title>Idan Lite</title></head>
<body>
<h1>Idan Lite</h1>
<p>הוסיפו את כתובת הדף הזה כמקור ב-Kodi, ואז התקינו ממנו את הקובץ:</p>
<p><a href="{zip}">{zip}</a></p>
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
    if DOCS.exists():
        shutil.rmtree(DOCS)
    listing = []
    for name in ADDONS + (REPO,):
        text, version = manifest(name)
        listing.append(text)
        pack(name, DOCS / 'repo' / name / f'{name}-{version}.zip')
        print(name, version)
        for icon in ('icon.png', 'resources/icon.png', 'resources/fanart.jpg'):
            if (ROOT / name / icon).exists():
                target = DOCS / 'repo' / name / icon
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name / icon, target)
    index = ('<?xml version="1.0" encoding="UTF-8"?>\n<addons>\n' + '\n'.join(listing) + '\n</addons>\n').encode('utf-8')
    (DOCS / 'repo' / 'addons.xml').write_bytes(index)
    (DOCS / 'repo' / 'addons.xml.md5').write_text(hashlib.md5(index).hexdigest())
    installer = f'{REPO}-{version}.zip'
    shutil.copy(DOCS / 'repo' / REPO / installer, DOCS / installer)
    (DOCS / 'index.html').write_text(PAGE.format(zip=installer), encoding='utf-8', newline='\n')
    (DOCS / '.nojekyll').write_text('')


if __name__ == '__main__':
    main()
