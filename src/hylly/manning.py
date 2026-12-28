"""Manning (manning.com): the books in your Manning account's dashboard. A first draft, for the login and the probes:
only the cookie's check works yet (check_cookie); the listing and the files come once the probes have shown them.

How the site works (desk research, 2026-12-28; nothing tried against an account yet):
- Sign-in is Manning's own CAS server, login.manning.com, which has a reCAPTCHA on its page: Hylly never signs in
  itself. After it, www.manning.com keeps the session in its JSESSIONID cookie (a Java session cookie, HttpOnly, with
  no expiry of its own: it lasts as long as the server keeps the session, to be measured). The CAS server's own TGC
  cookie is likely tied to the browser that got it, so it isn't the login here.
- Not signed in, a dashboard address answers 303 to login.manning.com (seen 2026-12-28 without a cookie).
- The dashboard page is a shell; its own script loads the list from dashboard/getLicensesAjax (books only, newest
  first), with the header X-Requested-With: XMLHttpRequest: HTML, every item in one answer, no pages. Each book is a
  div.product-data-column with its title (.product-title), a link per format offered
  (dashboard/download?productId=N&downloadFormat=PDF, EPUB, KINDLE or EPUB3) and, for an early-access (MEAP) book,
  its version and the day it was last updated (.meap-last-updated). Video courses and liveProjects have no format
  links. (From an open-source downloader's parser, iliyan-s-petkov/Manning-Publications-Ebooks-Downloader, 2026.)
- A file: dashboard/download?productId=N&downloadFormat=FMT. Unknown yet: whether it redirects to a file host, how
  long such a link works, a range, the exact length and an ETag. No checksum is listed.
- Gently: the same downloader waits two seconds between downloads and warns that fast requests can get an address
  blocked for a while, so this asks every two seconds.
"""

from __future__ import annotations

import re

import httpx

from .logins import SITES, AuthError, ShopError
from .shopsession import TRIES, ShopSession

BASE_URL = "https://www.manning.com"
COOKIE_DOMAIN = "www.manning.com"
SIGN_IN = "login.manning.com"  # where a request without a session is sent
LISTING = "/dashboard/getLicensesAjax?isDropboxIntegrated=&order=lastUpdated&sort=desc&filter=book"
PACE = 2.0  # seconds between requests
BOOK = re.compile(r'<div[^>]*class="[^"]*\bproduct-data-column\b')
SIGN_IN_FORM = re.compile(r'<input[^>]*type="password"', re.IGNORECASE)
EXPIRED = ("Manning did not accept the cookie ({what} sent you to its sign-in page). Sign in on manning.com, copy a "
           "fresh JSESSIONID value from www.manning.com and run 'hylly login manning' again.")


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
        if r.status_code in (301, 302, 303, 307):  # sent to sign in: the session isn't there (any other: said so)
            where = httpx.URL(r.headers.get("location", "")).host
            if where == SIGN_IN or not where:
                raise AuthError(EXPIRED.format(what=what))
            raise ShopError(f"Manning sent {what} elsewhere (HTTP {r.status_code}): Hylly may need an update.",
                            r.status_code)
        if r.status_code >= 400:  # not raise_for_status: its message would have the address
            raise ShopError(f"Manning answered HTTP {r.status_code} for {what}.", r.status_code)
        return r.text

    def listing(self) -> str:
        """The dashboard's list of your books, as its own page loads it: one answer, every book."""
        return self._get(LISTING, "your dashboard's list")


def check_cookie(session: str) -> int:
    """For 'hylly login manning': how many items the dashboard's list has, or AuthError when the cookie isn't
    accepted. Asked once: no answer is said at once."""
    with Manning(session, delay=0, tries=1) as m:
        page = m.listing()
    if SIGN_IN_FORM.search(page):  # its sign-in page itself, answered in the list's place
        raise AuthError(EXPIRED.format(what="your dashboard's list"))
    return len(BOOK.findall(page))


class Library:
    """Manning on the shops' core (shopping.py): not built yet. The login and its check come first, then the probes
    (docs/manning-plan.md); the listing, the files and their links follow from what those show."""

    def __init__(self, session: str):
        self.m = Manning(session)
        self.unreadable: list[tuple[str, str]] = []

    def __enter__(self) -> Library:
        return self

    def __exit__(self, *exc) -> None:
        self.m.__exit__(*exc)

    def check(self) -> None:
        self.m.listing()

    def titles(self, progress=None) -> list:
        raise ShopError("Manning's download isn't built yet: only 'hylly login manning' works so far.")

    def link(self, title, file) -> str:
        raise ShopError("Manning's download isn't built yet.")
