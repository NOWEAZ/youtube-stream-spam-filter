"""Regression tests for code-review improvements in merged v0.6.0."""

import json
import tempfile
import unittest
from pathlib import Path

from backend.algorithms import extract_urls, jaccard, normalize_url, shingles
from backend.blocklist import Blocklist
from backend.engine import Engine
from backend.opencode import OpenCodeAgent
from backend.rules import classify, normalize_text
from scripts.evaluate import run as run_benchmark
from scripts.plot_charts import generate_charts
from scripts.split_uci_dataset import DEMO_COMMENTS, run_split


class ReviewImprovementsTest(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1] / '.local/test-temp'
        root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=root)
        self.tmp_path = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_url_tracking_param_stripping_bare_domains_and_blocklist_variants(self):
        self.assertEqual(
            normalize_url('HTTPS://Example.COM:443/Pay/?Code=A&utm_source=yt&fbclid=123#sec'),
            'https://example.com/Pay?Code=A',
        )
        extracted = extract_urls('카톡 open.kakao.com/o/sPAm9999 또는 linktr.ee/promo_user 클릭하세요')
        self.assertIn('https://open.kakao.com/o/sPAm9999', extracted)
        self.assertIn('https://linktr.ee/promo_user', extracted)

        url_file = self.tmp_path / 'urls.txt'
        url_file.write_text('https://bad.test/Pay?Code=A\nopen.kakao.com/o/spam1\n', encoding='utf-8')
        blocklist = Blocklist(self.tmp_path / 'threats.db')
        try:
            self.assertEqual(blocklist.import_file(url_file), 2)
            self.assertTrue(blocklist.lookup('http://www.bad.test/Pay/?Code=A&utm_medium=yt')['matched'])
            self.assertTrue(blocklist.lookup('https://open.kakao.com/o/spam1?si=xyz')['matched'])
            self.assertFalse(blocklist.lookup('https://bad.test/pay?Code=A')['matched'])
        finally:
            blocklist.db.close()

    def test_repeated_promotional_flood_promotes_to_spam_while_normal_repeats_stay_safe(self):
        blocklist = Blocklist(self.tmp_path / 'flood.db')
        try:
            engine = Engine(blocklist)
            promos = [
                '지금 바로 프로필 링크 확인 후 오픈채팅으로 무료 급등주 문의주세요!!',
                '지금 바로 프로필 링크 확인 후 오픈채팅으로 무료 급등주 문의주세요!! 1',
                '지금 바로 프로필 링크 확인 후 오픈채팅으로 무료 급등주 문의주세요!! 2',
            ]
            verdicts = [
                engine.analyze('flood', [{'id': f'p{i}', 'text': text}])['results'][0]['verdict']
                for i, text in enumerate(promos)
            ]
            self.assertEqual(verdicts[:2], ['review', 'review'])
            self.assertEqual(verdicts[2], 'spam')

            normals = [
                '오늘 영상도 유익해서 끝까지 다 봤습니다 감사합니다',
                '오늘 영상도 유익해서 끝까지 다 봤습니다 감사합니다!',
                '오늘 영상도 유익해서 끝까지 다 봤습니다 감사합니다!!',
            ]
            normal_verdicts = [
                engine.analyze('normal', [{'id': f'n{i}', 'text': text}])['results'][0]['verdict']
                for i, text in enumerate(normals)
            ]
            self.assertEqual(normal_verdicts, ['safe', 'safe', 'safe'])
        finally:
            blocklist.db.close()

    def test_corroborated_opencode_spam_and_tool_skip_recovery(self):
        calls = []

        def transport(body, _timeout):
            calls.append(body)
            if len(calls) == 1:
                # Model skips tool call on first attempt
                return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'verdict': 'spam', 'reason': '추측'})}}]}
            if len(calls) == 2:
                return {'choices': [{'finish_reason': 'tool_calls', 'message': {'content': None, 'tool_calls': [
                    {'id': 'c1', 'type': 'function', 'function': {'name': 'lookup_current_urls', 'arguments': '{}'}}]}}]}
            return {'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps({'verdict': 'spam', 'reason': '외부 링크 및 연락 유도 확인'})}}]}

        blocklist = Blocklist(self.tmp_path / 'opencode.db')
        try:
            agent = OpenCodeAgent(True, transport)
            engine = Engine(blocklist, agent)
            corroborated = engine.analyze(
                'corr',
                [{'id': '1', 'text': '자료는 프로필 링크 확인 후 오픈채팅으로 문의주세요'}],
                allow_opencode=True,
            )
            self.assertEqual(calls[0]['tool_choice'], 'auto')
            self.assertEqual(calls[1]['tool_choice'], 'required')
            self.assertEqual(len(calls), 3)
            self.assertEqual(corroborated['results'][0]['verdict'], 'spam')
            self.assertEqual(corroborated['results'][0]['source'], 'opencode')
            self.assertEqual(corroborated['stats']['recent_spam_estimate'], 1.0)
        finally:
            blocklist.db.close()

    def test_session_reanalysis_preserves_total_and_dgim_on_personal_label_change(self):
        blocklist = Blocklist(self.tmp_path / 'personal.db')
        try:
            engine = Engine(blocklist)
            first = engine.analyze('sess', [{'id': 'c1', 'text': '영상 잘 봤습니다'}])
            self.assertEqual(first['stats']['total'], 1)
            self.assertEqual(first['stats']['spam'], 0)

            override = {'label': 'spam', 'kind': 'exact', 'reference_id': 'a' * 64}
            updated = engine.analyze('sess', [{'id': 'c1', 'text': '영상 잘 봤습니다', 'personal_match': override}])
            self.assertEqual(updated['results'][0]['verdict'], 'spam')
            self.assertEqual(updated['stats']['total'], 1)
            self.assertEqual(updated['stats']['spam'], 1)
            self.assertEqual(len(engine.sessions['sess'].history), 1)
        finally:
            blocklist.db.close()

    def test_uci_splitter_no_leakage_and_chart_generation(self):
        split_dir = self.tmp_path / 'splits'
        summary = run_split(self.tmp_path, split_dir, demo=True, threshold=0.55)
        self.assertEqual(summary['total_comments'], len(DEMO_COMMENTS))
        self.assertGreater(summary['splits']['reference']['count'], 0)
        self.assertGreater(summary['splits']['validation']['spam'], 0)
        self.assertGreater(summary['splits']['test']['spam'], 0)

        import csv
        splits = {}
        for name in ('reference', 'validation', 'test'):
            with (split_dir / f'{name}.csv').open('r', encoding='utf-8') as f:
                splits[name] = [row['text'] for row in csv.DictReader(f)]

        for a, b in (('reference', 'validation'), ('reference', 'test'), ('validation', 'test')):
            for ta in splits[a]:
                na = normalize_text(ta)
                if len(na) < 12:
                    continue
                sa = shingles(na, k=3)
                for tb in splits[b]:
                    nb = normalize_text(tb)
                    if len(nb) < 12:
                        continue
                    self.assertLess(jaccard(sa, shingles(nb, k=3)), 0.55)

        report = run_benchmark(500)
        charts_dir = self.tmp_path / 'charts'
        charts = generate_charts(report, charts_dir)
        self.assertEqual(len(charts), 3)
        for chart_path in charts:
            self.assertTrue(chart_path.is_file())
            self.assertTrue(chart_path.read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))


if __name__ == '__main__':
    unittest.main()
