"""Tests for multi-platform (YouTube + X + Threads) support."""

import json
import unittest
from pathlib import Path

from backend.algorithms import extract_urls, normalize_url
from backend.rules import classify, relevant_urls
from backend.server import ROOT

MANIFEST_PATH = ROOT / 'extension' / 'manifest.json'
ADAPTERS_PATH = ROOT / 'extension' / 'adapters.js'
SERVER_PATH = ROOT / 'backend' / 'server.py'


class MultiPlatformTest(unittest.TestCase):
    def test_relevant_urls_filters_platform_internal_links_and_keeps_external(self):
        yt_urls = [
            'https://www.youtube.com/watch?v=vid1&t=30',
            'https://www.youtube.com/@creator',
            'https://external.test/offer',
        ]
        self.assertEqual(relevant_urls(yt_urls, 'vid1'), ['https://external.test/offer'])

        x_urls = [
            'https://x.com/home',
            'https://x.com/some_user',
            'https://x.com/hashtag/ai',
            'https://x.com/alice/status/12345',
            'https://x.com/other/status/99999',
            'https://t.co/abc123',
            'https://promo.test/claim',
        ]
        self.assertEqual(
            relevant_urls(x_urls, 'x:12345'),
            ['https://x.com/other/status/99999', 'https://t.co/abc123', 'https://promo.test/claim'],
        )

        threads_urls = [
            'https://www.threads.com/',
            'https://www.threads.com/@bob',
            'https://www.threads.net/tag/news',
            'https://www.threads.com/@bob/post/PostABC123',
            'https://www.threads.com/@other/post/PostXYZ999',
            'https://open.kakao.com/o/promo1',
        ]
        self.assertEqual(
            relevant_urls(threads_urls, 'threads:PostABC123'),
            ['https://www.threads.com/@other/post/PostXYZ999', 'https://open.kakao.com/o/promo1'],
        )

    def test_sns_spam_patterns_and_normal_replies(self):
        spam_bio = classify('원금 보장! 바이오 링크 확인 후 텔레그램으로 문의주세요', [], [])
        self.assertEqual(spam_bio[0], 'spam')

        spam_airdrop = classify(
            'Claim your free USDT airdrop now! Click here https://t.co/xyz123',
            ['https://t.co/xyz123'],
            [],
        )
        self.assertEqual(spam_airdrop[0], 'review')
        self.assertIn('shortener', spam_airdrop[2]['signals'])

        review_bio = classify('관련 자료는 바이오 링크에서 확인해 주세요', [], [])
        self.assertEqual(review_bio[0], 'review')

        normal_reply = classify('오늘 스레드 정리 잘 읽었습니다 감사합니다!', [], [])
        self.assertEqual(normal_reply[0], 'safe')

        warning_reply = classify('Beware of free USDT airdrop scams on Telegram!', [], [])
        self.assertEqual(warning_reply[0], 'safe')

    def test_threads_link_shim_is_unwrapped(self):
        wrapped = 'https://l.threads.com/?u=https%3A%2F%2Fopen.kakao.com%2Fo%2Fpromo1&e=AT0abc'
        self.assertEqual(normalize_url(wrapped), 'https://open.kakao.com/o/promo1')
        self.assertEqual(normalize_url('https://l.threads.net/?u=https%3A%2F%2Fphishing.test%2Flogin'),
                         'https://phishing.test/login')
        # Not a redirect: the l.threads.com host without a usable u= stays as it is.
        self.assertEqual(normalize_url('https://l.threads.com/?u=javascript%3Aalert(1)'),
                         'https://l.threads.com/?u=javascript%3Aalert(1)')
        self.assertEqual(extract_urls('', [wrapped]), ['https://open.kakao.com/o/promo1'])

    def test_x_display_url_ellipsis_is_trimmed(self):
        self.assertEqual(normalize_url('https://example.com/some/long/path…'), 'https://example.com/some/long/path')

    def test_bio_means_link_in_bio_only(self):
        for text in ('바이오 기업 링크 공유합니다', '바이오 관련주 확인해보세요', '바이오 산업 뉴스 클릭해서 보세요'):
            self.assertNotIn('profile', classify(text, [], [])[2]['signals'], text)
        for text in ('바이오 링크 확인해 주세요', '바이오에 있는 링크로 오세요', '바이오링크 클릭'):
            self.assertIn('profile', classify(text, [], [])[2]['signals'], text)

    def test_other_platform_profile_links_stay_external(self):
        promo = ['https://x.com/promo_acct', 'https://www.threads.com/@promo_acct']
        # On a YouTube video an X/Threads account link is promotion, not navigation.
        self.assertEqual(relevant_urls(promo, 'dQw4w9WgXcQ'), promo)
        self.assertIn('link', classify('구독 부탁드려요', promo, [], 'dQw4w9WgXcQ')[2]['signals'])
        # On X, a YouTube channel link is promotion too; an X mention is navigation.
        self.assertEqual(relevant_urls(['https://www.youtube.com/@promo', 'https://x.com/friend'], 'x:1'),
                         ['https://www.youtube.com/@promo'])
        self.assertNotIn('link', classify('@friend 맞아요', ['https://x.com/friend/status/5'], [], 'x:1')[2]['signals'])

    def test_manifest_adapters_and_server_assets_wiring(self):
        self.assertTrue(ADAPTERS_PATH.is_file())
        manifest = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
        cs = manifest['content_scripts'][0]
        self.assertEqual(cs['js'], ['adapters.js', 'content.js'])
        matches = set(cs['matches'])
        for expected in (
            'https://www.youtube.com/*',
            'https://x.com/*',
            'https://twitter.com/*',
            'https://www.threads.com/*',
            'https://www.threads.net/*',
        ):
            self.assertIn(expected, matches)

        server_src = SERVER_PATH.read_text(encoding='utf-8')
        self.assertIn("'/assets/adapters.js': ROOT/'extension/adapters.js'", server_src)


if __name__ == '__main__':
    unittest.main()
