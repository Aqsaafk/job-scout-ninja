import sys
from datetime import date
from abc import ABC, abstractmethod
from pathlib import Path
from playwright.async_api import Page
from bs4 import BeautifulSoup
from deep_translator import GoogleTranslator

SEPARATOR = "=" * 80
DEBUG = "--debug" in sys.argv

_translator = GoogleTranslator(source="auto", target="en")


def translate(text: str) -> str:
    """Translate text to English. Returns original text if translation fails or text is empty."""
    if not text or not text.strip():
        return text
    try:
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
            f"SOURCE:       {self.source}\n"
            f"URL:          {self.url}\n"
            f"TITLE:        {self.title}\n"
            f"TITLE [EN]:   {translate(self.title)}\n"
            f"COMPANY:      {self.company}\n"
            f"COMPANY [EN]: {translate(self.company)}\n"
            f"LOCATION:     {self.location}\n"
            f"LOCATION [EN]:{translate(self.location)}\n"
            f"SALARY:       {self.salary}\n"
            f"SALARY [EN]:  {translate(self.salary)}\n"
            f"DEADLINE:     {self.deadline}\n"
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
        title = soup.title.string.strip() if soup.title and soup.title.string else "(no title)"
        body_text = soup.get_text()[:300].replace("\n", " ").strip()
        print(f"\n[DEBUG {label}] Page title: {title}")
        print(f"[DEBUG {label}] Page preview: {body_text}")
        all_hrefs = [a.get("href", "") for a in soup.select("a[href]")]
        unique = sorted(set(h for h in all_hrefs if h and not h.startswith("#")))
        print(f"\n[DEBUG {label}] {len(unique)} unique links found:")
        for href in unique[:60]:
            print(f"  {href}")

    def _debug_detail(self, soup: BeautifulSoup):
        """Run with --debug to find actual class names for structured fields."""
        if not DEBUG:
            return
        keywords = {
            "salary":   ["給与", "月給", "年収", "賃金", "給料", "급여", "월급", "연봉"],
            "location": ["勤務地", "勤務場所", "就業場所", "근무지", "근무장소"],
            "deadline": ["締切", "応募締切", "エントリー締切", "마감", "지원마감"],
        }
        print("\n[DEBUG detail] Searching for field elements:")
        for field, words in keywords.items():
            for el in soup.find_all(True):
                text = el.get_text()
                if any(w in text for w in words) and len(text) < 200:
                    classes = " ".join(el.get("class", []))
                    tag = el.name
                    print(f"  [{field}] <{tag} class='{classes}'> → {text[:80].strip()}")


# ─────────────────────────────────────────
#  OUTPUT
# ─────────────────────────────────────────
def save_jobs(jobs: list[JobListing], output_dir: str = ".") -> str:
    """Save scraped jobs to a dated text file. Returns the output filepath."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    output_file = str(Path(output_dir) / f"jobs_{date.today()}.txt")
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(f"Job Scrape Results — {date.today()}\n")
        f.write(f"Total listings: {len(jobs)}\n\n")
        for job in jobs:
            f.write(job.to_text())
            f.write("\n")
    print(f"\n[done] Saved {len(jobs)} jobs to {output_file}")
    return output_file
