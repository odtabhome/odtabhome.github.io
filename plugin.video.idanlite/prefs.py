# -*- coding: utf-8 -*-
"""The viewer's own channel choices: hidden channels, list order, and when each was last watched."""
import json
import os
import time

FILE = 'channels.json'


def load(folder):
    data = {}
    try:
        with open(os.path.join(folder, FILE), encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        pass
    return {'hidden': data.get('hidden', []), 'hidden_vod': data.get('hidden_vod', []), 'order': data.get('order', 'recent'), 'recent': data.get('recent', {})}


def change(folder, **values):
    data = load(folder)
    data.update(values)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, FILE)
    with open(path + '.new', 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + '.new', path)


def watched(folder, channel_id):
    change(folder, recent=dict(load(folder)['recent'], **{channel_id: int(time.time())}))


def arrange(rows, choices):
    """Drop hidden channels; recently watched first, the rest in their usual order."""
    rows = [r for r in rows if r['id'] not in choices['hidden']]
    if choices['order'] == 'recent':
        rows.sort(key=lambda r: -choices['recent'].get(r['id'], 0))
    return rows
