"""
Summarizer entry point.

Usage:
    uv run run_summarizer.py                              # summarizes Japan jobs for today
    uv run run_summarizer.py --region japan
    uv run run_summarizer.py --region japan --file data/japan/jobs_2026-03-05.txt
"""

import sys
import os
import argparse
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from summarizers.summarizer import parse_jobs_file, summarise_jobs, save_summaries

load_dotenv()

MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL   = os.getenv("MISTRAL_MODEL", "mistral-small-latest")

REGIONS = ["japan", "korea", "thailand"]


def main():
    parser = argparse.ArgumentParser(description="JobAgent summarizer")
    parser.add_argument(
        "--region",
        choices=REGIONS,
        default="japan",
        help="Region to summarize (default: japan)",
    )
    parser.add_argument(
        "--file",
        default=None,
        help="Path to a specific jobs file (default: today's file for the given region)",
    )
    args = parser.parse_args()

    data_dir   = f"data/{args.region}"
    jobs_file  = args.file or str(Path(data_dir) / f"jobs_{date.today()}.txt")

    if not Path(jobs_file).exists():
        print(f"[error] File not found: {jobs_file}")
        print(f"        Run the scraper first: uv run run_scraper.py --region {args.region}")
        sys.exit(1)

    print(f"[summariser] Reading {jobs_file}...")
    jobs = parse_jobs_file(jobs_file)
    print(f"[summariser] Found {len(jobs)} job listings. Sending to Mistral...\n")

    summaries = summarise_jobs(jobs, api_key=MISTRAL_API_KEY, model=MISTRAL_MODEL)
    save_summaries(summaries, output_dir=data_dir)


if __name__ == "__main__":
    main()
