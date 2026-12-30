from pathlib import Path

import pytest
import requests
from cps.services import Metadata as api

from provider import MAGAZINES, Issue, LiveLib, parse_issue, parse_query

FIXTURES = Path(__file__).parent / "fixtures"
SERIES = MAGAZINES[0].series_url
ISSUE_133 = "https://www.livelib.ru/book/1018832047"


@pytest.fixture
def site(requests_mock):
    requests_mock.get(SERIES, text=(FIXTURES / "series.html").read_text("utf-8"))
    requests_mock.get(ISSUE_133, text=(FIXTURES / "issue-133.html").read_text("utf-8"))
    return requests_mock


@pytest.mark.parametrize("name, issue", [
    ("Diletant 012027 kinoknight", Issue(year=2027, month=1)),
    ("Diletant_042026rescuer", Issue(year=2026, month=4)),
    ("Дилетант 04-2026", Issue(year=2026, month=4)),
    ("Дилетант 2026'131", Issue(number=131, year=2026)),
    ("Дилетант №133. Январь 2027 Дилетант", Issue(133, 2027, 1)),
    ('Журнал "Дилетант" №133. Январь 2027', Issue(133, 2027, 1)),
])
def test_names_in_use(name, issue):
    assert parse_query(name)[1] == issue


@pytest.mark.parametrize("name", [
    "", "Дилетант 2012. Избранное", "Дилетантка 012027", "Diletantes 012027", "Emma Jane Austen",
    "Записки дилетанта 012027", "Diletant 132027", "Diletant 1012027",
])
def test_other_books_do_not_reach_the_site(name, requests_mock):
    assert LiveLib().search(name) == []
    assert not requests_mock.called


def test_early_issues_count_through():
    assert parse_issue('Журнал "Дилетант" №3 (15). Март 2013') == Issue(15, 2013, 3)


@pytest.mark.parametrize("name", ["Diletant 012027 kinoknight", "Дилетант 2027'133"])
def test_every_field_of_an_issue(site, name):
    record, = LiveLib().search(name)
    assert record.title == "Дилетант №133. Январь 2027"
    assert record.authors == [record.series] == ["Дилетант"]
    assert record.series_index == 133
    assert record.publishedDate == "2027-01"
    assert record.publisher == "ООО «Образование – 21 век»"
    assert record.tags == ["История", "Периодические издания"]
    assert record.identifiers == {"livelib": "1018832047"}
    assert record.page_count == 96
    assert record.cover == "https://s1.livelib.ru/boocover/1018832047/o/ed5a/cover.jpeg"
    assert record.description.startswith('<p>Главная тема &quot;Дилетанта&quot; в январе - АЙВЕНГО</p><p>')
    assert record.description.endswith("кроссворд и многое другое.</p>")
    assert (record.confidence_score, record.match_reason) == (1.0, "Дилетант, issue 2027-01")
    assert site.call_count == 2


@pytest.mark.parametrize("name", ["Diletant 022027 kinoknight", "Дилетант 2026'133"])
def test_an_issue_that_is_not_listed_gives_nothing(site, name):
    assert LiveLib().search(name) == []


def test_inactive(requests_mock):
    provider = LiveLib()
    provider.set_status(False)
    assert provider.search("Diletant 012027") == []


@pytest.mark.parametrize("code, status", [(403, "blocked"), (429, "rate_limited"), (503, "blocked")])
def test_a_refusal_is_a_failure(requests_mock, code, status):
    requests_mock.get(SERIES, status_code=code)
    refused = getattr(api, "ProviderRefused", requests.HTTPError)
    with pytest.raises(refused) as error:
        LiveLib().search("Diletant 012027")
    if refused is not requests.HTTPError:
        assert error.value.status == status


@pytest.mark.parametrize("series, issue", [("<html></html>", ""), (None, "<html></html>")])
def test_a_changed_page_is_a_failure(site, series, issue):
    if series is not None:
        site.get(SERIES, text=series)
    site.get(ISSUE_133, text=issue)
    with pytest.raises(ValueError):
        LiveLib().search("Diletant 012027")
