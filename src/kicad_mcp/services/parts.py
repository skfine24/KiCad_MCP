"""Parts search and BOM services."""

from __future__ import annotations

from pathlib import Path

from .. import bom as bom_lib, paths, sourcing
from ..parts.http import RateLimitedSession
from ..parts.sites import digikey, icmart, lcsc

_DK_SESSION = digikey.make_session()
_IC_SESSION: RateLimitedSession = icmart.make_session()
_LC_SESSION: RateLimitedSession = lcsc.make_session()


def search(query: str, site: str = "digikey", limit: int = 10) -> dict:
    site = site.lower().strip()
    if site == "digikey":
        return digikey.search(_DK_SESSION, query, limit)
    if site == "icmart":
        return icmart.search(_IC_SESSION, query, limit)
    if site == "lcsc":
        return lcsc.search(_LC_SESSION, query, limit)
    if site == "all":
        def safe(call, *args):
            try:
                return call(*args)
            except Exception as exc:  # noqa: BLE001
                return {"error": str(exc)}

        return {
            "digikey": safe(digikey.search, _DK_SESSION, query, limit),
            "icmart": safe(icmart.search, _IC_SESSION, query, limit),
            "lcsc": safe(lcsc.search, _LC_SESSION, query, limit),
        }
    raise ValueError("site must be 'digikey', 'icmart', 'lcsc', or 'all'")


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
    if action == "orderability":
        return sourcing.prepare_orderable_bom(
            target,
            limit=limit,
            apply=False,
        )
    raise ValueError("action must be validate, enrich or orderability")

