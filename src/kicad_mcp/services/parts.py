"""Parts search and BOM services."""

from __future__ import annotations

import time

from .. import bom as bom_lib, paths, sourcing
from ..parts.http import RateLimitedSession
from ..parts.sites import digikey, icmart, lcsc

_DK_SESSION = digikey.make_session()
_IC_SESSION: RateLimitedSession = icmart.make_session()
_LC_SESSION: RateLimitedSession = lcsc.make_session()

_SITES = ("digikey", "icmart", "lcsc", "all")
_RETRY_DELAY = 0.6


def _with_retry(call, retries: int, site: str) -> dict:
    """Run a site search, retrying an empty result once before calling it empty.

    The LCSC endpoint intermittently answers 200 with an empty dataList for a
    query that returns hits seconds later, so one empty page is not proof that
    the part does not exist.
    """
    last: dict = {}
    for attempt in range(max(0, int(retries)) + 1):
        try:
            result = call()
        except Exception as exc:  # noqa: BLE001 - reported to the caller
            if attempt < retries:
                time.sleep(_RETRY_DELAY)
                continue
            return {
                "site": site,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "items": [],
            }
        last = dict(result)
        if result.get("items"):
            last["status"] = "ok"
            return last
        if attempt < retries:
            time.sleep(_RETRY_DELAY)
    last.setdefault("items", [])
    last["status"] = "no_results"
    last["retries"] = int(retries)
    return last


def search(
    query: str = "",
    site: str = "digikey",
    limit: int = 10,
    code: str | None = None,
    retries: int = 1,
) -> dict:
    """Search a vendor, or look up one LCSC code exactly with ``code``.

    ``status`` is ``ok``, ``no_results`` or ``error``; an unavailable backend is
    never reported as an empty search.
    """
    site = site.lower().strip()
    if site not in _SITES:
        raise ValueError("site must be 'digikey', 'icmart', 'lcsc', or 'all'")

    if code:
        try:
            detail = lcsc.product(_LC_SESSION, code)
        except Exception as exc:  # noqa: BLE001
            return {
                "site": "lcsc",
                "query": code,
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
                "items": [],
            }
        return {
            "site": "lcsc",
            "query": code,
            "status": "ok",
            "source": "product",
            "items": [detail],
        }

    if site == "digikey":
        return _with_retry(
            lambda: digikey.search(_DK_SESSION, query, limit), retries, "digikey"
        )
    if site == "icmart":
        return _with_retry(
            lambda: icmart.search(_IC_SESSION, query, limit), retries, "icmart"
        )
    if site == "lcsc":
        return _with_retry(
            lambda: lcsc.search(_LC_SESSION, query, limit), retries, "lcsc"
        )

    results = {
        "digikey": _with_retry(
            lambda: digikey.search(_DK_SESSION, query, limit), retries, "digikey"
        ),
        "icmart": _with_retry(
            lambda: icmart.search(_IC_SESSION, query, limit), retries, "icmart"
        ),
        "lcsc": _with_retry(
            lambda: lcsc.search(_LC_SESSION, query, limit), retries, "lcsc"
        ),
    }
    statuses = {entry.get("status") for entry in results.values()}
    overall = "ok" if "ok" in statuses else (
        "no_results" if statuses == {"no_results"} else "error"
    )
    return {"query": query, "status": overall, **results}


def bom(
    action: str = "validate",
    path: str = "",
    output_path: str | None = None,
    limit: int = 100,
) -> dict:
    action = action.lower().strip()
    target = paths.normalize_path(path)
    if action == "validate":
        return bom_lib.bom_validate_mpn(target)
    if action == "enrich":
        return bom_lib.bom_enrich(
            target,
            paths.normalize_path(output_path) if output_path else None,
        )
    if action == "jlc":
        return bom_lib.bom_jlc(
            target,
            paths.normalize_path(output_path) if output_path else None,
        )
    if action == "orderability":
        return sourcing.prepare_orderable_bom(
            target,
            limit=limit,
            apply=False,
        )
    raise ValueError("action must be validate, enrich, jlc or orderability")
