import httpx
import pytest

from thesis.config import Settings
from thesis.data import sec


def client(tmp_path, handler):
    settings = Settings("t@example.com", "", "m", "d", 8192, tmp_path)
    return sec.SecClient(settings, transport=httpx.MockTransport(handler))


def test_identifies_itself_and_caches(tmp_path):
    seen = []

    def handler(request):
        seen.append(request.headers["user-agent"])
        return httpx.Response(200, text="ok")

    c = client(tmp_path, handler)
    assert c.get_text("https://x/a") == c.get_text("https://x/a") == "ok"
    assert len(seen) == 1 and "t@example.com" in seen[0]


def test_stale_cache_is_used_when_the_sec_is_down(tmp_path, monkeypatch):
    monkeypatch.setattr(sec.time, "sleep", lambda s: None)
    state = {"up": True}
    c = client(tmp_path, lambda r: httpx.Response(200 if state["up"] else 503, text="v1"))
    c.get_text("https://x/a")
    state["up"] = False
    assert c.get_text("https://x/a", max_age_s=0) == "v1"
    with pytest.raises(sec.SecError, match="503"):
        c.get_text("https://x/b")


def test_missing_contact_email_is_explained():
    with pytest.raises(RuntimeError, match="SEC_CONTACT_EMAIL"):
        _ = Settings("", "", "m", "d", 1, None).sec_user_agent
