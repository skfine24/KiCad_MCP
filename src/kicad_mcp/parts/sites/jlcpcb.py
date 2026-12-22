"""JLCPCB assembly parts API adapter.

The public parts endpoint used by the JLCPCB parts page returns both the
JLCPCB library class (``base`` = Basic, ``expand`` = Extended) and assembly
stock.  The endpoint is undocumented, so all response-shape handling is kept
in this module and failures are reported as explicit exceptions.
"""

from __future__ import annotations

import time
from typing import Any

from ..http import RateLimitedSession

API_BASE = "https://jlcpcb.com"
SITE_BASE = "https://jlcpcb.com"
PARTS_URL = f"{API_BASE}/parts"
LIST_URL = (
    "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/"
    "selectSmtComponentList"
)

API_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "content-type": "application/json",
    "origin": API_BASE,
    "referer": PARTS_URL,
}


def make_session() -> RateLimitedSession:
    return RateLimitedSession(min_interval=0.8)


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(str(value).replace(",", "")))
    except (TypeError, ValueError):
        return None


def _to_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _library_class(value: Any) -> str:
    text = str(value or "").strip().lower()
    if text == "base":
        return "Basic"
    if text in ("expand", "extended"):
        return "Extended"
    return "Unknown"


def _price_tiers(item: dict[str, Any]) -> list[dict[str, Any]]:
    tiers: list[dict[str, Any]] = []
    for row in item.get("componentPrices") or []:
        price = _to_float(row.get("productPrice"))
        if price is None:
            continue
        end = _to_int(row.get("endNumber"))
        tiers.append(
            {
                "min_qty": _to_int(row.get("startNumber")) or 1,
                "max_qty": end if end and end > 0 else None,
                "price": price,
                "currency": "USD",
            }
        )
    tiers.sort(key=lambda tier: tier["min_qty"])
    return tiers


def _parameters(item: dict[str, Any]) -> list[dict[str, str]]:
    params: list[dict[str, str]] = []
    for row in item.get("attributes") or []:
        name = row.get("attribute_name_en") or row.get("attribute_name")
        value = row.get("attribute_value_name") or row.get("attribute_value")
        if name and value:
            params.append({"name": str(name), "value": str(value)})
    return params


def _normalize(item: dict[str, Any]) -> dict[str, Any]:
    code = str(item.get("componentCode") or "").strip().upper()
    tiers = _price_tiers(item)
    stock = _to_int(item.get("stockCount"))
    price = _to_float(item.get("initialPrice"))
    if price is None and tiers:
        price = tiers[0]["price"]
    url = item.get("lcscGoodsUrl") or (
        f"https://www.lcsc.com/product-detail/{code}.html" if code else None
    )
    return {
        "site": "jlcpcb",
        "code": code,
        "model": item.get("componentModelEn") or item.get("componentModelHigh"),
        "name": item.get("componentNameEn") or item.get("componentName"),
        "manufacturer": (
            item.get("componentBrandEn")
            or item.get("componentBrandHigh")
            or item.get("componentBrand")
        ),
        "package": (
            item.get("componentSpecificationEn")
            or item.get("componentSpecificationHigh")
            or item.get("componentSpecification")
        ),
        "description": item.get("describe") or item.get("erpComponentName"),
        "category": item.get("componentTypeEn"),
        "library_type": _library_class(item.get("componentLibraryType")),
        "raw_library_type": item.get("componentLibraryType"),
        "stock": stock,
        "price": price,
        "currency": "USD",
        "price_tiers": tiers,
        "parameters": _parameters(item),
        "datasheet": item.get("dataManualUrl"),
        "url": url,
        "jlcpcb_url": f"{SITE_BASE}/partdetail/{code}" if code else None,
        "min_purchase": _to_int(item.get("minPurchaseNum")),
        "pre_min_purchase": _to_int(item.get("preMinPurchaseNum")),
        "least_patch_number": _to_int(item.get("leastPatchNumber")),
        "source": "jlcpcb",
    }


def search(
    session: RateLimitedSession,
    keyword: str = "",
    page: int = 1,
    limit: int = 100,
    library_type: str | None = None,
) -> dict[str, Any]:
    """Search the JLCPCB assembly catalog.

    ``library_type`` may be ``"base"`` (Basic) or ``"expand"`` (Extended).
    """
    page = max(1, int(page))
    limit = max(1, min(int(limit), 500))
    body: dict[str, Any] = {
        "keyword": keyword,
        "currentPage": page,
        "pageSize": limit,
    }
    if library_type:
        body["componentLibraryType"] = str(library_type).strip().lower()
    response = None
    for attempt in range(3):
        response = session.post(LIST_URL, json=body, headers=API_HEADERS)
        if response.status_code in (403, 429) and attempt < 2:
            time.sleep(1.0 * (attempt + 1))
            continue
        break
    if response is None or response.status_code != 200:
        status = response.status_code if response is not None else "?"
        raise RuntimeError(f"JLCPCB parts search failed with HTTP {status}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("JLCPCB parts search returned a non-JSON response") from exc
    if payload.get("code") != 200:
        raise RuntimeError(
            "JLCPCB parts search failed: "
            f"{payload.get('message') or payload.get('msg') or payload.get('code')}"
        )
    data = payload.get("data") or {}
    info = data.get("componentPageInfo") or {}
    items = [_normalize(item) for item in (info.get("list") or [])]
    return {
        "site": "jlcpcb",
        "keyword": keyword,
        "page": page,
        "total": _to_int(info.get("total")),
        "items": items,
        "url": f"{PARTS_URL}?search={keyword}",
    }


def lookup(session: RateLimitedSession, code: str) -> dict[str, Any] | None:
    """Return one normalized JLCPCB part by exact LCSC/JLC code, or None."""
    needle = str(code or "").strip().upper()
    if not needle:
        raise ValueError("JLCPCB part code is required")
    result = search(session, needle, page=1, limit=10)
    for item in result.get("items") or []:
        if str(item.get("code") or "").upper() == needle:
            return item
    return None


def fetch_basic_parts(
    session: RateLimitedSession,
    page_size: int = 500,
) -> list[dict[str, Any]]:
    """Fetch every active JLCPCB Basic part, de-duplicated by code."""
    seen: dict[str, dict[str, Any]] = {}
    page = 1
    total: int | None = None
    while True:
        result = search(
            session,
            keyword="",
            page=page,
            limit=page_size,
            library_type="base",
        )
        items = result.get("items") or []
        for item in items:
            code = str(item.get("code") or "").strip().upper()
            if code:
                seen[code] = item
        total = result.get("total")
        if not items:
            break
        if total is not None and len(seen) >= int(total):
            break
        if len(items) < page_size:
            break
        page += 1
        if page > 200:  # defensive paging guard
            break
    return list(seen.values())
