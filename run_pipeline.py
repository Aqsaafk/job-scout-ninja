"""
Pipeline entry point — manually trigger the full scrape + summarize + (optionally) notify pipeline.

Usage:
    uv run run_pipeline.py                            # all regions, respect 3-day interval
    uv run run_pipeline.py --regions korea thailand   # specific regions only
    uv run run_pipeline.py --force                    # skip freshness check, always run
    uv run run_pipeline.py --interval 4               # treat data as stale after 4 days

Note: notifications are NOT sent when running from CLI (no bot token context).
      To test notifications run the bot and use /refresh instead.
"""

import asyncio
import argparse
import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

from db.client import ensure_indexes, set_client
from pipeline.orchestrator import REGION_CONFIG, run_pipeline

load_dotenv()


def main():
    parser = argparse.ArgumentParser(description="JobAgent pipeline runner")
    parser.add_argument(
        "--regions",
        nargs  = "+",
        choices = list(REGION_CONFIG.keys()),
        default = list(REGION_CONFIG.keys()),
        help   = "Regions to run (default: all)",
    )
    parser.add_argument(
        "--force",
        action = "store_true",
        help   = "Force refresh even if data is already fresh",
    )
    parser.add_argument(
        "--interval",
        type    = int,
        default = int(os.getenv("PIPELINE_INTERVAL_DAYS", "3")),
        help    = "Freshness threshold in days (default: PIPELINE_INTERVAL_DAYS or 3)",
    )
    args = parser.parse_args()

    mongo_uri    = os.getenv("MONGODB_URI", "")
    mongo_client = MongoClient(mongo_uri) if mongo_uri else None

    if mongo_client:
        set_client(mongo_client)
        ensure_indexes()
    else:
        print("[warning] MONGODB_URI not set — jobs and summaries will only be saved to txt files.")

    print(f"[pipeline] Running for regions: {', '.join(args.regions)}")
    print(f"[pipeline] Freshness interval: {args.interval} day(s)")
    print(f"[pipeline] Force refresh: {args.force}\n")

    results = asyncio.run(run_pipeline(
        regions       = args.regions,
        force_refresh = args.force,
        bot           = None,     # no Telegram notifications from CLI
        mongo_client  = mongo_client,
        interval_days = args.interval,
    ))

    if not results:
        print("\n[pipeline] All regions were already up to date — nothing scraped.")
        sys.exit(0)

    print("\n[pipeline] Results:")
    all_ok = True
    for r in results:
        if r.get("error"):
            print(f"  ✗ {r['region']}: {r['error']}")
            all_ok = False
        else:
            print(f"  ✓ {r['region']}: {r['jobs']} jobs scraped, {r['summaries']} summaries saved")

    if mongo_client:
        mongo_client.close()

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
