"""只使用虚构的作品代号、渠道和汇总数。"""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import campaign_review as review

PUBLISHED = '2027-01-02T10:00+08:00'
DAY = '2027-01-03T10:00+08:00'
WEEK = '2027-01-09T10:00+08:00'
MONTH = '2027-01-30T10:00+08:00'


def row(**changes):
    fields = {'work': 'demo', 'channel': '平台甲', 'version': 'v1', 'published_at': PUBLISHED, 'cutoff': DAY,
              'traffic': 'organic', 'metric': 'plays-v1', 'count': '120', 'cohort': 'trial-v1',
              'arrived_sessions': '6', 'completed_sessions': '2'}
    fields.update(changes)
    return ','.join(fields.values())


def render(*rows, as_of=DAY):
    csv = '\n'.join((review.HEADER, *rows))
    return review.report(review.read_csv(io.StringIO(csv)), review.timestamp(as_of, '--as-of'))


class CampaignReviewTests(unittest.TestCase):
    def test_plan_and_launch_only(self):
        plan = 'demo,平台甲,,,,,,,,,'
        version = 'demo,B 站,视频-v1,,,,,,,,'
        text = render(plan, version, as_of=MONTH)
        self.assertIn('未发布', text)
        self.assertEqual(text.count('- [ ]'), 2)
        self.assertIn('计划版本 `视频-v1`', text)
        self.assertNotIn('24h', text)
        self.assertNotIn('到达 0', text)
        launch = f'demo,平台甲,v1,{PUBLISHED},,organic,,,,,'
        self.assertIn('尚无快照', render(launch))
        self.assertIn('已到 24h', render(launch))
        self.assertIn('下次检查 7d', render(launch, row()))
        for rows in [(plan, plan), (launch, launch), (plan, row()), (row(published_at=''),), (row(cutoff=''),)]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                render(*rows)

    def test_as_of_hides_future_counts_and_uses_actual_elapsed_time(self):
        rows = [row(cutoff=MONTH, count='221'), row(cutoff=WEEK, count='193'), row(cutoff='2027-01-03T02:00Z')]
        before = render(*rows, as_of='2027-01-02T01:59:59Z')
        self.assertIn('未发布', before)
        self.assertNotIn('trial-v1', before)
        early = render(*rows, as_of='2027-01-03T01:59:59Z')
        self.assertIn('下次检查 24h', early)
        self.assertNotIn('120', early)
        day = render(*rows)
        self.assertIn('发布后 24h00m00s', day)
        self.assertIn('下次检查 7d', day)
        self.assertNotIn('193', day)
        week = render(*rows, as_of=WEEK)
        self.assertLess(week.index('120'), week.index('193'))
        self.assertIn('下次检查 28d', week)
        self.assertNotIn('221', week)
        month = render(*rows, as_of=MONTH)
        self.assertIn('已记录 28d', month)
        self.assertNotIn('缺少快照', month)

    def test_a_late_snapshot_does_not_supply_earlier_windows(self):
        late = '2027-01-10T10:07:03+08:00'
        text = render(row(cutoff=late), as_of=MONTH)
        self.assertIn('24h 阶段缺少快照', text)
        self.assertIn('192h07m03s', text)
        self.assertIn('已到 28d', text)
        self.assertNotIn('7d 阶段缺少快照', text)
        self.assertIn('已到 24h', render(row(cutoff='2027-01-03T01:59:59Z')))

    def test_real_zero_and_missing_counts_remain_distinct(self):
        text = render(row(count='', arrived_sessions='', completed_sessions=''),
                      row(cutoff=WEEK, count='0', arrived_sessions='0', completed_sessions='0'),
                      row(cutoff=MONTH, count='1', arrived_sessions='3', completed_sessions=''), as_of=MONTH)
        self.assertIn('`plays-v1` 未取得', text)
        self.assertIn('到达 未取得，完成 未取得', text)
        self.assertIn('`plays-v1` 0', text)
        self.assertIn('到达 0，完成 0', text)
        self.assertIn('到达 3，完成 未取得', text)
        self.assertNotIn('%', text)

    def test_no_attribution_across_channels_or_works(self):
        for change in ({'channel': '平台乙'}, {'work': 'second'}):
            with self.assertRaisesRegex(ValueError, 'cohort'):
                render(row(), row(**change))
        other = row(channel='平台乙', traffic='mixed', count='127', cohort='', arrived_sessions='', completed_sessions='')
        text = render(row(), other)
        self.assertEqual(text.count('到达 6'), 1)
        self.assertIn('混合流量，仅留档', text)
        self.assertNotIn('247', text)

    def test_decline_flags_only_observed_counts_without_rewriting_them(self):
        rows = [row(), row(cutoff=WEEK, count='', completed_sessions=''),
                row(cutoff=MONTH, count='108', completed_sessions='1')]
        self.assertNotIn('下降', render(*rows, as_of=WEEK))
        text = render(*rows, as_of=MONTH)
        self.assertIn('`plays-v1` 108', text)
        self.assertIn('平台计数较上次读数下降', text)
        self.assertIn('完成会话较上次读数下降', text)
        self.assertNotIn('到达会话较上次读数下降', text)

    def test_counts_require_a_matching_source_and_denominator(self):
        for name in ('count', 'arrived_sessions', 'completed_sessions'):
            for value in ('-1', '1.0', '1e2', '+2', 'NaN', '10%'):
                with self.subTest(name=name, value=value), self.assertRaisesRegex(ValueError, name):
                    render(row(**{name: value}))
        for change in ({'metric': ''}, {'cohort': ''}, {'arrived_sessions': ''},
                       {'arrived_sessions': '0'}, {'completed_sessions': '7'}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '第 2 行'):
                render(row(**change))

    def test_clock_and_comparability(self):
        for date in ('2027-01-03', '2027-01-03T02:00', '2027-02-29T02:00Z', '2027-01-03T10:00+08:60',
                     '2027-01-03T10:00-00:00', '2027-01-03T24:00Z'):
            with self.subTest(date=date), self.assertRaisesRegex(ValueError, '--as-of'):
                render(row(), as_of=date)
        with self.assertRaisesRegex(ValueError, '早于发布时间'):
            render(row(cutoff='2027-01-02T01:59:59Z'))
        with self.assertRaisesRegex(ValueError, '截止时点重复'):
            render(row(), row(cutoff='2027-01-03T02:00Z'))
        for change in ({'metric': 'starts-v2'}, {'cohort': 'trial-v2'}, {'version': 'v2'},
                       {'traffic': 'paid'}, {'published_at': DAY}):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '第 3 行'):
                render(row(), row(cutoff=WEEK, **change))

    def test_redirected_report_preserves_utf8_in_legacy_locale(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.csv'
            path.write_text(f'{review.HEADER}\n{row()}\n', encoding='utf-8')
            output = subprocess.check_output(
                [sys.executable, '-B', review.__file__, str(path), '--as-of', DAY],
                env=dict(os.environ, PYTHONIOENCODING='latin-1'))
            self.assertEqual(output.decode('utf-8').splitlines(), render(row()).splitlines())

    def test_cli_reads_local_bom_csv_without_writing_or_leaking_invalid_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / '记录.csv'
            def run(source):
                return subprocess.run([sys.executable, '-B', review.__file__, str(source), '--as-of', DAY],
                                      check=False, encoding='utf-8', capture_output=True)
            original = f'{review.HEADER}\r\n{row()}\r\n'
            path.write_bytes(original.encode('utf-8-sig'))
            result = run(path)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.rstrip(), render(row()))
            self.assertEqual(path.read_bytes(), original.encode('utf-8-sig'))
            self.assertEqual(list(path.parent.iterdir()), [path])
            for bad in (review.HEADER, review.HEADER + ',comments', original + 'truncated',
                        original + row(work='[private](file)'), original + '"broken'):
                path.write_text(bad, encoding='utf-8')
                result = run(path)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, '')
                self.assertNotIn('private', result.stderr)
                self.assertNotIn('Traceback', result.stderr)
            for source in ('https://example.invalid/data.csv', '//host/data.csv', folder):
                self.assertEqual(run(source).returncode, 2)
