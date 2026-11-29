"""Before/after table for obfuscation evasion (data/obfuscation_cases.json).

Usage: python3 scripts/obfuscation_report.py [--base 66bcf99] [--output docs/results/obfuscation_before_after.md]
"before" = backend/rules.py at --base (git show), "after" = working tree. Rules only:
no blocklist, AI or LSH. The sentences are hand-written, not collected data.
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.algorithms import extract_urls  # noqa: E402
from backend.rules import classify as after  # noqa: E402

LABEL = {'spam': '스팸 의심', 'review': '검토 필요', 'safe': '통과'}


def load_base(ref):
    source = subprocess.run(['git', 'show', f'{ref}:backend/rules.py'], cwd=ROOT, check=True,
                            capture_output=True, text=True, encoding='utf-8').stdout
    path = Path(tempfile.mkdtemp()) / 'rules_base.py'
    path.write_text(source, encoding='utf-8')
    spec = importlib.util.spec_from_file_location('rules_base', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.classify


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', default='66bcf99')
    parser.add_argument('--output', default=str(ROOT / 'docs' / 'results' / 'obfuscation_before_after.md'))
    args = parser.parse_args()
    before = load_base(args.base)
    cases = json.loads((ROOT / 'data' / 'obfuscation_cases.json').read_text(encoding='utf-8'))
    rows, counts = [], {'before': {}, 'after': {}}
    for case in cases['spam']:
        urls = extract_urls(case['text'], [])
        b, a = before(case['text'], urls, [])[0], after(case['text'], urls, [])[0]
        counts['before'][b] = counts['before'].get(b, 0) + 1
        counts['after'][a] = counts['after'].get(a, 0) + 1
        rows.append({'id': case['id'], 'kind': case['kind'], 'text': case['text'], 'before': b, 'after': a})
    ham_fp = {'before': 0, 'after': 0}
    for text in cases['safe']:
        urls = extract_urls(text, [])
        ham_fp['before'] += before(text, urls, [])[0] != 'safe'
        ham_fp['after'] += after(text, urls, [])[0] != 'safe'
    n, h = len(rows), len(cases['safe'])
    lines = [
        '# 난독화 우회 개선 전/후 비교', '',
        f'- 개선 전: `{args.base}`의 `backend/rules.py`, 개선 후: 이 브랜치. 규칙만 사용 (블랙리스트·AI·LSH 없음).',
        '- 문장은 직접 만든 우회 예시입니다 (실제 수집 데이터 아님). 링크는 `.test` 예약 도메인.', '',
        '| 변형 | 예 | 개선 전 | 개선 후 |', '|---|---|---|---|',
    ]
    for r in rows:
        mark = '' if r['before'] == r['after'] else ' ⬆'
        lines.append(f"| {r['kind']} | `{r['text'][:60]}` | {LABEL[r['before']]} | **{LABEL[r['after']]}**{mark} |")
    lines += ['', '## 요약', '', '| 지표 | 개선 전 | 개선 후 |', '|---|---|---|']
    for key in ('spam', 'review', 'safe'):
        lines.append(f"| 우회 스팸 {n}건 중 {LABEL[key]} | {counts['before'].get(key, 0)} | {counts['after'].get(key, 0)} |")
    lines.append(f"| 정상 댓글 {h}건 중 오탐 (통과 아님) | {ham_fp['before']} | {ham_fp['after']} |")
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    out.with_suffix('.json').write_text(json.dumps({'base': args.base, 'rows': rows, 'counts': counts,
                                                    'ham_total': h, 'ham_false_positive': ham_fp},
                                                   ensure_ascii=False, indent=2), encoding='utf-8')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
