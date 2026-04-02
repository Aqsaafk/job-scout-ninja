from bs4 import BeautifulSoup
from scrapers.base import BaseScraper, JobListing, DEBUG


class RikunabiScraper(BaseScraper):
    """Scraper for Rikunabi (リクナビ), Japan's leading new-graduate job board."""

    source_name = "rikunabi"
    BASE_URL    = "https://job.rikunabi.com"
    LIST_URL    = "https://job.rikunabi.com/n/?mode=selection"

    async def get_listing_urls(self) -> list[str]:
        await self.page.goto(self.LIST_URL, wait_until="domcontentloaded", timeout=45000)
        try:
            await self.page.wait_for_selector("a[href]", timeout=10000)
        except Exception:
            pass
        # Wait for JS-rendered job cards to fully render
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
                    sibling = parent.find_next_sibling()
                    if sibling:
                        text = self._clean(sibling.get_text())
                        if text and len(text) > 1:
                            return text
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
