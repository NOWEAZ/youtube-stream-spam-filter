"""Generate comparison PNG charts from `reports/benchmark.json`.

Uses `matplotlib` if available, falling back to a pure-Python standard-library
(`zlib`, `struct`) PNG renderer so charts can always be generated without extra packages.
"""

from __future__ import annotations

import argparse
import json
import struct
import zlib
from pathlib import Path
from typing import Any


class _PurePNGCanvas:
    """Minimal RGB PNG canvas implemented with Python 3 standard library only."""

    def __init__(self, width: int, height: int, bg: tuple[int, int, int] = (24, 25, 28)) -> None:
        self.width = width
        self.height = height
        row = bytes([bg[0], bg[1], bg[2]] * width)
        self.pixels = [bytearray(row) for _ in range(height)]

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]) -> None:
        r, g, b = color
        xa = max(0, min(self.width, min(x0, x1)))
        xb = max(0, min(self.width, max(x0, x1)))
        ya = max(0, min(self.height, min(y0, y1)))
        yb = max(0, min(self.height, max(y0, y1)))
        for y in range(ya, yb):
            row = self.pixels[y]
            for x in range(xa, xb):
                idx = x * 3
                row[idx] = r
                row[idx + 1] = g
                row[idx + 2] = b

    def save_png(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        raw = bytearray()
        for row in self.pixels:
            raw.append(0)
            raw.extend(row)

        def chunk(tag: bytes, data: bytes) -> bytes:
            crc = zlib.crc32(tag + data) & 0xFFFFFFFF
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

        ihdr = struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
        idat = zlib.compress(bytes(raw), level=6)
        path.write_bytes(
            b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
        )


def _render_pure_bar_chart(
    output_path: Path,
    values: list[float],
    colors: list[tuple[int, int, int]],
) -> Path:
    width, height = 640, 400
    canvas = _PurePNGCanvas(width, height)
    ml, mr, mt, mb = 70, 50, 50, 60
    plot_w = width - ml - mr
    plot_h = height - mt - mb

    canvas.fill_rect(ml, mt, ml + 2, height - mb, (150, 155, 165))
    canvas.fill_rect(ml, height - mb, width - mr, height - mb + 2, (150, 155, 165))

    max_val = max(max(values, default=1.0), 1e-6)
    n = max(1, len(values))
    slot_w = plot_w // n
    bar_w = max(18, int(slot_w * 0.55))

    for i, val in enumerate(values):
        ratio = min(1.0, max(0.0, val / max_val))
        bar_h = max(4, int(plot_h * ratio))
        x0 = ml + i * slot_w + (slot_w - bar_w) // 2
        x1 = x0 + bar_w
        y1 = height - mb
        y0 = y1 - bar_h
        canvas.fill_rect(x0, y0, x1, y1, colors[i % len(colors)])

    canvas.save_png(output_path)
    return output_path


def generate_charts(report: dict[str, Any], charts_dir: Path) -> list[Path]:
    """Generate benchmark comparison charts under `charts_dir`."""
    charts_dir.mkdir(parents=True, exist_ok=True)
    generated: list[Path] = []

    bloom = report["bloom"]
    lsh = report["lsh"]
    dgim = report["dgim"]
    fm = report["fm"]
    classification = report.get("classification")

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        def save_bar(filename: str, labels: list[str], vals: list[float], colors: list[str], title: str, ylabel: str, ylim: float | None = None) -> None:
            out = charts_dir / filename
            fig, ax = plt.subplots(figsize=(6, 4))
            ax.bar(labels, vals, color=colors)
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            if ylim is not None:
                ax.set_ylim(0, ylim)
            fig.tight_layout()
            fig.savefig(out, dpi=120)
            plt.close(fig)
            generated.append(out)

        save_bar(
            "bloom_vs_set_memory.png",
            ["Python set (B)", "Bloom Filter (B)"],
            [float(bloom["python_set_estimated_bytes"]), float(bloom["bit_array_bytes"])],
            ["#ff6b6b", "#8ab4f8"],
            "URL Memory Footprint: Python set vs Bloom Filter",
            "Bytes",
        )
        save_bar(
            "lsh_pair_reduction.png",
            ["Brute Force Pairs", "LSH Candidate Comparisons"],
            [float(lsh["brute_force_pairs"]), float(lsh["candidate_comparisons"])],
            ["#fbbc04", "#81c995"],
            "Pairwise Comparisons: Brute Force vs MinHash LSH",
            "Pairs",
        )
        save_bar(
            "sketch_accuracy.png",
            ["DGIM Exact", "DGIM Estimate", "FM Exact", "FM Estimate"],
            [float(dgim["exact"]), float(dgim["estimate"]), float(fm["exact"]), float(fm["estimate"])],
            ["#8ab4f8", "#81c995", "#fbbc04", "#c58af9"],
            "Stream Sketches: Exact vs Estimated Counts",
            "Count",
        )
        if classification:
            save_bar(
                "classification_metrics.png",
                ["Precision", "Recall", "F1"],
                [float(classification["precision"]), float(classification["recall"]), float(classification["f1"])],
                ["#8ab4f8", "#81c995", "#c58af9"],
                "CSV Evaluation Metrics",
                "Score",
                ylim=1.05,
            )
    except ImportError:
        generated.append(
            _render_pure_bar_chart(
                charts_dir / "bloom_vs_set_memory.png",
                [float(bloom["python_set_estimated_bytes"]), float(bloom["bit_array_bytes"])],
                [(255, 107, 107), (138, 180, 248)],
            )
        )
        generated.append(
            _render_pure_bar_chart(
                charts_dir / "lsh_pair_reduction.png",
                [float(lsh["brute_force_pairs"]), float(lsh["candidate_comparisons"])],
                [(251, 188, 4), (129, 201, 149)],
            )
        )
        generated.append(
            _render_pure_bar_chart(
                charts_dir / "sketch_accuracy.png",
                [float(dgim["exact"]), float(dgim["estimate"]), float(fm["exact"]), float(fm["estimate"])],
                [(138, 180, 248), (129, 201, 149), (251, 188, 4), (197, 138, 249)],
            )
        )
        if classification:
            generated.append(
                _render_pure_bar_chart(
                    charts_dir / "classification_metrics.png",
                    [float(classification["precision"]), float(classification["recall"]), float(classification["f1"])],
                    [(138, 180, 248), (129, 201, 149), (197, 138, 249)],
                )
            )

    return generated


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate benchmark PNG charts from reports/benchmark.json")
    parser.add_argument("--input", type=Path, default=Path("reports/benchmark.json"))
    parser.add_argument("--output-dir", type=Path, default=Path("reports/charts"))
    args = parser.parse_args()

    if not args.input.is_file():
        raise FileNotFoundError(f"Benchmark report not found: {args.input}")

    report = json.loads(args.input.read_text(encoding="utf-8"))
    paths = generate_charts(report, args.output_dir)
    for path in paths:
        print(f"[Chart] {path}")


if __name__ == "__main__":
    main()
