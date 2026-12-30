# SPDX-License-Identifier: GPL-3.0-or-later
"""LiveLib: issues of Russian magazines, recognised from the names their files come under.

Finds an issue on the magazine's series page, because LiveLib's robots.txt excludes its search.
"""
import html
import json
import re
from typing import List, NamedTuple, Optional
from urllib.parse import urljoin

import requests

from cps import logger
from cps.services.Metadata import MetaRecord, MetaSourceInfo, Metadata

log = logger.create()


class Magazine(NamedTuple):
    names: str  # regular expression for the names it is downloaded under
    title: str
    series_url: str  # lists the newest issues first


MAGAZINES = (
    Magazine(r"дилетант|diletant", "Дилетант", "https://www.livelib.ru/pubseries/1641745-zhurnal-diletant"),
)

MONTHS = ("январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь",
          "декабрь")


class Issue(NamedTuple):
    number: Optional[int] = None
    year: Optional[int] = None
    month: Optional[int] = None


def parse_query(query: str):
    """The magazine and issue that a book title such as "Diletant 012027 kinoknight" names, or None."""
    text = (query or "").replace("_", " ").lower()
    for magazine in MAGAZINES:
        start = re.match(rf"\W*(?:журнал\W+)?(?:{magazine.names})(?![^\W\d])", text)
        if not start:
            continue
        rest = text[start.end():]
        # 012027, 04-2026
        if found := re.search(r"(?<!\d)(0[1-9]|1[0-2])[\s.\-]?(20\d\d)(?!\d)", rest):
            return magazine, Issue(year=int(found[2]), month=int(found[1]))
        # 2026'131
        if found := re.search(r"(?<!\d)(20\d\d)\W(\d{3})(?!\d)", rest):
            return magazine, Issue(number=int(found[2]), year=int(found[1]))
        # №133. Январь 2027, as this provider writes it
        if issue := parse_issue(rest):
            return magazine, issue
    return None


def parse_issue(title: str) -> Optional[Issue]:
    """The issue in a title such as "№133. Январь 2027" or "№3 (15). Март 2013" (the 15th since the start)."""
    found = re.search(r"№\s*(\d+)(?:\s*\((\d+)\))?\W+([а-яё]+)\s+(\d{4})", title.lower())
    if not found or found[3] not in MONTHS:
        return None
    return Issue(int(found[2] or found[1]), int(found[4]), MONTHS.index(found[3]) + 1)


def same_issue(wanted: Issue, listed: Issue) -> bool:
    return all(want is None or want == have for want, have in zip(wanted, listed))


class LiveLib(Metadata):
    __name__ = "LiveLib"
    __id__ = "livelib"
    META_URL = "https://www.livelib.ru/"
    HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; calibre-providers)", "Accept-Language": "ru"}

    def search(self, query: str, generic_cover: str = "", locale: str = "en") -> Optional[List[MetaRecord]]:
        parsed = parse_query(query) if self.active else None
        if not parsed:
            return []
        magazine, wanted = parsed

        listed = {}
        for link, title in re.findall(r'<a\b[^>]*\bhref="(/book/\d+[^"/]*)"[^>]*>([^<]+)</a>',
                                      self._get(magazine.series_url)):
            if issue := parse_issue(html.unescape(title)):
                listed[issue] = urljoin(self.META_URL, link)
        if not listed:
            raise ValueError("LiveLib: no issues on the series page, its layout may have changed")

        matches = [(issue, url) for issue, url in listed.items() if same_issue(wanted, issue)]
        if len(matches) != 1:
            log.info("LiveLib: %d issues match %r", len(matches), query)
            return []
        return [self._record(magazine, *matches[0], generic_cover)]

    def _get(self, url: str) -> str:
        response = requests.get(url, headers=self.HEADERS, timeout=(5, 20))
        if response.status_code in (403, 429, 503):
            self._refuse(response.status_code)
        response.raise_for_status()
        response.encoding = "utf-8"
        return response.text

    @staticmethod
    def _refuse(code: int):
        message = f"LiveLib refused the request (HTTP {code}). Try again later."
        try:
            from cps.services.Metadata import ProviderRefused  # NextGen only
        except ImportError:
            raise requests.HTTPError(message) from None
        raise ProviderRefused("rate_limited" if code == 429 else "blocked", message)

    def _record(self, magazine: Magazine, issue: Issue, url: str, generic_cover: str) -> MetaRecord:
        page = self._get(url)
        book = self._book_data(page)
        book_id = re.search(r"/book/(\d+)", url)[1]
        pages = re.search(r"Страниц:\s*(\d+)", page)
        genres = book.get("genre") or []
        image = book.get("image") or {}
        cover = image.get("url", "") if isinstance(image, dict) else image
        # The page links a small cover; the original is next to it under "o", whatever its file name
        cover = re.sub(r"(/boocover/\d+)/\d+x\d+/([^/]+)/[^/]+$", r"\1/o/\2/cover.jpeg", cover)
        paragraphs = [line.strip() for line in (book.get("description") or "").splitlines() if line.strip()]
        month = MONTHS[issue.month - 1].capitalize()
        record = MetaRecord(
            id=book_id,
            title=f"{magazine.title} №{issue.number}. {month} {issue.year}",
            authors=[magazine.title],
            url=url,
            source=MetaSourceInfo(id=self.__id__, description=self.__name__, link=self.META_URL),
            cover=cover or generic_cover,
            description="".join(f"<p>{html.escape(line)}</p>" for line in paragraphs),
            series=magazine.title,
            series_index=issue.number,
            identifiers={"livelib": book_id},
            publisher=(book.get("publisher") or {}).get("name"),
            publishedDate=f"{issue.year}-{issue.month:02d}",
            languages=["Russian"],
            tags=[genres] if isinstance(genres, str) else list(genres),
            confidence_score=1.0,  # found by magazine and issue, not by a similar title
            match_reason=f"{magazine.title}, issue {issue.year}-{issue.month:02d}",
        )
        record.page_count = int(pages[1]) if pages else None  # CWA's MetaRecord has no such field
        return record

    @staticmethod
    def _book_data(page: str) -> dict:
        for block in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', page, re.S):
            data = json.loads(block)
            for entry in data.get("@graph", [data]):
                if entry.get("@type") == "Book":
                    return entry
        raise ValueError("LiveLib: no book data on the page, its layout may have changed")
