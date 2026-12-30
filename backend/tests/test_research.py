"""Books, videos and MDN with only the network replaced, so the code around each search really runs."""
import httpx
import pytest

from app import agent, providers, research


class Web:
    def __init__(self):
        self.asked = []

    def __call__(self, url, **kw):
        params = kw.get("params") or {}
        self.asked.append((url, params))
        body = {}
        if "googleapis.com/books" in url:
            body = {"items": [{"volumeInfo": {"title": "Photosynthesis explained", "authors": ["A. Leaf"], "publishedDate": "2020-01"}},
                              {"volumeInfo": {"title": "Cooking for two", "authors": ["B. Pan"]}}]}
        elif "/oembed" in url:
            title = {"a" * 11: "Photosynthesis for students", "b" * 11: "Photosynthesis in Hindi", "c" * 11: "La fotosíntesis explicada"}[params["url"][-11:]]
            body = {"title": title, "author_name": "Channel"}
        elif "youtube.com/results" in url:
            return self.reply(url, text="".join(f'"videoId":"{x * 11}"' for x in "abc"))
        elif url.endswith("/search"):
            body = {"documents": [{"title": "Array", "summary": "Sort an array", "mdn_url": "/en-US/docs/Array"}]}
        elif url.endswith("index.json"):
            body = {"doc": {"title": "Array", "body": [{"value": {"content": "<p>" + "An array holds items and can sort them. " * 20 + "</p>"}}]}}
        return self.reply(url, json=body)

    @staticmethod
    def reply(url, **kw):
        return httpx.Response(200, request=httpx.Request("GET", url), **kw)


@pytest.fixture
def web(monkeypatch):
    fake = Web()
    monkeypatch.setattr(research, "_get", fake)
    return fake


def test_books_are_matched_to_the_topic(web):
    books, name = research.find_books("Photosynthesis", [])
    assert [b["title"] for b in books] == ["Photosynthesis explained"] and name == "Google Books"
    assert web.asked[0][1]["langRestrict"] == "en"


def test_videos_are_checked_and_in_the_lessons_language(web):
    assert [v["title"] for v in research.find_videos("Photosynthesis", "Explain it.", [])] == ["Photosynthesis for students"]
    assert [v["title"] for v in research.find_videos("La fotosíntesis", "Explicar.", [], "es")] == ["La fotosíntesis explicada"]
    assert web.asked[-4][1] == {"search_query": "La fotosíntesis", "hl": "es", "gl": "US"}
    research.find_books("La fotosíntesis", [], "es")
    assert any(p.get("langRestrict") == "es" for _, p in web.asked)


def test_mdn_pages_become_text(web):
    page, = research._web_mdn(["sort array"], ["sort", "array"], ["array"])
    assert page["title"].startswith("Array") and "can sort them" in page["content"]


def test_a_broken_extra_never_stops_a_lesson():
    notes = []

    def broken(*_):
        raise TypeError("'list' object is not callable")
    assert agent._extra("Books", ([], "none"), notes, broken, "x") == ([], "none") and notes == ["Books couldn't be searched."]


def test_a_service_that_keeps_refusing_is_left_alone(monkeypatch):
    calls, naps = [], []

    def refuse(url, **kw):
        calls.append(url)
        return httpx.Response(429, headers={"retry-after": "9"}, request=httpx.Request("GET", url))
    monkeypatch.setattr(providers.httpx, "get", refuse)
    monkeypatch.setattr(providers.time, "sleep", naps.append)
    monkeypatch.setattr(providers.pace, "wait_turn", lambda *a: None)
    monkeypatch.setattr(providers, "_resting", {})
    with pytest.raises(httpx.HTTPError):
        providers.wikipedia("seasons")
    assert len(calls) == providers.TRIES and sum(naps) < 25
    for again in (lambda: providers.wikipedia("orbit"), lambda: providers.pictures("orbit")):  # pictures come from the same people
        with pytest.raises(httpx.HTTPError):
            again()
    assert len(calls) == providers.TRIES
    with pytest.raises(httpx.HTTPError):
        providers.openalex("orbit")
    assert len(calls) == 2 * providers.TRIES  # another service still gets its chance
