"""Leakage-free near-duplicate dataset splitter for UCI YouTube Spam Collection.

Groups comments by character shingle Jaccard similarity (Union-Find) so near-duplicate
variants never cross Reference / Validation / Test boundaries. Non-destructive to `data/`.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.algorithms import jaccard, shingles
from backend.rules import normalize_text

SEED = 42

DEMO_COMMENTS: list[dict[str, Any]] = [
    {"text": "원금 보장! 하루 50만원 고정 수익 텔레그램 문의주세요", "label": 1, "source": "demo"},
    {"text": "원금 보장!! 하루 50만원 고정 수익 텔레그램으로 문의주세요", "label": 1, "source": "demo"},
    {"text": "카지노 신규 가입하세요! 꽁머니 지급 https://casino.test/join", "label": 1, "source": "demo"},
    {"text": "카지노 신규 가입 꽁머니 즉시 지급 https://casino.test/join!", "label": 1, "source": "demo"},
    {"text": "Guaranteed profit! Join our Telegram and make money today.", "label": 1, "source": "demo"},
    {"text": "무료 코인 에어드랍 지금 수령하세요 https://airdrop.test/claim", "label": 1, "source": "demo"},
    {"text": "급등주 무료 리딩방 입장하세요 오픈채팅 문의 환영합니다", "label": 1, "source": "demo"},
    {"text": "인증번호를 보내주세요! https://steal.test/verify", "label": 1, "source": "demo"},
    {"text": "이 영상 설명이 정말 깔끔하고 이해하기 쉽네요 감사합니다", "label": 0, "source": "demo"},
    {"text": "이 영상 설명이 정말 깔끔하고 이해하기 쉬워요 감사합니다!", "label": 0, "source": "demo"},
    {"text": "Thanks for explaining Bloom Filter false positive formulas clearly.", "label": 0, "source": "demo"},
    {"text": "I joined the class yesterday and reviewed all the examples.", "label": 0, "source": "demo"},
    {"text": "성인사이트 홍보 댓글 때문에 열받는다는 점이에요", "label": 0, "source": "demo"},
    {"text": "카지노 드라마 이번 회차 너무 재밌네요 다음 주 기대됩니다", "label": 0, "source": "demo"},
    {"text": "DGIM 윈도우 추정 오차가 최대 50% 이내라는 게 흥미롭습니다", "label": 0, "source": "demo"},
    {"text": "Good", "label": 0, "source": "demo"},
    {"text": "ㅋㅋㅋ", "label": 0, "source": "demo"},
    {"text": "오늘 강의 덕분에 시험 준비 잘 마무리했습니다 고맙습니다", "label": 0, "source": "demo"},
]


def _parse_label(raw: str) -> int:
    val = raw.strip().lower()
    if val in ("1", "spam"):
        return 1
    if val in ("0", "ham", "normal"):
        return 0
    raise ValueError(f"Unsupported label value: {raw!r}")


def load_uci_directory(uci_dir: Path) -> list[dict[str, Any]]:
    """Read raw UCI CSV files (`Youtube*.csv` or `*.csv`) without modifying them."""
    csv_files = sorted(uci_dir.glob("*.csv"))
    records: list[dict[str, Any]] = []
    for path in csv_files:
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                text = (row.get("CONTENT") if "CONTENT" in row else row.get("text") or "").strip()
                raw_label = row.get("CLASS") if "CLASS" in row else row.get("label")
                if not text or raw_label is None:
                    continue
                records.append({
                    "text": text,
                    "label": _parse_label(str(raw_label)),
                    "source": path.name,
                })
    return records


def cluster_near_duplicates(
    records: list[dict[str, Any]],
    threshold: float = 0.55,
    k: int = 3,
) -> list[list[dict[str, Any]]]:
    """Group records via Union-Find on pairwise shingle Jaccard >= `threshold`."""
    n = len(records)
    if n == 0:
        return []

    norms = [normalize_text(r["text"]) for r in records]
    shingle_sets = [shingles(norm, k=k) for norm in norms]
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    for i in range(n):
        norm_i = norms[i]
        set_i = shingle_sets[i]
        len_i = len(set_i)
        long_i = len(norm_i) >= 12
        for j in range(i + 1, n):
            norm_j = norms[j]
            if long_i and len(norm_j) >= 12:
                set_j = shingle_sets[j]
                len_j = len(set_j)
                if len_i and len_j:
                    hi = len_i if len_i >= len_j else len_j
                    lo = len_j if len_i >= len_j else len_i
                    if (lo / hi) < threshold:
                        continue
                if jaccard(set_i, set_j) >= threshold:
                    union(i, j)
            elif norm_i == norm_j:
                union(i, j)

    groups: dict[int, list[dict[str, Any]]] = {}
    for idx in range(n):
        groups.setdefault(find(idx), []).append(records[idx])
    return list(groups.values())


def split_clusters(
    clusters: list[list[dict[str, Any]]],
    seed: int = SEED,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Stratifiably split near-duplicate clusters into reference, validation, and test."""
    rng = random.Random(seed)
    shuffled = list(clusters)
    rng.shuffle(shuffled)

    spam_clusters = [c for c in shuffled if any(item["label"] == 1 for item in c)]
    normal_clusters = [c for c in shuffled if not any(item["label"] == 1 for item in c)]

    ref_split: list[dict[str, Any]] = []
    val_split: list[dict[str, Any]] = []
    test_split: list[dict[str, Any]] = []

    num_spam = len(spam_clusters)
    if num_spam >= 3:
        n_ref = max(1, min(num_spam - 2, round(num_spam * 0.30)))
        n_val = max(1, min(num_spam - n_ref - 1, round(num_spam * 0.35)))
        for c in spam_clusters[:n_ref]:
            ref_split.extend(c)
        for c in spam_clusters[n_ref : n_ref + n_val]:
            val_split.extend(c)
        for c in spam_clusters[n_ref + n_val :]:
            test_split.extend(c)
    else:
        for idx, c in enumerate(spam_clusters):
            (ref_split if idx == 0 else val_split if idx == 1 else test_split).extend(c)

    num_normal = len(normal_clusters)
    if num_normal >= 2:
        n_norm_val = max(1, min(num_normal - 1, round(num_normal * 0.45)))
        for c in normal_clusters[:n_norm_val]:
            val_split.extend(c)
        for c in normal_clusters[n_norm_val:]:
            test_split.extend(c)
    elif num_normal == 1:
        test_split.extend(normal_clusters[0])

    return ref_split, val_split, test_split


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["text", "label", "source"])
        writer.writeheader()
        for row in rows:
            writer.writerow({
                "text": row["text"],
                "label": row["label"],
                "source": row.get("source", ""),
            })


def run_split(
    input_dir: Path,
    output_dir: Path,
    demo: bool = False,
    threshold: float = 0.55,
    seed: int = SEED,
) -> dict[str, Any]:
    """Load comments, cluster near-duplicates, write CSV splits, and return summary."""
    records = list(DEMO_COMMENTS) if demo else load_uci_directory(input_dir)
    if not records and not demo:
        raise FileNotFoundError(
            f"No UCI CSV files found in {input_dir}. Place Youtube*.csv there or pass --demo."
        )

    clusters = cluster_near_duplicates(records, threshold=threshold, k=3)
    ref_split, val_split, test_split = split_clusters(clusters, seed=seed)

    output_dir.mkdir(parents=True, exist_ok=True)
    _write_csv(output_dir / "reference.csv", ref_split)
    _write_csv(output_dir / "validation.csv", val_split)
    _write_csv(output_dir / "test.csv", test_split)

    summary = {
        "seed": seed,
        "demo": demo,
        "threshold": threshold,
        "total_comments": len(records),
        "total_clusters": len(clusters),
        "multi_comment_clusters": sum(1 for c in clusters if len(c) > 1),
        "splits": {
            "reference": {"count": len(ref_split), "spam": sum(r["label"] for r in ref_split)},
            "validation": {"count": len(val_split), "spam": sum(r["label"] for r in val_split)},
            "test": {"count": len(test_split), "spam": sum(r["label"] for r in test_split)},
        },
    }
    (output_dir / "split_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Split UCI YouTube Spam Collection without near-duplicate leakage")
    parser.add_argument("--input-dir", type=Path, default=ROOT / "data" / "uci_spam")
    parser.add_argument("--output-dir", type=Path, default=ROOT / ".local" / "uci_splits")
    parser.add_argument("--demo", action="store_true", help="Use built-in synthetic comments when UCI CSVs are absent")
    parser.add_argument("--threshold", type=float, default=0.55)
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    summary = run_split(
        input_dir=args.input_dir,
        output_dir=args.output_dir,
        demo=args.demo,
        threshold=args.threshold,
        seed=args.seed,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
