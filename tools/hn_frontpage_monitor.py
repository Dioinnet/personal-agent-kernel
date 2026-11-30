# -*- coding: utf-8 -*-
"""
HN 首页监控：抓取首页 -> 保存快照 -> 与上次快照对比 -> 出差异报告。

用法（一键复跑）：
    python tools/hn_frontpage_monitor.py            # 抓取 + 存快照 + 对比上次 + 出报告
    python tools/hn_frontpage_monitor.py --dry-run  # 抓取 + 对比，但不覆盖 latest 基准

数据源（自动回退，快照中记录实际来源）：
    1. https://news.ycombinator.com/ 直接抓 HTML（12s 超时，本机实测常不可达）
    2. Firebase 官方 API topstories（取前 30 的权威排名）
       + Algolia front_page 标签（一次请求取全部标题/分数/评论数），按 objectID 拼接

产物（tools/data/hn_frontpage/）：
    snapshot_<UTC时间戳>.json   历史快照（rank/id/title/url/points/comments）
    latest.json                 最近一次快照（下次对比基准）
    report_<UTC时间戳>.md       差异报告（新增/掉出/排名变化/热度变化）

依赖：仅 python 标准库。适配 Windows GBK 控制台（stdout 包 utf-8）。
"""
import sys, io, os, re, json, gzip, zlib, html, datetime, urllib.request

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'hn_frontpage')
URL = 'https://news.ycombinator.com/'


def http_get(url, timeout):
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0',
        'Accept-Encoding': 'gzip, deflate',
    })
    resp = urllib.request.urlopen(req, timeout=timeout)
    raw = resp.read()
    enc = resp.headers.get('Content-Encoding', '')
    if 'gzip' in enc or raw[:2] == b'\x1f\x8b':
        raw = gzip.decompress(raw)
    elif 'deflate' in enc:
        raw = zlib.decompress(raw, -zlib.MAX_WBITS)
    return raw.decode('utf-8', errors='replace')


def strip_tags(s):
    return html.unescape(re.sub(r'<[^>]+>', '', s)).strip()


def parse_frontpage(page):
    items = []
    marks = list(re.finditer(r"<tr class='athing[^']*' id='(\d+)'", page))
    for i, m in enumerate(marks):
        seg = page[m.start(): marks[i + 1].start() if i + 1 < len(marks) else len(page)]
        item_id = m.group(1)
        rank_m = re.search(r'<span class="rank">(\d+)\.', seg)
        title_m = re.search(r'<span class="titleline"><a href="([^"]*)"[^>]*>(.*?)</a>', seg, re.S)
        if not title_m:
            continue
        url = html.unescape(title_m.group(1))
        if url.startswith('item?id='):
            url = 'https://news.ycombinator.com/' + url
        score_m = re.search(r'<span class="score" id="score_%s">(\d+) point' % item_id, seg)
        cmt_m = re.search(r'>(\d+)(?:&nbsp;|\s)comments?</a>', seg)
        items.append({
            'rank': int(rank_m.group(1)) if rank_m else len(items) + 1,
            'id': item_id,
            'title': strip_tags(title_m.group(2)),
            'url': url,
            'points': int(score_m.group(1)) if score_m else None,
            'comments': int(cmt_m.group(1)) if cmt_m else 0,
        })
    return items


def fetch_via_api():
    """回退：Firebase topstories 定排名 + Algolia front_page 补元数据。"""
    top = json.loads(http_get('https://hacker-news.firebaseio.com/v0/topstories.json', 15))[:30]
    alg = json.loads(http_get(
        'https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30', 15))
    meta = {str(h['objectID']): h for h in alg['hits']}
    items = []
    for rank, sid in enumerate(top, 1):
        h = meta.get(str(sid))
        if h:
            items.append({
                'rank': rank, 'id': str(sid),
                'title': h.get('title') or '',
                'url': h.get('url') or ('https://news.ycombinator.com/item?id=%s' % sid),
                'points': h.get('points'),
                'comments': h.get('num_comments') or 0,
            })
        else:  # Algolia 索引滞后时，单条补抓（最多补 5 条，防超时）
            if sum(1 for it in items if it.get('_patched')) >= 5:
                continue
            try:
                d = json.loads(http_get(
                    'https://hacker-news.firebaseio.com/v0/item/%s.json' % sid, 8))
                items.append({
                    'rank': rank, 'id': str(sid), 'title': d.get('title', ''),
                    'url': d.get('url') or ('https://news.ycombinator.com/item?id=%s' % sid),
                    'points': d.get('score'), 'comments': d.get('descendants') or 0,
                    '_patched': True,
                })
            except Exception:
                pass
    for it in items:
        it.pop('_patched', None)
    return items


def get_items():
    try:
        items = parse_frontpage(http_get(URL, 12))
        if len(items) >= 10:
            return items, 'html'
        print('WARN: HTML 只解析到 %d 条，转 API 回退。' % len(items))
    except Exception as e:
        print('HTML 抓取失败(%s)，转 API 回退。' % type(e).__name__)
    return fetch_via_api(), 'api-fallback(firebase+algolia)'


def diff(old, new):
    o = {it['id']: it for it in old['items']}
    n = {it['id']: it for it in new['items']}
    added = [n[k] for k in n if k not in o]
    removed = [o[k] for k in o if k not in n]
    moved, heated = [], []
    for k in n:
        if k in o:
            dr = o[k]['rank'] - n[k]['rank']  # 正数=上升
            if dr != 0:
                moved.append((n[k], o[k]['rank'], dr))
            if n[k]['points'] is not None and o[k]['points'] is not None:
                dp = n[k]['points'] - o[k]['points']
                if dp != 0:
                    heated.append((n[k], dp))
    moved.sort(key=lambda x: -abs(x[2]))
    heated.sort(key=lambda x: -abs(x[1]))
    return added, removed, moved, heated


def fmt_item(it):
    pts = '%s pts' % it['points'] if it['points'] is not None else '—'
    return '#%d [%s, %s cmts] %s\n    %s\n    https://news.ycombinator.com/item?id=%s' % (
        it['rank'], pts, it['comments'], it['title'], it['url'], it['id'])


def main():
    dry = '--dry-run' in sys.argv
    os.makedirs(BASE, exist_ok=True)
    ts = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')

    items, source = get_items()
    if len(items) < 10:
        print('FAIL: 仅获取 %d 条，疑似结构变化/反爬，本次不写任何文件。' % len(items))
        sys.exit(2)
    snap = {'fetched_at': ts, 'source': source, 'count': len(items), 'items': items}

    latest_path = os.path.join(BASE, 'latest.json')
    old = None
    if os.path.exists(latest_path):
        with open(latest_path, encoding='utf-8') as f:
            old = json.load(f)

    lines = ['# HN 首页变化报告', '',
             '- 本次抓取：%s（%d 条，来源 %s）' % (ts, len(items), source)]
    if old is None:
        lines += ['- 无历史快照，本次作为**基准快照**。下次运行即可看到差异。']
        print('BASELINE: 首次运行，建立基准快照（%d 条，来源 %s）。' % (len(items), source))
    else:
        added, removed, moved, heated = diff(old, snap)
        lines += ['- 上次抓取：%s（来源 %s）' % (old['fetched_at'], old.get('source', '?')),
                  '- 变化：新增 %d / 掉出 %d / 排名变动 %d / 热度变动 %d' % (
                      len(added), len(removed), len(moved), len(heated)), '']
        lines.append('## 新上榜 (%d)' % len(added))
        lines += [fmt_item(it) for it in added] or ['（无）']
        lines.append('\n## 掉出首页 (%d)' % len(removed))
        lines += ['原#%d %s (id=%s)' % (it['rank'], it['title'], it['id']) for it in removed] or ['（无）']
        lines.append('\n## 排名变动（幅度前 10）')
        lines += ['%s#%d→#%d (%+d)  %s' % ('↑' if dr > 0 else '↓', r0, it['rank'], dr, it['title'])
                  for it, r0, dr in moved[:10]] or ['（无）']
        lines.append('\n## 热度变动（幅度前 10）')
        lines += ['%+d pts → %s pts  %s' % (dp, it['points'], it['title'])
                  for it, dp in heated[:10]] or ['（无）']
        print('DIFF vs %s: 新增 %d / 掉出 %d / 排名变动 %d / 热度变动 %d' % (
            old['fetched_at'], len(added), len(removed), len(moved), len(heated)))
        for it in added:
            print('  [NEW] #%d %s' % (it['rank'], it['title']))
        for it in removed:
            print('  [OUT] 原#%d %s' % (it['rank'], it['title']))
        for it, r0, dr in moved[:5]:
            print('  [MOVE] #%d->#%d (%+d) %s' % (r0, it['rank'], dr, it['title']))

    snap_path = os.path.join(BASE, 'snapshot_%s.json' % ts)
    with open(snap_path, 'w', encoding='utf-8') as f:
        json.dump(snap, f, ensure_ascii=False, indent=1)
    report_path = os.path.join(BASE, 'report_%s.md' % ts)
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    if not dry:
        with open(latest_path, 'w', encoding='utf-8') as f:
            json.dump(snap, f, ensure_ascii=False, indent=1)
    print('快照: %s' % snap_path)
    print('报告: %s' % report_path)
    if dry:
        print('(dry-run: 未覆盖 latest.json)')


if __name__ == '__main__':
    main()
