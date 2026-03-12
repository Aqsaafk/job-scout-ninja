import asyncio
import sys
from datetime import date
from abc import ABC, abstractmethod
from playwright.async_api import async_playwright, Page
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator

OUTPUT_FILE = f"jobs_{date.today()}.txt"
SEPARATOR   = "=" * 80

# Run with: uv run scraper.py --debug   to dump all links found on each page
DEBUG = "--debug" in sys.argv

_translator = GoogleTranslator(source="auto", target="en")


def translate(text: str) -> str:
    """Translate text to English. Returns original text if translation fails or text is empty."""
    if not text or not text.strip():
        return text
    try:
        # GoogleTranslator has a 5000 char limit per call
        if len(text) > 5000:
            text = text[:5000]
        result = _translator.translate(text)
        return result if result else text
    except Exception:
        return text


# ─────────────────────────────────────────
#  DATA MODEL
# ─────────────────────────────────────────
class JobListing:
    def __init__(
        self,
        source:      str,
        url:         str,
        title:       str = "",
        company:     str = "",
        location:    str = "",
        salary:      str = "",
        deadline:    str = "",
        description: str = "",
    ):
        self.source      = source
        self.url         = url
        self.title       = title
        self.company     = company
        self.location    = location
        self.salary      = salary
        self.deadline    = deadline
        self.description = description

    def to_text(self) -> str:
        return (
            f"{SEPARATOR}\n"
            f"SOURCE:      {self.source}\n"
            f"URL:         {self.url}\n"
            f"TITLE:       {self.title}\n"
            f"TITLE [EN]:  {translate(self.title)}\n"
            f"COMPANY:     {self.company}\n"
            f"COMPANY [EN]:{translate(self.company)}\n"
            f"LOCATION:    {self.location}\n"
            f"LOCATION [EN]:{translate(self.location)}\n"
            f"SALARY:      {self.salary}\n"
            f"SALARY [EN]: {translate(self.salary)}\n"
            f"DEADLINE:    {self.deadline}\n"
            f"DEADLINE [EN]:{translate(self.deadline)}\n"
            f"DESCRIPTION:\n{self.description}\n"
            f"DESCRIPTION [EN]:\n{translate(self.description)}\n"
        )


# ─────────────────────────────────────────
#  BASE SCRAPER
# ─────────────────────────────────────────
class BaseScraper(ABC):
    source_name: str = ""

    def __init__(self, page: Page):
        self.page = page

    @abstractmethod
    async def get_listing_urls(self) -> list[str]:
        """Return a list of individual job listing URLs to scrape."""

    @abstractmethod
    async def parse_listing(self, url: str) -> JobListing:
        """Parse a single job listing page and return a JobListing."""

    async def scrape(self) -> list[JobListing]:
        print(f"[{self.source_name}] Fetching listing URLs...")
        urls = await self.get_listing_urls()
        print(f"[{self.source_name}] Found {len(urls)} listings.")
        jobs = []
        for i, url in enumerate(urls, 1):
            print(f"[{self.source_name}] Parsing {i}/{len(urls)}: {url}")
            try:
                job = await self.parse_listing(url)
                jobs.append(job)
            except Exception as e:
                print(f"[{self.source_name}] Error parsing {url}: {e}")
        return jobs

    def _clean(self, text: str | None) -> str:
        if not text:
            return ""
        return " ".join(text.split())

    def _debug_links(self, soup: BeautifulSoup, label: str):
        if not DEBUG:
            return
        all_hrefs = [a.get("href", "") for a in soup.select("a[href]")]
        unique = sorted(set(h for h in all_hrefs if h and not h.startswith("#")))
        print(f"\n[DEBUG {label}] {len(unique)} unique links found:")
        for href in unique[:60]:
            print(f"  {href}")

    def _debug_detail(self, soup: BeautifulSoup):
        """Run with --debug to find actual class names for salary/location/deadline."""
        if not DEBUG:
            return
        # Japanese keywords to search for in element text
        keywords = {
            "salary":   ["給与", "月給", "年収", "賃金", "給料"],
            "location": ["勤務地", "勤務場所", "就業場所", "場所"],
            "deadline": ["締切", "応募締切", "エントリー締切", "期限"],
        }
        print("\n[DEBUG detail] Searching for salary/location/deadline elements:")
        for field, words in keywords.items():
            for el in soup.find_all(True):
                text = el.get_text()
                if any(w in text for w in words) and len(text) < 200:
                    classes = " ".join(el.get("class", []))
                    tag = el.name
                    print(f"  [{field}] <{tag} class='{classes}'> → {text[:80].strip()}")


# ─────────────────────────────────────────
#  RIKUNABI SCRAPER
# ─────────────────────────────────────────
class RikunabiScraper(BaseScraper):
    source_name = "rikunabi"
    BASE_URL    = "https://job.rikunabi.com"
    LIST_URL    = "https://job.rikunabi.com/n/?mode=selection"

    async def get_listing_urls(self) -> list[str]:
        await self.page.goto(self.LIST_URL, wait_until="domcontentloaded", timeout=45000)
        # Wait for job cards to render — more reliable than networkidle on heavy JS sites
        try:
            await self.page.wait_for_selector("a[href]", timeout=10000)
        except Exception:
            pass
        await self.page.wait_for_timeout(4000)

        html = await self.page.content()
        soup = BeautifulSoup(html, "html.parser")
        self._debug_links(soup, "rikunabi")

        links = []
        for a in soup.select("a[href]"):
            href = a.get("href", "")
            if href and "/n/selection/job_descriptions/" in href:
                full = href if href.startswith("http") else self.BASE_URL + href
                if full not in links:
                    links.append(full)

        return links[:20]

    _debug_detail_done = False

    async def parse_listing(self, url: str) -> JobListing:
        await self.page.goto(url, wait_until="domcontentloaded", timeout=45000)
        try:
            await self.page.wait_for_selector("h1", timeout=10000)
        except Exception:
            pass
        await self.page.wait_for_timeout(3000)

        html = await self.page.content()
        soup = BeautifulSoup(html, "html.parser")

        # Only dump detail debug on the first listing to avoid spam
        if DEBUG and not RikunabiScraper._debug_detail_done:
            self._debug_detail(soup)
            RikunabiScraper._debug_detail_done = True

        def get(*selectors: str) -> str:
            for sel in selectors:
                el = soup.select_one(sel)
                if el:
                    return self._clean(el.get_text())
            return ""

        def find_after_label(*keywords: str) -> str:
            """Find value text that appears after a label containing any of the keywords."""
            for keyword in keywords:
                for label_el in soup.find_all(string=lambda t, k=keyword: t and k in t):
                    parent = label_el.parent
                    # Try next sibling of parent
                    sibling = parent.find_next_sibling()
                    if sibling:
                        text = self._clean(sibling.get_text())
                        if text and len(text) > 1:
                            return text
                    # Try grandparent's next sibling
                    grandparent = parent.parent
                    if grandparent:
                        next_el = grandparent.find_next_sibling()
                        if next_el:
                            text = self._clean(next_el.get_text())
                            if text and len(text) > 1:
                                return text
            return ""

        title       = get("h1")
        company     = get('[class*="companyName"]', '[class*="company-name"]', '[class*="Corp"]')
        location    = find_after_label("勤務地", "勤務場所", "就業場所")
        salary      = find_after_label("給与", "月給", "賃金", "給料")
        deadline    = find_after_label("締切", "応募締切", "エントリー締切")
        description = get("article", "main", '[class*="jobDetail"]', '[class*="description"]')

        return JobListing(
            source=self.source_name,
            url=url,
            title=title,
            company=company,
            location=location,
            salary=salary,
            deadline=deadline,
            description=description[:1500],
        )



# ─────────────────────────────────────────
#  OUTPUT
# ─────────────────────────────────────────
def save_jobs(jobs: list[JobListing]):
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(f"Job Scrape Results — {date.today()}\n")
        f.write(f"Total listings: {len(jobs)}\n\n")
        for job in jobs:
            f.write(job.to_text())
            f.write("\n")
    print(f"\n[done] Saved {len(jobs)} jobs to {OUTPUT_FILE}")


# ─────────────────────────────────────────
#  MAIN
# ─────────────────────────────────────────
async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox"],
        )
        context = await browser.new_context(
            locale="ja-JP",
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
        )

        all_jobs: list[JobListing] = []

        scrapers = [
            RikunabiScraper(await context.new_page()),
        ]

        for scraper in scrapers:
            jobs = await scraper.scrape()
            all_jobs.extend(jobs)

        await browser.close()

    save_jobs(all_jobs)


if __name__ == "__main__":
    asyncio.run(main())
