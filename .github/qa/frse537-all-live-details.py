"""Read all current FRSE live detail pages from the exact accepted data pin."""
from concurrent.futures import ThreadPoolExecutor
import html
import json
from pathlib import Path
import subprocess
import time
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

records = json.loads(Path('data-source/datas/pl-frse/data.json').read_text())
assert len(records) == 53
assert len({row['id'] for row in records}) == 53
assert {row['source'] for row in records} == {'pl-frse'}
routes = json.loads(subprocess.check_output([
    'node', '--input-type=module', '-e',
    "import {slug} from './website/scripts/build.mjs';"
    "let text='';for await(const chunk of process.stdin)text+=chunk;"
    "console.log(JSON.stringify(Object.fromEntries(JSON.parse(text).map("
    "id=>[id,slug(id)]))));"], input=json.dumps([row['id'] for row in records]).encode()))
assert len(set(routes.values())) == 53

def verify(row):
    url = 'https://youthopps.org/opportunity/' + routes[row['id']] + '/'
    request = Request(url + '?frse_all_details=' + str(time.time_ns()), headers={
        'Cache-Control': 'no-cache',
        'User-Agent': 'YouthOppsBot/1.0 (+https://youthopps.org/bot/)'})
    with urlopen(request, timeout=30) as response:
        assert response.status == 200
        assert urlsplit(response.url).hostname == 'youthopps.org'
        page = html.unescape(response.read().decode())
    assert row['title'] in page and row['url'] in page, row['id']
    return {'id': row['id'], 'detail_url': url, 'http_status': 200,
            'title_verified': True, 'original_url_verified': True}

with ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(verify, records))
assert len(results) == 53
assert {row['id'] for row in results} == {row['id'] for row in records}
print(json.dumps({'website_revision':'d6c180f629c3edcf7d16e90ea8d7561cef722d02',
    'data_pin':'72aa2e7aa674e765e2dd1e4a6cb2b6d67aaf9dd2',
    'actual_detail_count': len(results), 'publisher_requests': 0,
    'results':results}, ensure_ascii=False, indent=2))
