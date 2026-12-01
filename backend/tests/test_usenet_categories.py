"""Usenet-Suche fragt auch Audio/Other und Audio/Foreign: Treasure Maps führt die meisten deutschen Hörbücher
unter 3050 («Der Hundertjährige, der aus dem Fenster stieg und verschwand» fehlte am 20.11. deshalb)."""
from abw import config, usenet


def test_usenet_search_asks_audiobook_other_and_foreign_but_not_music(monkeypatch):
    seen = []

    class _Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, params=None):
            seen.append(params["categories"])

            class R:
                def raise_for_status(self):
                    return self

                def json(self):
                    return []
            return R()

    monkeypatch.setattr(usenet.httpx, "Client", _Client)
    monkeypatch.setattr(config, "USENET_INDEXER_IDS", [18])
    monkeypatch.setattr(config, "secret", lambda k: "x")
    usenet.search({"title": "Der Hundertjährige, der aus dem Fenster stieg und verschwand", "author": "Jonas Jonasson",
                   "series": "Der Hundertjährige", "sequence": "1", "subtitle": ""})
    assert seen and all(set(c) == {3030, 3050, 3060} for c in seen)


def test_nzb_weiterleitung_vergleicht_den_ursprung_nicht_den_textanfang(monkeypatch):
    """Der Prowlarr-Schlüssel geht nur an denselben Ursprung, nicht an «https://prowlarr.example.com»."""
    monkeypatch.setattr(config, "PROWLARR_URL", "http://prowlarr")
    monkeypatch.setattr(config, "secret", lambda k: "geheim")
    usenet._releases["g1"] = (0, {"guid": "g1", "downloadUrl": "http://prowlarr/1/download?x=1"})
    sent = []

    class _R:
        def __init__(self, status, location=None):
            self.status_code, self.headers, self.next_request = status, {"location": location} if location else {}, None
            self.content = b'<nzb xmlns="http://www.newzbin.com/DTD/2003/nzb"><file/></nzb>'

        def raise_for_status(self):
            pass

    replies = [_R(302, "https://prowlarr.example.com/nzb"), _R(200)]

    class _Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url, headers):
            sent.append((url, dict(headers)))
            return replies.pop(0)

    monkeypatch.setattr(usenet.httpx, "Client", _Client)
    usenet.fetch_nzb("g1")
    assert sent[0][1].get("X-Api-Key") == "geheim"
    assert sent[1][0].startswith("https://prowlarr.example.com") and "X-Api-Key" not in sent[1][1]
    assert usenet._origin("http://Prowlarr:9696/x") == usenet._origin("http://prowlarr:9696")
    assert usenet._origin("http://prowlarr:9696.example.com/x") != usenet._origin("http://prowlarr:9696")
    assert usenet._origin("http://prowlarr") == usenet._origin("http://prowlarr:80/a")
