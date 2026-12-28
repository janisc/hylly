"""Manning (manning.py), against made-up answers, never the network: the login's check, the dashboard's list read into
its books, one format of each, an early-access book's version, and a download through the core from start to end."""

from __future__ import annotations

import httpx
import pytest

from hylly import download, manning
from hylly.logins import AuthError, ShopError

REAL_MANNING, REAL_DOWNLOADER = manning.Manning, download.Downloader  # as they are, before a test stands in for them

COOKIE = "made-up-session-0123456789"
LISTING = ('<div class="row"><div class="col product-data-column"><div class="product-title">Lantern Wolf in Action'
           '</div><a href="/dashboard/download?productId=101&amp;downloadFormat=EPUB">epub</a></div>'
           '<div class="col product-data-column"><div class="product-title">Moonwake Patterns</div>'
           '<div class="meap-last-updated">version: 3, last updated: 2026-11-02</div></div></div>')


def checked(answer) -> int:
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    real = manning.Manning
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(manning, "Manning", lambda session, **k: real(session, transport=httpx.MockTransport(handler), **k))
        try:
            return manning.check_cookie(COOKIE)
        finally:
            assert len(seen) == 1  # asked once
            request = seen[0]
            assert request.url.host == "www.manning.com" and request.url.path == "/dashboard/getLicensesAjax"
            assert f"JSESSIONID={COOKIE}" in request.headers["cookie"] and request.headers["x-requested-with"] == "XMLHttpRequest"
            assert request.headers["user-agent"].startswith("hylly/")


def test_a_java_session_s_id_is_long_enough_for_a_manning_login():
    """Manning's JSESSIONID is a Java session's id, 32 characters as a rule: far shorter than the 60 other shops'
    cookies are held to, so it's taken, with name= and a ; pasted around it too; random clipboard text still isn't."""
    from hylly import logins

    assert logins.usable("0123456789ABCDEF0123456789ABCDEF", "manning") == "0123456789ABCDEF0123456789ABCDEF"
    assert logins.usable("JSESSIONID=0123456789ABCDEF0123456789ABCDEF;", "manning") == "0123456789ABCDEF0123456789ABCDEF"
    for text in ("hello there", "0123456789ab", "two words 0123456789ABCDEF0123456789"):
        with pytest.raises(AuthError):
            logins.usable(text, "manning")


def test_the_login_s_check_counts_the_books_of_the_dashboard_s_list():
    assert checked(lambda request: httpx.Response(200, text=LISTING)) == 2
    assert checked(lambda request: httpx.Response(200, text="<div>No products yet</div>")) == 0


@pytest.mark.parametrize("answer", [
    lambda request: httpx.Response(303, headers={"location": "https://login.manning.com/login?service=x"}),
    lambda request: httpx.Response(302, headers={"location": "https://login.manning.com/login"}),
    lambda request: httpx.Response(200, text='<form id="fm1"><input id="password" type="password" name="password"></form>'),
])
def test_a_cookie_manning_doesn_t_take_is_said_so_without_the_cookie(answer):
    """Sent to the sign-in page, or given it in the list's place: the cookie wasn't taken (AuthError), and the
    message says what to do, never the cookie itself."""
    with pytest.raises(AuthError) as e:
        checked(answer)
    assert "hylly login manning" in str(e.value) and COOKIE not in str(e.value)


def test_another_answer_is_manning_s_own_trouble_and_names_no_address():
    with pytest.raises(ShopError) as e:
        checked(lambda request: httpx.Response(302, headers={"location": "https://elsewhere.example/x"}))
    assert "Hylly may need an update" in str(e.value) and "example" not in str(e.value)  # no address
    with pytest.raises(ShopError) as e:
        checked(lambda request: httpx.Response(500))
    assert "500" in str(e.value) and "getLicensesAjax" not in str(e.value)


# ---- the list, the format, the version: made-up books (helpers.MANNING_BOOKS) ------------------------------------------

def test_the_dashboard_s_list_is_read_into_its_books_and_their_formats():
    """Each row a book with its product id, title, who wrote it (a free e-book's "With chapters selected by" taken off),
    its cover and the formats its links offer; an early-access book's version. A video course is no book."""
    from helpers import manning_listing

    items, unreadable = manning.parse_listing(manning_listing())
    assert unreadable == [] and [i.key for i in items] == [101, 102, 103, 104]
    wolf, moon, lanterns, quiet = items
    assert (wolf.title, wolf.authors, wolf.formats, wolf.version) == ("Lantern Wolf in Action", "Ann Writer and Cy Maker",
                                                                      ["EPUB", "PDF", "KINDLE"], "")
    assert wolf.cover == "https://images.manning.example/101.png"
    assert moon.version == "3" and lanterns.authors == "Ann Writer" and quiet.formats == ["KINDLE"]


def test_a_row_that_can_t_be_read_is_said_so_and_the_others_are_read():
    from helpers import manning_listing, manning_row

    page = manning_listing() + manning_row(0, "", "Nobody", "", ["PDF"]).replace("productId=0", "productId=x")
    page += manning_row(201, "", "Eve Designer", "", ["PDF"])  # no title
    items, unreadable = manning.parse_listing(page)
    assert len(items) == 4 and unreadable == [("x", ""), ("201", "")]
    assert manning.parse_listing("<html>Something else</html>") == ([], [])


def test_each_book_comes_in_one_format_the_best_by_your_lists_and_never_as_a_kindle_file():
    """A tech book is read on the e-reader: its list puts EPUB first, so the EPUB of a book offered as EPUB and PDF,
    the PDF of one offered as PDF alone, and nothing of one offered only as a Kindle file, whose kind (MOBI, AZW3, KFX)
    isn't known before it comes. Each file is named by its title, its folder by who wrote it, its publisher Manning."""
    from helpers import manning_listing

    titles = manning.titles_of(manning.parse_listing(manning_listing())[0])
    assert [[(f.key, f.name) for f in t.files] for t in titles] == [
        [("EPUB", "Lantern Wolf in Action.epub")], [("EPUB", "Moonwake Patterns.epub")],
        [("PDF", "Exploring Lanterns.pdf")], []]
    assert {t.by for t in titles} == {"Manning Publications"} and titles[0].under == "Ann Writer and Cy Maker"
    assert titles[1].record == {"listed_version": "3"} and titles[0].record == {}
    assert titles[0].found == "tech" and titles[0].details == {"cover": "https://images.manning.example/101.png"}


def test_an_early_access_book_s_new_version_or_its_finished_book_is_a_changed_file():
    f = manning.File(key="EPUB", name="Moonwake Patterns.epub", ext="epub", version="3")
    assert f.current({"listed_version": "3"}) and not f.current({"listed_version": "2"}) and not f.current({})
    done = manning.File(key="EPUB", name="Moonwake Patterns.epub", ext="epub")
    assert done.current({}) and not done.current({"listed_version": "3"})  # the finished book after early access


# ---- through the core: a download from start to end, against the made-up site ------------------------------------------

def run(monkeypatch, tmp_path, *argv, site=None):
    """hylly manning download, as a person runs it, against the made-up site (helpers.ManningSite): its exit code
    (0 for none), the site and the file host's requests."""
    import functools

    from hylly import cli
    from helpers import MANNING_COOKIE, ManningSite

    site = site or ManningSite()
    asked = []

    def handler(request):
        asked.append(request)
        return site.handler(request)

    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(manning, "Manning", lambda session: REAL_MANNING(session, transport=transport, delay=0))
    monkeypatch.setattr(download, "Downloader", functools.partial(REAL_DOWNLOADER, transport=transport, backoff=0))
    monkeypatch.setattr(cli, "_check_space", lambda root, need: None)
    monkeypatch.setenv("HYLLY_MANNING_SESSION", MANNING_COOKIE)
    try:
        cli.main(["manning", "download", "--library", str(tmp_path), *argv])
        code = 0
    except SystemExit as e:
        code = e.code or 0
    return code, site, asked


def records(tmp_path) -> dict:
    return {e["path"]: e for e in download.Manifest(tmp_path, "manning").entries.values()}


def test_a_run_files_each_book_by_who_wrote_it_checked_by_s3_s_md5(tmp_path, monkeypatch, capsys):
    import hashlib

    from helpers import MANNING_BOOKS

    code, site, asked = run(monkeypatch, tmp_path)
    assert code == 0, capsys.readouterr()
    found = records(tmp_path)
    assert sorted(found) == ["manning/Ann Writer and Cy Maker/Lantern Wolf in Action/Lantern Wolf in Action.epub",
                             "manning/Ann Writer/Exploring Lanterns/Exploring Lanterns.pdf",
                             "manning/Eve Designer/Moonwake Patterns/Moonwake Patterns.epub"]
    moon = found["manning/Eve Designer/Moonwake Patterns/Moonwake Patterns.epub"]
    assert moon["listed_version"] == "3" and moon["md5_source"] == "cdn" and moon["md5_ok"] is True
    assert moon["md5"] == hashlib.md5(MANNING_BOOKS[102][3]["EPUB"]).hexdigest() and moon["shop_id"] == "manning:102:EPUB"
    assert MANNING_COOKIE_NOT_SENT_TO_S3(asked)
    code, _, again = run(monkeypatch, tmp_path)
    assert code == 0 and [r.url.path for r in again] == ["/dashboard/getLicensesAjax"]  # the list alone: nothing to fetch


def MANNING_COOKIE_NOT_SENT_TO_S3(asked) -> bool:
    """The session's cookie goes to www.manning.com alone, never to the file host."""
    from helpers import MANNING_COOKIE

    return all(MANNING_COOKIE not in r.headers.get("cookie", "") for r in asked if r.url.host.endswith("amazonaws.com"))


def test_a_new_early_access_version_is_fetched_with_update_and_the_old_one_kept(tmp_path, monkeypatch, capsys):
    from helpers import MANNING_BOOKS, ManningSite

    run(monkeypatch, tmp_path)
    books = dict(MANNING_BOOKS)
    title, wrote, _, files = books[102]
    books[102] = (title, wrote, "4", {**files, "EPUB": files["EPUB"] + b" and a new chapter"})
    capsys.readouterr()
    code, _, _ = run(monkeypatch, tmp_path, "--dry-run", site=ManningSite(books))
    assert code == 0 and "Changed on Manning: 1 file (run with --update to fetch them)" in capsys.readouterr().out
    code, _, asked = run(monkeypatch, tmp_path, "--update", site=ManningSite(books))
    path = "manning/Eve Designer/Moonwake Patterns/Moonwake Patterns.epub"
    assert code == 0 and records(tmp_path)[path]["listed_version"] == "4"
    assert (tmp_path / path).read_bytes() == books[102][3]["EPUB"]
    assert [p.name for p in (tmp_path / "superseded").rglob("*.epub")] == ["Moonwake Patterns.epub"]


def test_a_file_manning_no_longer_has_fails_alone_and_a_refused_s3_link_is_asked_for_again(tmp_path, monkeypatch, capsys):
    from helpers import ManningSite
    from hylly import exits

    site = ManningSite()
    site.gone, site.expired_once = {103}, {101}
    code, _, asked = run(monkeypatch, tmp_path, site=site)
    assert code == exits.PARTLY
    assert sorted(p.rsplit("/", 1)[1] for p in records(tmp_path)) == ["Lantern Wolf in Action.epub", "Moonwake Patterns.epub"]
    links = [r for r in asked if r.url.path == "/dashboard/download" and r.url.params["productId"] == "101"]
    assert len(links) == 2  # a fresh one after S3 refused the first
    assert "Exploring Lanterns" in (tmp_path / "state" / "manning" / "failures.csv").read_text(encoding="utf-8-sig")


def test_manning_s_429_is_waited_out_through_its_session(tmp_path, monkeypatch, capsys):
    from helpers import ManningSite

    site, told = ManningSite(), []
    plain = site.handler

    def busy_once(request):
        if request.url.path == "/dashboard/getLicensesAjax" and not told:
            told.append(1)
            return httpx.Response(429, headers={"retry-after": "0"})
        return plain(request)

    site.handler = busy_once
    code, _, asked = run(monkeypatch, tmp_path, site=site)
    assert code == 0 and told and len(records(tmp_path)) == 3


def test_a_cookie_that_runs_out_stops_the_run_and_says_to_log_in_again_without_the_cookie(tmp_path, monkeypatch, capsys):
    from helpers import MANNING_COOKIE, ManningSite
    from hylly import exits

    site = ManningSite()
    site.logged_in = False
    code, _, _ = run(monkeypatch, tmp_path, site=site)
    said = capsys.readouterr()
    assert code == exits.LOGIN and "hylly login manning" in said.err and MANNING_COOKIE not in said.out + said.err
    assert not (tmp_path / "manning").exists()
