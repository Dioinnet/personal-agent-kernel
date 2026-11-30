# -*- coding: utf-8 -*-
"""Fetch HN item (story + top comments) via Algolia. Usage: python tools/fetch_hn.py ID [ID2 ...]"""
import sys, io, json, re, urllib.request, html

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

def clean(t):
    if not t:
        return ''
    t = re.sub(r'<[^>]+>', ' ', t)
    return html.unescape(t).strip()

def walk(c, depth=0, out=None, budget=[0]):
    if out is None:
        out = []
    if budget[0] > 14:
        return out
    txt = clean(c.get('text'))
    if txt and len(txt) > 80:
        out.append(('  ' * depth) + f"[{c.get('author')}] " + txt[:700])
        budget[0] += 1
    for ch in (c.get('children') or [])[:3]:
        walk(ch, depth + 1, out, budget)
    return out

for hid in sys.argv[1:]:
    try:
        d = json.load(urllib.request.urlopen(f'https://hn.algolia.com/api/v1/items/{hid}', timeout=25))
        print('=' * 20, hid, d.get('title'))
        print('url:', d.get('url'), '| points:', d.get('points'), '|', d.get('created_at', '')[:10])
        if d.get('text'):
            print('TEXT:', clean(d['text'])[:1200])
        budget = [0]
        lines = []
        for c in (d.get('children') or [])[:8]:
            walk(c, 0, lines, budget)
        print('\n'.join(lines[:15]))
        print()
    except Exception as e:
        print('=' * 20, hid, 'FAILED:', repr(e))
