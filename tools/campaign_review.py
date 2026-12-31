"""从本机 CSV 生成截至指定时点的中文复盘清单。只读汇总数，输出 Markdown。"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

HEADER = 'work,channel,version,published_at,cutoff,traffic,metric,count,cohort,arrived_sessions,completed_sessions'
TRAFFIC = {'organic': '自然发布', 'paid': '付费投放', 'mixed': '混合流量', 'unknown': '流量来源未知'}
CHECKS = (
    (1, '24h', '复测入口，核对观众有没有误解演示。'),
    (7, '7d', '核对可归因的试用，复测卡住的步骤。'),
    (28, '28d', '核对近期搜索来访，决定继续、补拍或暂停。'),
)


@dataclass
class Snapshot:
    metric: str
    count: int | None
    cohort: str
    arrived: int | None
    completed: int | None


@dataclass
class Release:
    version: str
    published: datetime | None
    traffic: str
    metric: str = ''
    cohort: str = ''
    snapshots: dict[datetime, Snapshot] = field(default_factory=dict)
    has_placeholder: bool = False


def require(condition, message):
    if not condition:
        raise ValueError(message)


def timestamp(value: str, name: str) -> datetime:
    pattern = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2})?(Z|[+-]((0\d|1[0-3]):[0-5]\d|14:00))'
    error = f'{name} 须为有效时间，带时区，例如 2027-01-02T10:00+08:00'
    require(re.fullmatch(pattern, value) and not value.endswith('-00:00'), error)
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))  # noqa: FURB162 - Python 3.10 需要转换 Z
    except ValueError:
        raise ValueError(error) from None


def number(value: str, name: str) -> int | None:
    if not value:
        return None
    require(re.fullmatch('[0-9]+', value), f'{name} 须为非负整数或留空')
    return int(value)


def add_row(releases, cohorts, row):
    require(len(row) == len(HEADER.split(',')), '列数与表头不符，请保留空列')
    work, channel, version, published, cutoff, traffic, metric, count, cohort, arrived, completed = row
    require(work and channel, '缺少 work 或 channel')
    for label in (work, channel, version, metric, cohort):
        require(not label or re.fullmatch(r'\w[\w .-]{0,79}', label), '标识只用字母、汉字、数字、空格、点、减号和下划线')
    if published:
        require(version and traffic in TRAFFIC, '发布后须填 version 和 traffic（organic / paid / mixed / unknown）')
        published = timestamp(published, 'published_at')
        require(published.date() <= datetime.max.date() - timedelta(days=CHECKS[-1][0]), '发布时间过晚，无法排出复盘日期')
    else:
        require(not any(row[4:]), '未发布只能填 work、channel 和可选的 version')
        published = None
    key = (work, channel)
    release = releases.setdefault(key, Release(version, published, traffic))
    require((release.version, release.published, release.traffic) == (version, published, traffic),
            '同一作品和渠道的版本、发布时间、投放条件须一致')
    if not cutoff:
        require(not any(row[6:]), '有观测字段须填 cutoff')
        require(not release.has_placeholder, '重复计划行或发布行')
        release.has_placeholder = True
        return
    cutoff = timestamp(cutoff, 'cutoff')
    require(cutoff >= published, 'cutoff 早于发布时间')
    require(cutoff not in release.snapshots, '同一作品和渠道的截止时点重复')
    count = number(count, 'count')
    arrived = number(arrived, 'arrived_sessions')
    completed = number(completed, 'completed_sessions')
    require(metric or count is None, 'count 需要平台口径 metric')
    require(cohort or (arrived is None and completed is None), '会话计数需要归因口径 cohort')
    require(completed is None or (arrived is not None and completed <= arrived),
            '填写完成会话时须有同批到达会话，且完成数不能超过到达数')
    require(not metric or not release.metric or release.metric == metric, '同一发布的 metric 口径发生变化')
    require(not cohort or not release.cohort or release.cohort == cohort, '同一发布的 cohort 口径发生变化')
    require(not cohort or cohorts.setdefault(cohort, key) == key, '同一 cohort 不可分给多个作品或渠道')
    release.metric = metric or release.metric
    release.cohort = cohort or release.cohort
    release.snapshots[cutoff] = Snapshot(metric, count, cohort, arrived, completed)


def read_csv(stream) -> dict[tuple[str, str], Release]:
    reader = csv.reader(stream, strict=True)
    releases, cohorts = {}, {}
    try:
        require(next(reader, None) == HEADER.split(','), f'须使用以下表头\n{HEADER}')
        for row in reader:
            if row:
                add_row(releases, cohorts, [value.strip(' ') for value in row])
        require(releases, '至少需要一条计划或发布记录')
    except (csv.Error, ValueError) as exc:
        raise ValueError(f'CSV 第 {reader.line_num} 行，{exc}') from None
    return releases


def stamp(value: datetime) -> str:
    return value.isoformat(timespec='seconds' if value.second else 'minutes')


def show(n: int | None) -> str:
    return str(n) if n is not None else '未取得'


def reminders(published, times, as_of):
    for index, (days, title, action) in enumerate(CHECKS):
        start = published + timedelta(days=days)
        end = published + timedelta(days=CHECKS[index + 1][0]) if index + 1 < len(CHECKS) else None
        if start > as_of:
            yield f'- [ ] 下次检查 {title} · {stamp(start)}。{action}'
            return
        if not any(t >= start and (end is None or t < end) for t in times):
            if end is not None and end <= as_of:
                yield f'- {title} 阶段缺少快照，勿用后期累计数回填。'
            else:
                yield f'- [ ] 已到 {title} 检查时间 · {stamp(start)}。{action}按实际截止时间记录。'
                return
    yield '- [ ] 已记录 28d 阶段快照。写下下一步决定和会改变判断的证据。'


def report(releases, as_of: datetime) -> str:
    lines = [f'# 复盘清单 · 截至 {stamp(as_of)}']
    pending = []
    for (work, channel), release in releases.items():
        title = f'`{work}` · `{channel}`'
        if not release.published or release.published > as_of:
            version = f' · 计划版本 `{release.version}`' if not release.published and release.version else ''
            pending.append(f'- [ ] {title}{version}')
            continue
        if len(lines) == 1:
            lines.extend(['', '快照记录从发布起的累计数。只核对同渠道、同投放、同口径、等时长的记录。'])
        info = f'发布于 {stamp(release.published)} · 版本 `{release.version}` · {TRAFFIC[release.traffic]}'
        if release.traffic in ('mixed', 'unknown'):
            info += '，仅留档，暂不比较'
        lines.extend(['', f'## {title}', '', info, ''])
        times = sorted(t for t in release.snapshots if t <= as_of)
        if not times:
            lines.append('- 尚无快照。')
        previous = {}
        for t in times:
            row = release.snapshots[t]
            metric = f'`{row.metric}`' if row.metric else '平台计数'
            scope = f'`{row.cohort}`' if row.cohort else '去重会话'
            seconds = int((t - release.published).total_seconds())
            elapsed = f'{seconds // 3600}h{seconds // 60 % 60:02d}m{seconds % 60:02d}s'
            lines.append(f'- {stamp(t)}（发布后 {elapsed}） · {metric} {show(row.count)} · '
                         f'{scope} 到达 {show(row.arrived)}，完成 {show(row.completed)}')
            if release.traffic in ('organic', 'paid'):
                for label, n in (('平台计数', row.count), ('到达会话', row.arrived), ('完成会话', row.completed)):
                    if n is None:
                        continue
                    if n < previous.get(label, n):
                        lines.append(f'  - [ ] {label}较上次读数下降，请核对口径或后台修订。')
                    previous[label] = n
        lines.extend(reminders(release.published, times, as_of))
    if pending:
        lines.extend(['', '## 截至此时未发布', '', '核对版本、入口和平台标识，发布后再记实际时间。', '', *pending])
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', help='本地 UTF-8 CSV 文件')
    parser.add_argument('--as-of', required=True, help='复盘截止时间，须带时区')
    args = parser.parse_args()
    try:
        as_of = timestamp(args.as_of, '--as-of')
        require('://' not in args.csv and not args.csv.startswith(('//', '\\\\')), '仅支持本地 CSV 文件')
        path = Path(args.csv)
        require(path.is_file(), '请指定本地 CSV 普通文件')
        with path.open(encoding='utf-8-sig', newline='') as stream:
            print(report(read_csv(stream), as_of))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    if not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding='utf-8')
    main()
