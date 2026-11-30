# -*- coding: utf-8 -*-
"""Fetch article text for given URLs. Usage: python tools/fetch_article.py URL [URL2 ...]
Saves raw text to tools/data/articles/<hash>.txt and prints first N chars.
Handles gzip/deflate/br, charset detection, HTML stripping.
"""
import sys, io, re, os, hashlib, urllib.request, gzip, zlib

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
os.makedirs('tools/data/articles', exist_ok=True)

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36',
      'Accept-Encoding': 'gzip, deflate',
      'Accept': 'text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8'}

def strip_html(h):
    h = re.sub(r'(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>', ' ', h)
    h = re.sub(r'(?s)<!--.*?-->', ' ', h)
    h = re.sub(r'(?i)<(p|div|br|li|h[1-6]|tr)[^>]*>', '\n', h)
    h = re.sub(r'<[^>]+>', ' ', h)
    import html as H
    h = H.unescape(h)
    h = re.sub(r'[ \t]+', ' ', h)
    h = re.sub(r'\n\s*\n+', '\n\n', h)
    return h.strip()

def fetch(url):
    req = urllib.request.Request(url, headers=UA)
    r = urllib.request.urlopen(req, timeout=25)
    raw = r.read()
    enc = (r.headers.get('Content-Encoding') or '').lower()
    if 'gzip' in enc or raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    elif 'deflate' in enc:
        try:
            raw = zlib.decompress(raw)
        except zlib.error:
            raw = zlib.decompress(raw, -15)
    ctype = (r.headers.get('Content-Type') or '')
    m = re.search(r'charset=([\w-]+)', ctype)
    charset = m.group(1) if m else None
    if not charset:
        m = re.search(rb'charset=["\']?([\w-]+)', raw[:3000])
        charset = m.group(1).decode() if m else 'utf-8'
    try:
        text = raw.decode(charset, errors='replace')
    except LookupError:
        text = raw.decode('utf-8', errors='replace')
    return text

for url in sys.argv[1:]:
    key = hashlib.md5(url.encode()).hexdigest()[:10]
    path = f'tools/data/articles/{key}.txt'
    try:
        text = fetch(url)
        if re.search(r'(?i)<(html|body|div|p)[ >]', text[:6000]):
            text = strip_html(text)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(url + '\n\n' + text)
        print('=' * 20, url)
        print('saved:', path, 'len:', len(text))
        print(text[:2600])
        print()
    except Exception as e:
        print('=' * 20, url)
        print('FETCH FAILED:', repr(e))
        print()
