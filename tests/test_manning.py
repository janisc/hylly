"""Manning's draft (manning.py): the login's check against made-up answers, never the network. The listing, the files and
their links come with their own tests once the probes have shown them (docs/manning-plan.md)."""

from __future__ import annotations

import httpx
import pytest

from hylly import manning
from hylly.logins import AuthError, ShopError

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
