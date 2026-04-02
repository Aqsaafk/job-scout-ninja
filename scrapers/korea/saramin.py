from scrapers.base import BaseScraper, JobListing


class SaraminScraper(BaseScraper):
    """
    Scraper for Saramin (사람인), South Korea's leading job board.
    Site: https://www.saramin.co.kr

    TODO: Implement get_listing_urls() and parse_listing().
          Reference: https://www.saramin.co.kr/zf_user/jobs/list/job-category
    """

    source_name = "saramin"
    BASE_URL    = "https://www.saramin.co.kr"
    LIST_URL    = "https://www.saramin.co.kr/zf_user/jobs/list/job-category"

    async def get_listing_urls(self) -> list[str]:
        raise NotImplementedError(
            "SaraminScraper.get_listing_urls() is not yet implemented. "
            "See scrapers/korea/saramin.py for implementation guidance."
        )

    async def parse_listing(self, url: str) -> JobListing:
        raise NotImplementedError(
            "SaraminScraper.parse_listing() is not yet implemented. "
            "See scrapers/korea/saramin.py for implementation guidance."
        )
