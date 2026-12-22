"""Tests for the JLCPCB assembly parts adapter (network mocked)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kicad_mcp.parts.sites import jlcpcb  # noqa: E402


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def post(self, url, json=None, headers=None):
        self.calls.append({"url": url, "json": json, "headers": headers})
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _item(code, model, library="base", stock=100, price=0.01):
    return {
        "componentCode": code,
        "componentModelEn": model,
        "componentBrandEn": "UNI-ROYAL",
        "componentSpecificationEn": "0402",
        "describe": "10Ω ±1% 62.5mW 0402 Thick Film Resistor",
        "componentTypeEn": "Chip Resistor - Surface Mount",
        "componentLibraryType": library,
        "stockCount": stock,
        "initialPrice": price,
        "componentPrices": [
            {"startNumber": 1, "endNumber": 999, "productPrice": price},
            {"startNumber": 1000, "endNumber": -1, "productPrice": price / 2},
        ],
        "attributes": [
            {"attribute_name_en": "Resistance", "attribute_value_name": "10Ω"}
        ],
        "dataManualUrl": "https://example.test/ds.pdf",
        "lcscGoodsUrl": f"https://www.lcsc.com/product-detail/{code}.html",
    }


def test_fetch_basic_parts_paginates_and_normalizes():
    page1 = FakeResponse(
        200,
        {
            "code": 200,
            "data": {
                "componentPageInfo": {
                    "total": 3,
                    "list": [
                        _item("C1001", "P1"),
                        _item("C1002", "P2", stock=0),
                    ],
                }
            },
        },
    )
    page2 = FakeResponse(
        200,
        {
            "code": 200,
            "data": {
                "componentPageInfo": {
                    "total": 3,
                    "list": [_item("C1003", "P3")],
                }
            },
        },
    )
    session = FakeSession([page1, page2])
    items = jlcpcb.fetch_basic_parts(session, page_size=2)
    assert [item["code"] for item in items] == ["C1001", "C1002", "C1003"]
    assert len(session.calls) == 2
    assert session.calls[0]["json"]["componentLibraryType"] == "base"
    assert session.calls[1]["json"]["currentPage"] == 2
    first = items[0]
    assert first["library_type"] == "Basic"
    assert first["stock"] == 100
    assert first["price_tiers"][1] == {
        "min_qty": 1000,
        "max_qty": None,
        "price": 0.005,
        "currency": "USD",
    }
    assert first["parameters"] == [{"name": "Resistance", "value": "10Ω"}]
    assert first["jlcpcb_url"].endswith("/partdetail/C1001")


def test_lookup_exact_and_extended_class():
    response = FakeResponse(
        200,
        {
            "code": 200,
            "data": {
                "componentPageInfo": {
                    "total": 2,
                    "list": [
                        _item("C1001", "P1"),
                        _item("C22365183", "PMEG3020ER-FS", library="expand", stock=2624),
                    ],
                }
            },
        },
    )
    session = FakeSession([response])
    item = jlcpcb.lookup(session, "C22365183")
    assert item is not None
    assert item["code"] == "C22365183"
    assert item["library_type"] == "Extended"
    assert item["stock"] == 2624


def test_lookup_missing_returns_none():
    response = FakeResponse(
        200,
        {"code": 200, "data": {"componentPageInfo": {"total": 1, "list": [_item("C1001", "P1")]}}},
    )
    assert jlcpcb.lookup(FakeSession([response]), "C999999") is None


def test_search_http_error_is_explicit():
    session = FakeSession([FakeResponse(500, {})])
    try:
        jlcpcb.search(session, "C1001")
    except RuntimeError as exc:
        assert "HTTP 500" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_search_retries_transient_403(monkeypatch):
    sleeps = []
    monkeypatch.setattr(jlcpcb.time, "sleep", lambda seconds: sleeps.append(seconds))
    session = FakeSession(
        [
            FakeResponse(403, {}),
            FakeResponse(
                200,
                {
                    "code": 200,
                    "data": {"componentPageInfo": {"total": 1, "list": [_item("C1001", "P1")]}},
                },
            ),
        ]
    )
    result = jlcpcb.search(session, "C1001")
    assert result["items"][0]["code"] == "C1001"
    assert sleeps == [1.0]
