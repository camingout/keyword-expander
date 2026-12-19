"""Command-line runner for cloud keyword research jobs."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import pandas as pd

from .expansion import clean_phrases, expand_keywords


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Google Keyword Planner keyword expansion.")
    parser.add_argument("--seed-file", required=True, help="UTF-8 text file; one or more phrases.")
    parser.add_argument("--output-dir", default="artifacts")
    parser.add_argument("--depth", type=int, default=2, choices=range(1, 6))
    parser.add_argument("--batch-size", type=int, default=10, choices=(10, 20, 50))
    parser.add_argument("--language", default=os.getenv("GOOGLE_ADS_DEFAULT_LANGUAGE", "uk"))
    parser.add_argument("--geo-target", default=os.getenv("GOOGLE_ADS_DEFAULT_GEO_TARGETS", "UA"),
                        help="Google Ads geo target country code; empty means all locations.")
    args = parser.parse_args()

    seeds = clean_phrases(Path(args.seed_file).read_text(encoding="utf-8-sig"))
    if not seeds:
        parser.error("The seed file must contain at least one non-empty phrase.")

    geo_targets = [value.strip() for value in args.geo_target.split(",") if value.strip()]
    progress = {"calls": 0}

    def report_progress(level: int, calls: int, found: int) -> None:
        progress["calls"] = calls
        print(f"Iteration {level}/{args.depth}: API batches={calls}; keywords={found}", flush=True)

    rows = expand_keywords(
        seeds,
        depth=args.depth,
        batch_size=args.batch_size,
        progress=report_progress,
        language=args.language,
        geo_target_constants=geo_targets,
    )

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(rows)
    if not frame.empty and "_monthly_search_volumes" in frame.columns:
        frame["_monthly_search_volumes"] = frame["_monthly_search_volumes"].map(
            lambda value: str(value) if value is not None else ""
        )
    csv_path = output_dir / "keyword-research.csv"
    xlsx_path = output_dir / "keyword-research.xlsx"
    frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    frame.to_excel(xlsx_path, index=False, engine="openpyxl")

    print(f"Seeds: {len(seeds)}")
    print(f"Keywords found: {len(rows)}")
    print(f"API batches: {progress['calls']}")
    print(f"CSV: {csv_path}")
    print(f"XLSX: {xlsx_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
