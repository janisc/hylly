"""Manning (manning.com): the books in your Manning account's dashboard, bought there or from its free e-books page.

How the site works (2026-12-28, against an account holding one free e-book; what that couldn't show is marked so):
- Sign-in is Manning's own CAS server, login.manning.com, whose page has a reCAPTCHA: Hylly never signs in itself.
  After it, www.manning.com keeps the session in its JSESSIONID cookie (32 characters, HttpOnly, with no expiry of its
  own: it lasts as long as Manning keeps the session, which ends after a while without use: one was refused about an
  hour and a half after it was saved; the browser gets a new one by itself at its next click on the site, signing in
  again through the CAS server). Not signed in, the dashboard answers 303 to login.manning.com.
  The CAS server's own TGC cookie is likely tied to the browser that got it, so it isn't the login here.
- The dashboard page is a shell; its own script loads the list from dashboard/getLicensesAjax?order=purchaseDate&
  sort=desc&filter=all with the header X-Requested-With: XMLHttpRequest, as LISTING asks: HTML, every item in one
  answer, no pages. Each item is a tr.license-row, marked is-book, is-meap and is-video, with its title
  (.product-title, and the cell's data-sort), who wrote it (.product-authorship: "With chapters selected by ..." for a
  free e-book), its cover (img data-src), its page (/books/<slug>) and a link per format offered:
  dashboard/download?productId=N&downloadFormat=PDF, EPUB, EPUB3 or another format. No date, size or checksum is listed.
- A free e-book requested on manning.com/free-ebooks comes into the dashboard as PDF only.
- A file's link answers 302 to a signed Amazon S3 link (bucket manning-stamped: each copy made for the account when
  it is first asked for), which gives the exact length, an ETag that is the file's MD5, and ranges. The file's name
  comes only in S3's Content-Disposition, so Hylly names it by its title.
- Not seen on this account, from an open-source downloader's parser (iliyan-s-petkov/Manning-Publications-Ebooks-
  Downloader, 2026): EPUB, EPUB3 and the other formats' links, and an early-access (MEAP) book's version, in .meap-last-updated
  ("version: 5, last updated: 2026-09-14"). Video courses and liveProjects have no format links, and are left out.
- Gently: the same downloader waits two seconds between downloads and warns that fast requests can get an address
  blocked for a while, so this asks every two seconds.

On the shops' core (shopping.py): its own is the session, the list read into titles, one file of each (the best of the
formats it offers by your [download] lists, PDF or EPUB: a file of another format is never taken, as its kind isn't
known before it comes and the same book's EPUB or PDF is there), an early-access book's version as what tells a changed file, and the link.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx

from . import shopping
from .logins import SITES, AuthError, ShopError
from .shopsession import TRIES, ShopSession

BASE_URL = "https://www.manning.com"
COOKIE_DOMAIN = "www.manning.com"
SIGN_IN = "login.manning.com"  # where a request without a session is sent
FILES = ".amazonaws.com"  # where Manning keeps the files, Amazon S3: a file's link leads there, nowhere else
LISTING = "/dashboard/getLicensesAjax?isDropboxIntegrated=&order=purchaseDate&sort=desc&filter=all"
DOWNLOAD = "/dashboard/download"
PACE = 2.0  # seconds between requests
PUBLISHER = "Manning Publications"
# The formats a title is offered in, as the dashboard's links name them, and what each is saved as: any other format is
# none of them, its kind not known before it comes. EPUB before EPUB 3, which wins a tie
FORMATS = {"EPUB": ("epub", "EPUB"), "EPUB3": ("epub", "EPUB 3"), "PDF": ("pdf", "PDF")}

BOOK = re.compile(r'<div[^>]*class="[^"]*\bproduct-data-column\b')  # an item of the list, for the login's count
ROW = re.compile(r'<tr\b([^>]*\bclass="[^"]*\blicense-row\b[^>]*)>(.*?)</tr>', re.IGNORECASE | re.DOTALL)
FLAG = re.compile(r'\b(is-meap|is-book|is-video)="(\w+)"', re.IGNORECASE)
TITLE = re.compile(r'class="product-title"[^>]*>([^<]*)', re.IGNORECASE)
SORTED_AS = re.compile(r'class="product-title-column"[^>]*\bdata-sort="([^"]*)"', re.IGNORECASE)
AUTHORS = re.compile(r'class="product-authorship"[^>]*>([^<]*)<', re.IGNORECASE)
COVER = re.compile(r'<img[^>]*class="[^"]*\bproduct-cover-image\b[^"]*"[^>]*?\b(?:data-src|src)="([^"]+)"', re.IGNORECASE)
LINK = re.compile(r'href="(/dashboard/download\?[^"]+)"', re.IGNORECASE)
VERSION = re.compile(r'class="[^"]*\bmeap-last-updated\b[^"]*"[^>]*>(.*?)</', re.IGNORECASE | re.DOTALL)
SIGN_IN_FORM = re.compile(r'<input[^>]*type="password"', re.IGNORECASE)
WROTE = re.compile(r"^(?:with chapters selected by|edited by|selected by|by)\s+", re.IGNORECASE)
EXPIRED = ("Manning did not accept the cookie ({what} sent you to its sign-in page). Sign in on manning.com, copy a "
           "fresh JSESSIONID value from www.manning.com and run 'hylly login manning' again.")


def _text(raw: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", raw)).split())


@dataclass
class File(shopping.File):
    """One of a title's files: the one format of it a download takes (Library.titles), named by its title."""
    ext: str = ""  # what it is saved as (FORMATS)
    version: str = ""  # an early-access book's version as the dashboard says it; "" for a finished one

    def current(self, entry: dict) -> bool:
        """Whether the file downloaded as entry is the one listed now: the same early-access version, or both finished
        (shopping._same). A new version, or the finished book after early access, is a changed file (--update)."""
        return (entry.get("listed_version") or "") == self.version


@dataclass
class Item:
    """One item of the dashboard's list as it reads."""
    key: int
    title: str
    authors: str
    cover: str
    version: str
    formats: list[str]  # the format codes its links offer, as listed


def parse_listing(page: str) -> tuple[list[Item], list[tuple[str, str]]]:
    """The dashboard's list: its books, each with the formats offered, and the rows with links that couldn't be read
    ((the product id or "", the title or "")). A video course or liveProject (is-video, or no download link) is no book."""
    items, unreadable = [], []
    for attrs, body in ROW.findall(page):
        flags = {k.lower(): v.lower() for k, v in FLAG.findall(attrs)}
        links = LINK.findall(body)
        if flags.get("is-video") == "true" or not links:
            continue
        title = _text((TITLE.search(body) or SORTED_AS.search(body) or re.match("()", "")).group(1))
        ids, formats = set(), []
        for link in links:
            query = parse_qs(urlsplit(html.unescape(link)).query)
            ids.update(query.get("productId", []))
            code = (query.get("downloadFormat") or [""])[0].upper()
            if code and code not in formats:
                formats.append(code)
        key = next(iter(ids)) if len(ids) == 1 else ""
        if not title or not key.isdigit():
            unreadable.append((key, title))
            continue
        authors = WROTE.sub("", _text((AUTHORS.search(body) or re.match("()", "")).group(1)))
        cover = (COVER.search(body) or re.match("()", "")).group(1)
        version = _text((VERSION.search(body) or re.match("()", "")).group(1)) if flags.get("is-meap") == "true" else ""
        number = re.search(r"version\D{0,3}(\d+)", version, re.IGNORECASE)
        items.append(Item(int(key), title, authors, html.unescape(cover) if cover.startswith("https://") else "",
                          number.group(1) if number else version, formats))
    return items, unreadable


def titles_of(items: list[Item]) -> list[shopping.Title]:
    """Each book as the shops' core takes it: its one file, the best of the formats offered by your [download] lists
    for its kind (plan.choose); a book offered in none of FORMATS (another format alone) has none. Who made it, as the
    catalog's publisher, is Manning; its folder, under the shop's, who wrote it (Title.under). An early-access book's
    version is kept in its records (listed_version), to tell a new one by (File.current)."""
    from .plan import choose

    out = []
    for it in items:
        offered = [File(key=code, name=f"{it.title}.{FORMATS[code][0]}", label=FORMATS[code][1],
                        ext=FORMATS[code][0], version=it.version) for code in it.formats if code in FORMATS]
        t = shopping.Title(key=it.key, name=it.title, by=PUBLISHER, files=offered, under=it.authors,
                           details={"cover": it.cover} if it.cover else {},
                           record={"listed_version": it.version} if it.version else {})
        if offered:
            kind = shopping.kind_found("manning", t)  # by every format offered, as Humble's
            t.files = [choose(kind, offered)[0]]
        out.append(t)
    return out


class Manning:
    """A signed-in session, a request every two seconds (PACE), asked again after network trouble, 429 and 5xx."""

    def __init__(self, session: str, transport: httpx.BaseTransport | None = None, delay: float = PACE,
                 backoff: float = 2.0, tries: int = TRIES):
        jar = httpx.Cookies()  # a jar: it keeps what the site sets as it goes
        jar.set(SITES["manning"][0], session, domain=COOKIE_DOMAIN)
        self.session = ShopSession("Manning", BASE_URL, pace=delay, backoff=backoff, tries=tries, transport=transport,
                                   cookies=jar, headers={"X-Requested-With": "XMLHttpRequest"})

    def __enter__(self) -> Manning:
        return self

    def __exit__(self, *exc) -> None:
        self.session.close()

    def _get(self, path: str, what: str) -> str:
        r = self.session.request("GET", path)
        if r.status_code in (301, 302, 303, 307, 308):  # sent to sign in: the session isn't there (any other: said so)
            where = httpx.URL(r.headers.get("location", "")).host
            if where == SIGN_IN or not where:
                raise AuthError(EXPIRED.format(what=what))
            raise ShopError(f"Manning sent {what} elsewhere (HTTP {r.status_code}): Hylly may need an update.",
                            r.status_code)
        if r.status_code >= 400:  # not raise_for_status: its message would have the address
            raise ShopError(f"Manning answered HTTP {r.status_code} for {what}.", r.status_code)
        if SIGN_IN_FORM.search(r.text):  # its sign-in page itself, answered in the list's place
            raise AuthError(EXPIRED.format(what=what))
        return r.text

    def listing(self) -> str:
        """The dashboard's list of your books, as its own page loads it: one answer, every book."""
        return self._get(LISTING, "your dashboard's list")

    def file_link(self, key: int, code: str) -> str:
        """A fresh link to a book's file in one format: the dashboard's download answers with a redirect to it, on
        Amazon S3 (FILES), over https; anywhere else isn't followed (a ShopError). Sent to the sign-in page instead, the
        cookie wasn't accepted (AuthError). Any other answer is about this one file: a ShopError with the status. The
        link is signed: no message has it."""
        r = self.session.request("GET", DOWNLOAD, params={"productId": key, "downloadFormat": code})
        status, location = r.status_code, r.headers.get("location", "")
        if status in (301, 302, 303, 307, 308) and location:
            try:
                where = urlsplit(location)
            except ValueError:
                raise ShopError("Manning sent a file's download to an address that can't be read.", status) from None
            host = where.hostname or COOKIE_DOMAIN  # an address without a host is on Manning's own site
            if host == SIGN_IN:
                raise AuthError(EXPIRED.format(what="a file's download"))
            if host.endswith("manning.com"):
                raise ShopError("Manning sent a file's download to one of its own pages instead of the file.", status)
            if where.scheme != "https" or not host.endswith(FILES):
                raise ShopError("Manning sent a file's download to another site than the one it keeps its files on, so it "
                                "wasn't followed: Hylly may need an update.", status)
            return location
        if status == 429 or status >= 500:
            raise ShopError(f"Manning answered HTTP {status} when asked for a file's download link. Try again later.", status)
        if status >= 400:
            raise ShopError(f"Manning answered HTTP {status} when asked for a file's download link.", status)
        raise ShopError(f"Manning sent no link to a file (HTTP {status}).", status)


def check_cookie(session: str) -> int:
    """For 'hylly login manning': how many items the dashboard's list has, or AuthError when the cookie isn't
    accepted. Asked once: no answer is said at once."""
    with Manning(session, delay=0, tries=1) as m:
        return len(BOOK.findall(m.listing()))


# ---- for the shops' core ------------------------------------------------------------------

REFUSALS = (401, 403)  # Manning turning a file's link request away


class Library:
    """Manning on the shops' core (shopping.py): its three things, by its web session. What is downloaded, where it
    goes, its records and its snapshot are the core's, as for every shop on it."""

    refused = "401, 403 or 429"  # what a run of its counts as turned away, in the words of a run they stop

    def __init__(self, session: str):
        self.m = Manning(session)
        self.unreadable: list[tuple[str, str]] = []

    def __enter__(self) -> Library:
        return self

    def __exit__(self, *exc) -> None:
        self.m.__exit__(*exc)

    def check(self) -> None:
        """Nothing of its own: the cookie is checked by the list titles reads (AuthError), as asking for it twice would
        be a request more."""

    def titles(self, progress=None) -> list:
        items, self.unreadable = parse_listing(self.m.listing())
        if progress:
            progress(len(items))
        return titles_of(items)

    def link(self, title, file) -> str:
        """A fresh link to the file (Manning.file_link), right before its download. Turned away (REFUSALS), it is
        download.Refused, as the downloads count a refusal: so a session that runs out mid-run stops the run after a
        few files, not after a request for every one."""
        from .download import Refused

        try:
            return self.m.file_link(title.key, file.key)
        except ShopError as e:
            if e.status in REFUSALS:
                raise Refused(str(e)) from None
            raise
