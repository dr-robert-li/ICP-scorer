#!/usr/bin/env python3
"""
histogram.py — score distribution. Writes distribution.png (matplotlib) AND prints an
ASCII histogram inline, because a terminal cannot render a PNG (R-Q7/Q25). Pure python
over per-lead JSON.

Usage:
    histogram.py --run <run_dir> [--out <dir>] [--bins 10]
"""

import os
import sys
import argparse

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(_HERE, "..", "..", "..", "shared")))
import icp_store  # noqa: E402


def _bin(values, bins, lo=0, hi=100):
    width = (hi - lo) / bins
    counts = [0] * bins
    for v in values:
        idx = min(bins - 1, int((v - lo) / width)) if width else 0
        counts[max(0, idx)] += 1
    edges = [lo + i * width for i in range(bins + 1)]
    return counts, edges


def ascii_hist(values, bins=10) -> str:
    if not values:
        return "(no scored leads)"
    counts, edges = _bin(values, bins)
    peak = max(counts) or 1
    lines = ["", "Score distribution (aggregate 0-100):", ""]
    for i, c in enumerate(counts):
        bar = "█" * int(round(40 * c / peak))
        lines.append(f"  {edges[i]:5.0f}-{edges[i+1]:<5.0f} | {bar} {c}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--out")
    ap.add_argument("--bins", type=int, default=10)
    args = ap.parse_args(argv)

    leads = icp_store.load_all_leads(args.run)
    values = [ld.get("aggregate", 0) for ld in leads]
    out_dir = args.out or args.run
    os.makedirs(out_dir, exist_ok=True)

    # ASCII first — always visible
    print(ascii_hist(values, args.bins))

    png_path = os.path.join(out_dir, "distribution.png")
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.hist(values, bins=args.bins, range=(0, 100), color="#3b6fb0", edgecolor="white")
        ax.set_xlabel("Aggregate score (0-100)")
        ax.set_ylabel("Leads")
        ax.set_title("Lead score distribution")
        fig.tight_layout()
        fig.savefig(png_path, dpi=120)
        plt.close(fig)
        print(f"PNG written: {png_path}")
    except Exception as e:  # noqa: BLE001
        print(f"(PNG skipped: {e}) ASCII histogram above is authoritative.", file=sys.stderr)
        png_path = None
    return 0


if __name__ == "__main__":
    sys.exit(main())
