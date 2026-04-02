"""
Scraper entry point.

Usage:
    uv run run_scraper.py                    # scrapes Japan (default)
    uv run run_scraper.py --region japan
    uv run run_scraper.py --region japan --debug
"""

import asyncio
import argparse
from pathlib import Path
from playwright.async_api import async_playwright
from scrapers.base import save_jobs
from scrapers.japan.rikunabi import RikunabiScraper

# Map each region to its (scraper class, browser locale) pair.
# Add new regions here once their scrapers are implemented.
REGION_CONFIG: dict[str, tuple] = {
    "japan": (RikunabiScraper, "ja-JP"),
    # "korea": (SaraminScraper, "ko-KR"),  # uncomment when implemented
}

CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/120.0.0.0 Safari/537.36"
)


async def run(region: str):
    scraper_cls, locale = REGION_CONFIG[region]
    data_dir = f"data/{region}"
    Path(data_dir).mkdir(parents=True, exist_ok=True)

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"],
        )
        context = await browser.new_context(locale=locale, user_agent=CHROME_UA)
        scraper = scraper_cls(await context.new_page())
        jobs    = await scraper.scrape()
        await browser.close()

    save_jobs(jobs, output_dir=data_dir)


def main():
    parser = argparse.ArgumentParser(description="JobAgent scraper")
    parser.add_argument(
        "--region",
        choices=list(REGION_CONFIG.keys()),
        default="japan",
        help="Region to scrape (default: japan)",
    )
    args = parser.parse_args()
    asyncio.run(run(args.region))


if __name__ == "__main__":
    main()
