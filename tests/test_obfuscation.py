"""Evasion (obfuscation) resistance: emoji, look-alike letters, spacing, leet, Korean free items."""
import json
import unittest
from pathlib import Path

from backend.algorithms import extract_urls
from backend.rules import classify, deobfuscate, normalize_text

CASES = json.loads((Path(__file__).resolve().parents[1] / 'data' / 'obfuscation_cases.json').read_text(encoding='utf-8'))


def verdict(text):
    return classify(text, extract_urls(text, []), [])


class DeobfuscateTest(unittest.TestCase):
    def test_each_evasion_is_undone(self):
        cases = {
            '고💰수💰익 보💰장': '고수익 보장',
            'Guаrаnteed prоfit': 'guaranteed profit',          # Cyrillic а, о
            'τelegrαm': 'telegram',                             # Greek τ, α
            'g u a r a n t e e d  p r o f i t': 'guaranteed profit',
            'c.a.s.i.n.o': 'casino',
            'guar4nteed pr0fit': 'guaranteed profit',
            'c@$ino': 'casino',
            'Guarantéed prôfit': 'guaranteed profit',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertIn(expected, deobfuscate(raw))

    def test_digit_one_is_tried_as_both_l_and_i(self):
        self.assertIn('telegram', deobfuscate('te1egram')[0])
        self.assertIn('profit', deobfuscate('pr0f1t')[1])

    def test_plain_numbers_and_non_latin_words_are_left_alone(self):
        self.assertEqual(deobfuscate('아이폰 15 pro 샀어요 $500 2026'), ['아이폰 15 pro 샀어요 $500 2026'])
        self.assertEqual(deobfuscate('Отличное видео, спасибо!'), ['отличное видео, спасибо!'])
        self.assertEqual(deobfuscate('Γεια σας'), ['Γεια σας'.casefold()])

    def test_normalize_text_is_unchanged_for_hashing(self):
        # LSH, dedup and label ids depend on normalize_text; obfuscation views must not leak into it.
        self.assertEqual(normalize_text('Guаrаnteed 💰'), 'guаrаnteed 💰')


class ObfuscatedSpamTest(unittest.TestCase):
    def test_every_obfuscated_variant_is_detected(self):
        for case in CASES['spam']:
            with self.subTest(case=case['id']):
                self.assertNotEqual(verdict(case['text'])[0], 'safe')

    def test_variants_of_auto_hidden_spam_are_still_auto_hidden(self):
        # Originals are 'spam'; hiding letters must not downgrade them to 'review'.
        for case in CASES['spam']:
            if case['id'] in ('ko-robux', 'ko-robux-nolink', 'ko-giftcard', 'en-robux'):
                continue  # free-item offers have no auto-hide rule (team decision), review is expected
            with self.subTest(case=case['id']):
                self.assertEqual(verdict(case['text'])[0], 'spam')

    def test_reason_says_the_text_was_deobfuscated(self):
        _, reason, rules = verdict('Guar4nteed pr0fit! c0ntact me on te1egram https://promo-club.test/p')
        self.assertIn('난독화', reason)
        self.assertIn('obfuscated', rules['signals'])
        _, reason, rules = verdict('Guaranteed profit! Contact me on telegram https://promo-club.test/p')
        self.assertNotIn('obfuscated', rules['signals'])

    def test_korean_free_robux_is_no_longer_safe(self):
        self.assertEqual(verdict('무료 로벅스 즉시 지급 생성기')[0], 'review')
        self.assertEqual(verdict('로블록스 처음 해봤는데 재밌네요')[0], 'safe')


class ObfuscationFalsePositiveTest(unittest.TestCase):
    def test_normal_comments_with_digits_emoji_or_foreign_letters_stay_safe(self):
        for text in CASES['safe']:
            with self.subTest(text=text):
                self.assertEqual(verdict(text)[0], 'safe')

    def test_obfuscated_warning_is_still_discussion(self):
        verdict_, _, rules = verdict('Beware of guaranteed pr0fit scams on te1egram')
        self.assertEqual(verdict_, 'safe')
        self.assertTrue(rules['discussion'])


if __name__ == '__main__':
    unittest.main()
