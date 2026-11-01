#!/usr/bin/env python3
"""检索 Freesound 候选或选用已有离线音效，保存来源、许可与实际音频检查。"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import urllib.parse
import urllib.request

from video_audio import external, inspect, run, ROOT

LICENSES = {
    'Creative Commons 0': ('cc0', 'https://creativecommons.org/publicdomain/zero/1.0/'),
    'Attribution': ('by', None),
}
BUNDLED = ROOT / 'vendor/heygen-com/hyperframes/media-use/audio/assets/sfx'


def fetch(url: str, limit: int = 20 * 1024 * 1024) -> bytes:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname not in ('freesound.org', 'cdn.freesound.org'):
        raise ValueError('只接受 Freesound 官方 HTTPS 页面或预览地址')
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 ContentStudioSound/1.0'})
    with urllib.request.urlopen(request, timeout=25) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('响应超过大小上限')
    return data


class SearchParser(HTMLParser):
    """Read the public result attributes; do not infer licences from search filters."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.current = None
        self.in_title = False
        self.div_depth = 0
        self.description_depth = None
        self.result_depth = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'div':
            self.div_depth += 1
            if 'bw-search__result' in values.get('class', '').split():
                self.current = None
                self.result_depth = self.div_depth
            if 'max-h-60px' in values.get('class', ''):
                self.description_depth = self.div_depth
        sid = values.get('data-sound-id')
        if sid and sid.isdigit():
            self.current = {'id': sid, 'title': values.get('data-title', ''),
                'creator': values.get('data-username', ''), 'previewUrl': values.get('data-mp3', ''),
                'duration': float(values.get('data-duration') or 0),
                'downloads': int(values.get('data-num-downloads') or 0), 'license': 'unknown',
                'sourceUrl': f"https://freesound.org/people/{urllib.parse.quote(values.get('data-username', ''))}/sounds/{sid}/",
                'description': values.get('data-description', ''), 'auditioned': False}
            self.rows.append(self.current)
        if self.current is None:
            return
        label = values.get('title', '')
        if label.startswith('License: '):
            self.current['license'] = LICENSES.get(label[9:], ('unknown', None))[0]
        href = values.get('href', '')
        if 'creativecommons.org/' in href and ('/licenses/' in href or '/publicdomain/' in href):
            self.current['licenseUrl'] = href if href.startswith('https:') else 'https:' + href if href.startswith('//') else href.replace('http:', 'https:', 1)
        rating = re.fullmatch(r'Average rating of ([\d.]+)', values.get('aria-label', ''))
        if rating:
            self.current['rating'] = float(rating[1])
        self.in_title = 'bw-rating__count' in values.get('class', '')

    def handle_data(self, data):
        if self.current and self.description_depth is not None:
            self.current['description'] = (self.current['description'] + ' ' + data.strip()).strip()[:1500]
        if self.current and self.in_title:
            votes = re.search(r'\((\d+)\)', data)
            if votes:
                self.current['ratingCount'] = int(votes[1])

    def handle_endtag(self, tag):
        self.in_title = False
        if tag == 'div':
            if self.description_depth == self.div_depth:
                self.description_depth = None
            if self.result_depth == self.div_depth:
                self.current = None
                self.result_depth = None
            self.div_depth = max(0, self.div_depth - 1)


def parse_results(document: str, licenses: set[str], max_duration: float) -> list[dict]:
    parser = SearchParser()
    parser.feed(document)
    rows, seen = [], set()
    for row in parser.rows:
        if row['id'] in seen or row['license'] not in licenses or not 0 < row['duration'] <= max_duration:
            continue
        preview = urllib.parse.urlparse(row['previewUrl'])
        if preview.scheme != 'https' or preview.hostname not in ('cdn.freesound.org', 'freesound.org') or '/previews/' not in preview.path:
            continue
        row['previewUrl'] = row['previewUrl'].replace('-lq.mp3', '-hq.mp3')
        # CC0's version is fixed; BY versions must come from the actual page.
        if row['license'] == 'cc0' and not row.get('licenseUrl'):
            row['licenseUrl'] = LICENSES['Creative Commons 0'][1]
        if not row.get('licenseUrl'):
            continue
        license_url = urllib.parse.urlparse(row['licenseUrl'])
        expected = r'/publicdomain/zero/1\.0/?' if row['license'] == 'cc0' else r'/licenses/by/[\d.]+/?'
        if license_url.scheme != 'https' or license_url.hostname != 'creativecommons.org' or not re.fullmatch(expected, license_url.path):
            continue
        seen.add(row['id'])
        rows.append(row)
    return rows


def search(query: str, output: Path, license_policy: str = 'cc0', limit: int = 5, max_duration: float = 15) -> dict:
    output = external(output)
    if output.exists():
        raise ValueError('候选记录已存在，请使用新文件名')
    license_filter = '"Creative Commons 0"' if license_policy == 'cc0' else '("Creative Commons 0" OR "Attribution")'
    params = urllib.parse.urlencode({'q': query, 'f': 'license:' + license_filter, 's': 'Automatic by relevance'})
    document = fetch('https://freesound.org/search/?' + params).decode('utf-8')
    rows = parse_results(document, {'cc0'} if license_policy == 'cc0' else {'cc0', 'by'}, max_duration)[:limit]
    if not rows:
        raise ValueError('没有取得可核验许可的候选；可能无结果、页面结构变更或需要浏览器访问。可选离线库，不将此状态当作下载成功。')
    result = {'schemaVersion': 1, 'provider': 'freesound-public-search', 'query': query,
              'licensePolicy': license_policy, 'retrievedAt': datetime.now(timezone.utc).isoformat(),
              'order': 'source-relevance', 'results': rows}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return result


def download(results_path: Path, sound_id: str, output: Path) -> dict:
    if not sound_id.isdigit():
        raise ValueError('音效 ID 须为搜索结果中的数字 ID')
    output = external(output)
    if output.exists():
        raise ValueError('下载目录已存在，请使用新目录')
    record = json.loads(results_path.read_text())
    if record.get('provider') != 'freesound-public-search':
        raise ValueError('候选来源不受支持')
    row = next((r for r in record['results'] if r['id'] == sound_id), None)
    if not row or row.get('license') not in ('cc0', 'by') or not row.get('licenseUrl'):
        raise ValueError('候选不存在或缺少许可记录')
    data = fetch(row['previewUrl'])
    output.mkdir(parents=True)
    path = output / f'freesound-{sound_id}-preview.mp3'
    path.write_bytes(data)
    try:
        measurements = inspect(path)
        run(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(path), '-f', 'null', '-'])
    except (ValueError, OSError):
        path.unlink(missing_ok=True)
        raise
    result = {'schemaVersion': 1, **row, 'file': path.name, 'mediaVersion': 'MP3-preview-not-original',
              'measurements': measurements, 'searchQuery': record['query'], 'auditioned': False}
    (output / 'asset.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    (output / 'CREDITS.md').write_text(f"# 声音来源\n\n{row['title']}，作者 {row['creator']}。\n\n来源 {row['sourceUrl']}\n\n许可 {row['licenseUrl']}\n\n保存的是 Freesound MP3 预览文件。\n")
    return result


def local_sound(key: str, output: Path) -> dict:
    manifest = json.loads((BUNDLED / 'manifest.json').read_text())
    if key not in manifest:
        raise ValueError('离线库没有这个名称；先使用 local-list 查看准确名称')
    output = external(output)
    if output.exists():
        raise ValueError('输出目录已存在')
    path = BUNDLED / manifest[key]['file']
    output.mkdir(parents=True)
    target = output / path.name
    shutil.copy2(path, target)
    shutil.copy2(BUNDLED / 'CREDITS.md', output / 'UPSTREAM-CREDITS.md')
    result = {'schemaVersion': 1, 'id': key, 'file': target.name, 'source': 'hyperframes-bundled',
              'sourceFile': str(path.relative_to(ROOT)), 'license': 'Pixabay-Content-License',
              'licenseUrl': 'https://pixabay.com/service/license-summary/',
              'measurements': inspect(target), 'auditioned': False}
    (output / 'asset.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    finder = sub.add_parser('search'); finder.add_argument('query'); finder.add_argument('--output', type=Path, required=True)
    finder.add_argument('--license', choices=('cc0', 'by'), default='cc0'); finder.add_argument('--limit', type=int, choices=range(1, 16), default=5)
    finder.add_argument('--max-duration', type=float, default=15)
    getter = sub.add_parser('get'); getter.add_argument('results', type=Path); getter.add_argument('id'); getter.add_argument('--output-dir', type=Path, required=True)
    sub.add_parser('local-list')
    local = sub.add_parser('get-local'); local.add_argument('key'); local.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'search':
            result = search(args.query, args.output, args.license, args.limit, args.max_duration)
        elif args.command == 'get':
            result = download(args.results, args.id, args.output_dir)
        elif args.command == 'get-local':
            result = local_sound(args.key, args.output_dir)
        else:
            result = json.loads((BUNDLED / 'manifest.json').read_text())
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    raise SystemExit(main())
