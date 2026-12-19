"""Detection table for obfuscation evasion cases (data/obfuscation_cases.json).

Usage: python scripts/obfuscation_report.py [--output docs/results/obfuscation_before_after.md]
Rules only: no blocklist, AI or LSH. The sentences are hand-written, not collected data.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.algorithms import extract_urls  # noqa: E402
from backend.rules import classify  # noqa: E402

LABEL = {'spam': '스팸 의심', 'review': '검토 필요', 'safe': '통과'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', default=str(ROOT / 'docs' / 'results' / 'obfuscation_before_after.md'))
    args = parser.parse_args()
    cases = json.loads((ROOT / 'data' / 'obfuscation_cases.json').read_text(encoding='utf-8'))
    rows, counts = [], {}
    for case in cases['spam']:
        verdict = classify(case['text'], extract_urls(case['text'], []), [])[0]
        counts[verdict] = counts.get(verdict, 0) + 1
        rows.append({'id': case['id'], 'kind': case['kind'], 'text': case['text'], 'verdict': verdict})
    ham_fp = sum(classify(text, extract_urls(text, []), [])[0] != 'safe' for text in cases['safe'])
    n, h = len(rows), len(cases['safe'])
    lines = [
        '# 난독화 우회 탐지 결과', '',
        '- `backend/rules.py`의 규칙만 사용한 결과입니다 (악성 URL 목록·AI·LSH 없음).',
        '- 문장은 직접 만든 우회 예시이며 실제 수집 데이터가 아닙니다. 링크는 `.test` 예약 도메인입니다.',
        '- 사례 원본은 `data/obfuscation_cases.json`, 회귀 테스트는 `tests/test_obfuscation.py`입니다.', '',
        '| 변형 | 예 | 판정 |', '|---|---|---|',
    ]
    for r in rows:
        example = r['text'][:60].replace('|', '\\|')
        lines.append(f"| {r['kind']} | `{example}` | {LABEL[r['verdict']]} |")
    lines += ['', '## 요약', '',
              f"- 우회 스팸 {n}건 중 스팸 의심 {counts.get('spam', 0)}건, 검토 필요 {counts.get('review', 0)}건, "
              f"통과 {counts.get('safe', 0)}건입니다.",
              f'- 정상 댓글 {h}건 중 오탐(통과가 아닌 판정)은 {ham_fp}건입니다.']
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    out.with_suffix('.json').write_text(json.dumps({'rows': rows, 'counts': counts, 'ham_total': h,
                                                    'ham_false_positive': ham_fp},
                                                   ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
