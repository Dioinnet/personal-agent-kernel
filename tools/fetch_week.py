# -*- coding: utf-8 -*-
"""Fetch HN top stories for a date range via Algolia API, save JSON + print filtered list.
Usage: python tools/fetch_week.py START END [min_points]
Dates: YYYY-MM-DD (END exclusive)
"""
import sys, json, datetime, urllib.request, urllib.parse, io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

start, end = sys.argv[1], sys.argv[2]
minpts = int(sys.argv[3]) if len(sys.argv) > 3 else 100

def ts(d):
    y, m, dd = map(int, d.split('-'))
    return int(datetime.datetime(y, m, dd, tzinfo=datetime.timezone.utc).timestamp())

allhits = []
for page in range(6):
    q = urllib.parse.urlencode({
        'tags': 'story',
        'numericFilters': f'created_at_i>{ts(start)},created_at_i<{ts(end)},points>{minpts}',
        'hitsPerPage': 1000, 'page': page})
    url = 'https://hn.algolia.com/api/v1/search_by_date?' + q
    d = json.load(urllib.request.urlopen(url, timeout=30))
    allhits += d['hits']
    if page + 1 >= d['nbPages']:
        break

out = f'tools/data/hn_{start}_{end}.json'
import os
os.makedirs('tools/data', exist_ok=True)
with open(out, 'w', encoding='utf-8') as f:
    json.dump(allhits, f, ensure_ascii=False)

KW = ['ai', 'llm', 'gpt', 'claude', 'gemini', 'openai', 'anthropic', 'deepmind', 'deepseek',
      'mistral', 'llama', 'grok', 'xai', 'nvidia', 'amd', 'tpu', 'chip', 'gpu', 'hbm', 'tsmc',
      'agent', 'model', 'neural', 'transformer', 'diffusion', 'robot', 'cuda', 'inference',
      'training', 'copilot', 'chatbot', 'qwen', 'kimi', 'moonshot', 'hugging', 'ollama',
      'regulation', 'eu ', 'export', 'tariff', 'datacenter', 'data center', 'stargate',
      'microsoft', 'meta', 'apple', 'amazon', 'aws', 'azure', 'cerebras', 'groq', 'intel',
      'samsung', 'sk hynix', 'micron', 'asml', 'quantum', 'sora', 'veo', 'midjourney',
      'perplexity', 'cursor', 'windsurf', 'devin', 'mcp', 'rag', 'fine-tun', 'benchmark',
      'open-source', 'open source', 'weights', 'alignment', 'safety', 'superintelligen',
      'compute', 'scaling', 'context window', 'multimodal', 'embedding', 'token']

def relevant(t):
    tl = ' ' + t.lower() + ' '
    return any(k in tl for k in KW)

print(f'total={len(allhits)} saved={out}')
for h in sorted(allhits, key=lambda x: -x['points']):
    if relevant(h['title']):
        print(h['created_at'][:10], h['points'], h['objectID'], '|', h['title'][:120], '|', (h.get('url') or '')[:90])
