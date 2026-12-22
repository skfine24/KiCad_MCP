"""SQLite library of JLCPCB/LCSC parts and project usage.

The database is intentionally independent of the transient JSON caches.  It
keeps the JLCPCB Basic catalog, any Extended parts that were actually used,
and per-project BOM usage so searches can be offline and Basic-first.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Iterator

from .. import paths
from . import parametric
from .sites import jlcpcb, lcsc

SCHEMA_VERSION = 1
DEFAULT_DB_FILENAME = "parts.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS parts (
    lcsc_code TEXT PRIMARY KEY,
    mpn TEXT,
    manufacturer TEXT,
    package TEXT,
    description TEXT,
    category TEXT,
    jlcpcb_class TEXT NOT NULL DEFAULT 'Unknown',
    jlcpcb_stock INTEGER,
    jlcpcb_price_usd REAL,
    jlcpcb_price_tiers_json TEXT,
    jlcpcb_min_purchase INTEGER,
    jlcpcb_least_patch INTEGER,
    jlcpcb_url TEXT,
    lcsc_stock INTEGER,
    lcsc_moq INTEGER,
    lcsc_pack_qty INTEGER,
    price_usd REAL,
    price_tiers_json TEXT,
    parameters_json TEXT,
    datasheet_url TEXT,
    lcsc_url TEXT,
    last_jlcpcb_at TEXT,
    last_lcsc_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lcsc_code TEXT NOT NULL REFERENCES parts(lcsc_code) ON DELETE CASCADE,
    project TEXT NOT NULL DEFAULT '',
    bom_path TEXT,
    refs TEXT NOT NULL DEFAULT '',
    value TEXT,
    footprint TEXT,
    qty INTEGER NOT NULL DEFAULT 1,
    source TEXT NOT NULL DEFAULT 'bom',
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    UNIQUE(project, lcsc_code, refs)
);
CREATE INDEX IF NOT EXISTS idx_parts_class ON parts(jlcpcb_class);
CREATE INDEX IF NOT EXISTS idx_parts_package ON parts(package);
CREATE INDEX IF NOT EXISTS idx_parts_mpn ON parts(mpn);
CREATE INDEX IF NOT EXISTS idx_usage_code ON usage(lcsc_code);
CREATE INDEX IF NOT EXISTS idx_usage_project ON usage(project);
"""

_FIELDS = (
    "lcsc_code",
    "mpn",
    "manufacturer",
    "package",
    "description",
    "category",
    "jlcpcb_class",
    "jlcpcb_stock",
    "jlcpcb_price_usd",
    "jlcpcb_price_tiers_json",
    "jlcpcb_min_purchase",
    "jlcpcb_least_patch",
    "jlcpcb_url",
    "lcsc_stock",
    "lcsc_moq",
    "lcsc_pack_qty",
    "price_usd",
    "price_tiers_json",
    "parameters_json",
    "datasheet_url",
    "lcsc_url",
    "last_jlcpcb_at",
    "last_lcsc_at",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def default_db_path() -> Path:
    """Resolve the persistent parts database path.

    ``KICAD_MCP_PARTS_DB`` overrides the location.  A source checkout stores
    runtime data under ``<repo>/data/parts.sqlite3`` (workspace rule: server
    runtime data stays in the server folder); installed package builds fall
    back to the platform user data directory.
    """
    override = os.environ.get("KICAD_MCP_PARTS_DB", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    source_root = Path(__file__).resolve().parents[3]
    if (
        (source_root / "pyproject.toml").is_file()
        and (source_root / "src" / "kicad_mcp").is_dir()
    ):
        return source_root / "data" / "parts.sqlite3"
    if os.name == "nt":
        base = Path(
            os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")
        )
        return base / "kicad-mcp" / "parts.sqlite3"
    base = Path(
        os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share")
    )
    return base / "kicad-mcp" / "parts.sqlite3"


def resolve_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is None or not str(db_path).strip():
        return default_db_path()
    return paths.normalize_path(db_path)


def normalize_code(value: Any) -> str | None:
    match = re.search(r"C\d{4,}", str(value or "").upper())
    return match.group(0) if match else None


def _require_code(value: Any) -> str:
    code = normalize_code(value)
    if not code:
        raise ValueError(f"Invalid LCSC part number: {value!r}")
    return code


def _json_dump(value: Any) -> str | None:
    if value in (None, "", [], {}):
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _json_load(value: Any, default: Any) -> Any:
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def _merge_parameters(old_json: Any, new_value: Any) -> str | None:
    old = _json_load(old_json, [])
    if not isinstance(old, list):
        old = []
    if isinstance(new_value, str):
        new = _json_load(new_value, [])
    else:
        new = new_value
    if not isinstance(new, list) or not new:
        return _json_dump(old) if old else None
    merged: list[Any] = []
    index: dict[str, int] = {}
    for entry in list(old) + list(new):
        if isinstance(entry, dict):
            key = str(entry.get("name") or "").strip().lower()
            if key and key in index:
                merged[index[key]] = entry
                continue
            if key:
                index[key] = len(merged)
        merged.append(entry)
    return _json_dump(merged)


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    now = _now()
    conn.execute(
        "INSERT OR IGNORE INTO meta(key, value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.execute(
        "INSERT OR IGNORE INTO meta(key, value) VALUES('created_at', ?)",
        (now,),
    )


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = resolve_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    try:
        conn.execute("PRAGMA journal_mode = WAL")
    except sqlite3.DatabaseError:
        pass
    init_schema(conn)
    conn.commit()
    return conn


@contextmanager
def _connection(db_path: str | Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


def _get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _merge_part(
    conn: sqlite3.Connection,
    code: str,
    payload: dict[str, Any],
) -> str:
    """Insert or merge one part row; returns ``added`` or ``updated``."""
    now = _now()
    existing = conn.execute(
        "SELECT * FROM parts WHERE lcsc_code = ?", (code,)
    ).fetchone()
    values: dict[str, Any] = {"lcsc_code": code}
    for field in _FIELDS[1:]:
        incoming = payload.get(field)
        if field == "jlcpcb_class":
            if incoming in ("Basic", "Extended"):
                values[field] = incoming
            continue
        if field == "parameters_json":
            old_raw = existing["parameters_json"] if existing else None
            merged = _merge_parameters(old_raw, incoming)
            if merged:
                values[field] = merged
            continue
        if incoming is None:
            continue
        if isinstance(incoming, str) and not incoming.strip():
            continue
        values[field] = incoming
    if existing is None:
        values["jlcpcb_class"] = values.get("jlcpcb_class", "Unknown")
        values["created_at"] = now
        values["updated_at"] = now
        columns = [field for field in _FIELDS if field in values]
        columns += ["created_at", "updated_at"]
        placeholders = ",".join("?" for _ in columns)
        conn.execute(
            f"INSERT INTO parts({','.join(columns)}) VALUES({placeholders})",
            [values[column] for column in columns],
        )
        return "added"
    updates = {key: value for key, value in values.items() if key != "lcsc_code"}
    updates["updated_at"] = now
    assignments = ",".join(f"{field}=?" for field in updates)
    conn.execute(
        f"UPDATE parts SET {assignments} WHERE lcsc_code=?",
        [*updates.values(), code],
    )
    return "updated"


def upsert_jlcpcb_part(
    conn: sqlite3.Connection,
    item: dict[str, Any],
    now: str | None = None,
) -> str | None:
    code = normalize_code(item.get("code") or item.get("componentCode"))
    if not code:
        return None
    stamp = now or _now()
    library_type = item.get("library_type")
    if not library_type:
        raw = str(item.get("raw_library_type") or "").lower()
        library_type = (
            "Basic" if raw == "base" else "Extended" if raw in ("expand", "extended") else "Unknown"
        )
    payload = {
        "mpn": item.get("model") or item.get("mpn"),
        "manufacturer": item.get("manufacturer") or item.get("brand"),
        "package": item.get("package"),
        "description": item.get("description"),
        "category": item.get("category") or item.get("catalog"),
        "jlcpcb_class": library_type if library_type in ("Basic", "Extended") else None,
        "jlcpcb_stock": item.get("stock"),
        "jlcpcb_price_usd": item.get("price"),
        "jlcpcb_price_tiers_json": _json_dump(item.get("price_tiers")),
        "jlcpcb_min_purchase": item.get("min_purchase"),
        "jlcpcb_least_patch": item.get("least_patch_number"),
        "jlcpcb_url": item.get("jlcpcb_url") or (
            f"https://jlcpcb.com/partdetail/{code}" if code else None
        ),
        "parameters_json": item.get("parameters"),
        "datasheet_url": item.get("datasheet") or item.get("pdf_url"),
        "lcsc_url": item.get("lcsc_url") or (
            item.get("url") if str(item.get("url") or "").startswith("https://www.lcsc.com")
            else None
        ),
        "last_jlcpcb_at": stamp,
    }
    return _merge_part(conn, code, payload)


def upsert_lcsc_part(
    conn: sqlite3.Connection,
    item: dict[str, Any],
    now: str | None = None,
) -> str | None:
    code = normalize_code(item.get("code"))
    if not code:
        return None
    stamp = now or _now()
    catalog = item.get("catalog")
    if not catalog:
        path = item.get("catalog_path")
        if isinstance(path, (list, tuple)) and path:
            catalog = path[-1]
    payload = {
        "mpn": item.get("model"),
        "manufacturer": item.get("brand") or item.get("manufacturer"),
        "package": item.get("package"),
        "description": item.get("description"),
        "category": catalog or item.get("category"),
        "lcsc_stock": item.get("stock"),
        "lcsc_moq": item.get("min_qty"),
        "lcsc_pack_qty": item.get("pack_qty"),
        "price_usd": item.get("price"),
        "price_tiers_json": _json_dump(item.get("price_tiers")),
        "parameters_json": item.get("parameters"),
        "datasheet_url": item.get("datasheet") or item.get("pdf_url"),
        "lcsc_url": item.get("url"),
        "last_lcsc_at": stamp,
    }
    return _merge_part(conn, code, payload)


def sync_basic(
    db_path: str | Path | None = None,
    session: Any | None = None,
) -> dict[str, Any]:
    path = resolve_db_path(db_path)
    sess = session or jlcpcb.make_session()
    items = jlcpcb.fetch_basic_parts(sess)
    if not items:
        raise RuntimeError("JLCPCB returned no Basic parts")
    now = _now()
    added = 0
    updated = 0
    with _connection(path) as conn:
        for item in items:
            action = upsert_jlcpcb_part(conn, item, now=now)
            if action == "added":
                added += 1
            elif action == "updated":
                updated += 1
        _set_meta(conn, "last_jlcpcb_basic_sync", now)
        _set_meta(conn, "last_jlcpcb_basic_count", str(len(items)))
        conn.commit()
        basic_total = conn.execute(
            "SELECT COUNT(*) FROM parts WHERE jlcpcb_class='Basic'"
        ).fetchone()[0]
    return {
        "ok": True,
        "site": "jlcpcb",
        "db_path": str(path),
        "fetched": len(items),
        "added": added,
        "updated": updated,
        "basic_total": int(basic_total),
        "synced_at": now,
    }


def refresh_codes(
    codes: Iterable[str],
    db_path: str | Path | None = None,
    jlc_session: Any | None = None,
    lcsc_session: Any | None = None,
    include_lcsc: bool = True,
) -> dict[str, Any]:
    path = resolve_db_path(db_path)
    jsess = jlc_session or jlcpcb.make_session()
    lsess = lcsc_session or lcsc.make_session()
    normalized: list[str] = []
    errors: list[dict[str, Any]] = []
    for raw in codes:
        code = normalize_code(raw)
        if not code:
            errors.append({"code": raw, "site": None, "error": "invalid code"})
            continue
        if code not in normalized:
            normalized.append(code)
    jlc_found: list[str] = []
    lcsc_found: list[str] = []
    missing_jlc: list[str] = []
    missing_lcsc: list[str] = []
    results: list[dict[str, Any]] = []
    updated = 0
    now = _now()
    with _connection(path) as conn:
        for code in normalized:
            entry: dict[str, Any] = {"code": code, "jlcpcb": None, "lcsc": None}
            try:
                jitem = jlcpcb.lookup(jsess, code)
            except Exception as exc:  # noqa: BLE001
                jitem = None
                errors.append({"code": code, "site": "jlcpcb", "error": str(exc)})
            if jitem:
                upsert_jlcpcb_part(conn, jitem, now=now)
                updated += 1
                jlc_found.append(code)
                entry["jlcpcb"] = {
                    "class": jitem.get("library_type"),
                    "stock": jitem.get("stock"),
                    "price": jitem.get("price"),
                }
            else:
                missing_jlc.append(code)
            if include_lcsc:
                try:
                    litem = lcsc.product(lsess, code)
                    if not litem or normalize_code(litem.get("code")) != code:
                        litem = None
                except Exception as exc:  # noqa: BLE001
                    litem = None
                    errors.append({"code": code, "site": "lcsc", "error": str(exc)})
                if litem:
                    upsert_lcsc_part(conn, litem, now=now)
                    updated += 1
                    lcsc_found.append(code)
                    entry["lcsc"] = {
                        "stock": litem.get("stock"),
                        "moq": litem.get("min_qty"),
                        "price": litem.get("price"),
                    }
                else:
                    missing_lcsc.append(code)
            results.append(entry)
        existing = {
            row["lcsc_code"]
            for row in conn.execute("SELECT lcsc_code FROM parts").fetchall()
        }
        for entry in results:
            code = entry["code"]
            if code not in existing:
                _merge_part(conn, code, {})
            conn.execute("UPDATE parts SET updated_at=? WHERE lcsc_code=?", (now, code))
        conn.commit()
    return {
        "ok": not errors,
        "db_path": str(path),
        "requested": normalized,
        "updated": updated,
        "jlcpcb_found": jlc_found,
        "lcsc_found": lcsc_found,
        "missing_jlcpcb": missing_jlc,
        "missing_lcsc": missing_lcsc,
        "errors": errors,
        "results": results,
        "refreshed_at": now,
    }


def _row_value(row: dict[str, str], *names: str) -> str:
    lowered = {str(key).strip().lower(): key for key in row}
    for name in names:
        key = lowered.get(name.lower())
        if key is not None:
            value = str(row.get(key) or "").strip()
            if value:
                return value
    return ""


def _expand_refs(text: str) -> list[str]:
    out: list[str] = []
    for token in str(text or "").split(","):
        token = token.strip()
        if not token:
            continue
        match = re.fullmatch(r"([A-Za-z]+)(\d+)-([A-Za-z]+)?(\d+)", token)
        if match and (match.group(3) is None or match.group(1) == match.group(3)):
            start, end = int(match.group(2)), int(match.group(4))
            if 0 < start <= end and end - start <= 2000:
                out.extend(f"{match.group(1)}{number}" for number in range(start, end + 1))
                continue
        out.append(token)
    return out


def _derive_project(bom_path: Path) -> str:
    parent = bom_path.parent
    if parent.name.lower() in ("manufacturing", "production", "output", "release") and parent.parent.name:
        return parent.parent.name
    return parent.name or bom_path.stem


def import_bom(
    bom_path: str | Path,
    project: str | None = None,
    source: str = "bom",
    refresh: bool = False,
    db_path: str | Path | None = None,
    jlc_session: Any | None = None,
    lcsc_session: Any | None = None,
) -> dict[str, Any]:
    path = resolve_db_path(db_path)
    bom = paths.normalize_path(bom_path)
    if not bom.is_file():
        raise FileNotFoundError(f"BOM not found: {bom}")
    with bom.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    project_name = (project or "").strip() or _derive_project(bom)
    now = _now()
    imported = 0
    missing_rows: list[dict[str, Any]] = []
    unique_codes: set[str] = set()
    parts_added = 0
    usage_rows = 0
    with _connection(path) as conn:
        for index, row in enumerate(rows, start=1):
            raw_code = _row_value(
                row,
                "LCSC Part",
                "LCSC Part #",
                "Supplier Part",
                "LCSC",
                "LCSC Part Number",
                "lcsc_code",
            )
            code = normalize_code(raw_code)
            if not code:
                missing_rows.append(
                    {
                        "row": index,
                        "refs": _row_value(row, "Refs", "Reference", "Designator", "Designators"),
                    }
                )
                continue
            unique_codes.add(code)
            refs = _row_value(row, "Refs", "Reference", "Designator", "Designators")
            value = _row_value(row, "Value", "Comment")
            footprint = _row_value(row, "Footprint", "Package")
            qty_text = _row_value(row, "Qty", "Quantity")
            try:
                qty = max(1, int(float(qty_text))) if qty_text else max(1, len(_expand_refs(refs)))
            except (TypeError, ValueError):
                qty = max(1, len(_expand_refs(refs)))
            existing = conn.execute(
                "SELECT * FROM parts WHERE lcsc_code=?", (code,)
            ).fetchone()
            if existing is None:
                seed = {
                    "mpn": _row_value(row, "MPN"),
                    "manufacturer": _row_value(row, "Manufacturer"),
                    "package": _row_value(row, "Package", "Footprint"),
                    "description": _row_value(row, "Description"),
                }
                jlc_class = _row_value(row, "JLCPCB Class")
                if jlc_class in ("Basic", "Extended"):
                    seed["jlcpcb_class"] = jlc_class
                jlc_stock = _row_value(row, "JLCPCB Stock")
                if jlc_stock.isdigit():
                    seed["jlcpcb_stock"] = int(jlc_stock)
                lcsc_stock = _row_value(row, "Stock")
                if lcsc_stock.isdigit():
                    seed["lcsc_stock"] = int(lcsc_stock)
                moq = _row_value(row, "MOQ")
                if moq.isdigit():
                    seed["lcsc_moq"] = int(moq)
                if _merge_part(conn, code, seed) == "added":
                    parts_added += 1
            else:
                # Fill only missing BOM-seeded metadata on an existing API row.
                fills: dict[str, Any] = {}
                if not existing["mpn"] and _row_value(row, "MPN"):
                    fills["mpn"] = _row_value(row, "MPN")
                if not existing["manufacturer"] and _row_value(row, "Manufacturer"):
                    fills["manufacturer"] = _row_value(row, "Manufacturer")
                if not existing["package"]:
                    pkg = _row_value(row, "Package", "Footprint")
                    if pkg:
                        fills["package"] = pkg
                if not existing["lcsc_moq"]:
                    moq = _row_value(row, "MOQ")
                    if moq.isdigit():
                        fills["lcsc_moq"] = int(moq)
                if fills:
                    _merge_part(conn, code, fills)
            before = conn.execute(
                "SELECT 1 FROM usage WHERE project=? AND lcsc_code=? AND refs=?",
                (project_name, code, refs),
            ).fetchone()
            conn.execute(
                "INSERT INTO usage(lcsc_code, project, bom_path, refs, value, footprint, qty, source, first_seen_at, last_seen_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(project, lcsc_code, refs) DO UPDATE SET "
                "bom_path=excluded.bom_path, "
                "value=COALESCE(NULLIF(excluded.value,''), usage.value), "
                "footprint=COALESCE(NULLIF(excluded.footprint,''), usage.footprint), "
                "qty=excluded.qty, source=excluded.source, last_seen_at=excluded.last_seen_at",
                (
                    code,
                    project_name,
                    str(bom),
                    refs,
                    value,
                    footprint,
                    qty,
                    source,
                    now,
                    now,
                ),
            )
            imported += 1
            usage_rows += 1
        conn.commit()
    refresh_result = None
    if refresh and unique_codes:
        refresh_result = refresh_codes(
            sorted(unique_codes, key=lambda item: int(item[1:])),
            db_path=path,
            jlc_session=jlc_session,
            lcsc_session=lcsc_session,
        )
    return {
        "ok": True,
        "db_path": str(path),
        "bom_path": str(bom),
        "project": project_name,
        "rows": len(rows),
        "imported_rows": imported,
        "usage_rows": usage_rows,
        "unique_codes": len(unique_codes),
        "parts_added": parts_added,
        "missing_lcsc_rows": missing_rows,
        "missing_lcsc_count": len(missing_rows),
        "refresh": refresh_result,
    }


def record_use(
    lcsc_code: str,
    project: str | None = None,
    refs: str = "",
    value: str = "",
    footprint: str = "",
    qty: int = 1,
    source: str = "manual",
    refresh: bool = False,
    db_path: str | Path | None = None,
    jlc_session: Any | None = None,
    lcsc_session: Any | None = None,
) -> dict[str, Any]:
    code = _require_code(lcsc_code)
    path = resolve_db_path(db_path)
    project_name = (project or "").strip() or "manual"
    try:
        qty_value = max(1, int(qty))
    except (TypeError, ValueError):
        qty_value = 1
    now = _now()
    with _connection(path) as conn:
        existing = conn.execute(
            "SELECT lcsc_code FROM parts WHERE lcsc_code=?", (code,)
        ).fetchone()
        if existing is None:
            _merge_part(conn, code, {})
        conn.execute(
            "INSERT INTO usage(lcsc_code, project, bom_path, refs, value, footprint, qty, source, first_seen_at, last_seen_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(project, lcsc_code, refs) DO UPDATE SET "
            "value=COALESCE(NULLIF(excluded.value,''), usage.value), "
            "footprint=COALESCE(NULLIF(excluded.footprint,''), usage.footprint), "
            "qty=excluded.qty, source=excluded.source, last_seen_at=excluded.last_seen_at",
            (code, project_name, None, refs, value, footprint, qty_value, source, now, now),
        )
        conn.commit()
    refresh_result = None
    if refresh:
        refresh_result = refresh_codes(
            [code],
            db_path=path,
            jlc_session=jlc_session,
            lcsc_session=lcsc_session,
        )
    return {
        "ok": True,
        "db_path": str(path),
        "lcsc_code": code,
        "project": project_name,
        "refs": refs,
        "qty": qty_value,
        "refresh": refresh_result,
    }


def _usage_for(conn: sqlite3.Connection, code: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT project, bom_path, refs, value, footprint, qty, source, first_seen_at, last_seen_at "
        "FROM usage WHERE lcsc_code=? ORDER BY last_seen_at DESC, project, refs",
        (code,),
    ).fetchall()
    return [dict(row) for row in rows]


def _effective_stock(row: sqlite3.Row | dict[str, Any]) -> int:
    value = row["jlcpcb_stock"]
    if value is None:
        value = row["lcsc_stock"]
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _row_to_part(
    row: sqlite3.Row,
    usage_count: int = 0,
    projects: str | None = None,
) -> dict[str, Any]:
    data = dict(row)
    parameters = _json_load(data.pop("parameters_json", None), [])
    price_tiers = _json_load(data.pop("price_tiers_json", None), [])
    jlc_tiers = _json_load(data.pop("jlcpcb_price_tiers_json", None), [])
    code = data["lcsc_code"]
    stock = _effective_stock(data)
    projects_list = sorted(
        {part.strip() for part in str(projects or "").split(",") if part.strip()}
    )
    return {
        "lcsc_code": code,
        "code": code,
        "mpn": data.get("mpn"),
        "model": data.get("mpn"),
        "manufacturer": data.get("manufacturer"),
        "brand": data.get("manufacturer"),
        "package": data.get("package"),
        "description": data.get("description"),
        "category": data.get("category"),
        "catalog": data.get("category"),
        "jlcpcb_class": data.get("jlcpcb_class") or "Unknown",
        "jlcpcb_stock": data.get("jlcpcb_stock"),
        "jlcpcb_price_usd": data.get("jlcpcb_price_usd"),
        "jlcpcb_price_tiers": jlc_tiers,
        "jlcpcb_min_purchase": data.get("jlcpcb_min_purchase"),
        "jlcpcb_least_patch": data.get("jlcpcb_least_patch"),
        "jlcpcb_url": data.get("jlcpcb_url"),
        "lcsc_stock": data.get("lcsc_stock"),
        "lcsc_moq": data.get("lcsc_moq"),
        "lcsc_pack_qty": data.get("lcsc_pack_qty"),
        "lcsc_price_usd": data.get("price_usd"),
        "lcsc_price_tiers": price_tiers,
        "price_usd": data.get("price_usd")
        if data.get("price_usd") is not None
        else data.get("jlcpcb_price_usd"),
        "price_tiers": price_tiers or jlc_tiers,
        "stock": stock,
        "in_stock": stock > 0,
        "parameters": parameters if isinstance(parameters, list) else [],
        "datasheet_url": data.get("datasheet_url"),
        "lcsc_url": data.get("lcsc_url"),
        "last_jlcpcb_at": data.get("last_jlcpcb_at"),
        "last_lcsc_at": data.get("last_lcsc_at"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
        "usage_count": int(usage_count or 0),
        "projects": projects_list,
    }


def search_parts(
    query: str = "",
    db_path: str | Path | None = None,
    requirements: dict[str, Any] | None = None,
    basic_only: bool = False,
    in_stock: bool = False,
    min_stock: int = 0,
    used_only: bool = False,
    project: str | None = None,
    limit: int = 20,
) -> dict[str, Any]:
    path = resolve_db_path(db_path)
    limit = max(1, min(int(limit), 200))
    if not path.is_file():
        return {
            "ok": True,
            "db_path": str(path),
            "status": "no_results",
            "query": query,
            "items": [],
            "total": 0,
            "returned": 0,
            "warnings": ["parts_db_not_initialized"],
        }
    where: list[str] = []
    params: list[Any] = []
    for token in [part for part in str(query or "").strip().split() if part]:
        needle = f"%{token.lower()}%"
        where.append(
            "("
            "lower(coalesce(p.lcsc_code,'')) LIKE ? OR "
            "lower(coalesce(p.mpn,'')) LIKE ? OR "
            "lower(coalesce(p.manufacturer,'')) LIKE ? OR "
            "lower(coalesce(p.package,'')) LIKE ? OR "
            "lower(coalesce(p.description,'')) LIKE ? OR "
            "lower(coalesce(p.category,'')) LIKE ?"
            ")"
        )
        params.extend([needle] * 6)
    if basic_only:
        where.append("p.jlcpcb_class='Basic'")
    stock_expr = "COALESCE(p.jlcpcb_stock, p.lcsc_stock, 0)"
    if in_stock:
        where.append(f"{stock_expr} > 0")
    if min_stock and int(min_stock) > 0:
        where.append(f"{stock_expr} >= ?")
        params.append(int(min_stock))
    project_filter = (project or "").strip()
    if used_only or project_filter:
        usage_where = "u.lcsc_code=p.lcsc_code"
        if project_filter:
            usage_where += " AND u.project=?"
            params.append(project_filter)
        where.append(f"EXISTS (SELECT 1 FROM usage u WHERE {usage_where})")
    usage_sub = (
        "SELECT COUNT(*) FROM usage u WHERE u.lcsc_code=p.lcsc_code"
        + (" AND u.project=?" if project_filter else "")
    )
    projects_sub = (
        "SELECT GROUP_CONCAT(DISTINCT u.project) FROM usage u WHERE u.lcsc_code=p.lcsc_code"
        + (" AND u.project=?" if project_filter else "")
    )
    sql_params: list[Any] = []
    if project_filter:
        sql_params.extend([project_filter, project_filter])
    sql_params.extend(params)
    sql = (
        "SELECT p.*, "
        f"({usage_sub}) AS usage_count, "
        f"({projects_sub}) AS projects "
        "FROM parts p"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    with _connection(path) as conn:
        rows = conn.execute(sql, sql_params).fetchall()
    items: list[dict[str, Any]] = []
    for row in rows:
        item = _row_to_part(row, row["usage_count"], row["projects"])
        if not parametric.matches_requirements(item, requirements):
            continue
        items.append(item)
    class_rank = {"Basic": 0, "Extended": 1, "Unknown": 2}
    items.sort(
        key=lambda item: (
            class_rank.get(item.get("jlcpcb_class") or "Unknown", 3),
            0 if item.get("in_stock") else 1,
            -(item.get("usage_count") or 0),
            -(item.get("stock") or 0),
            item["lcsc_code"],
        )
    )
    total = len(items)
    selected = items[:limit]
    return {
        "ok": True,
        "db_path": str(path),
        "status": "ok" if selected else "no_results",
        "query": query,
        "items": selected,
        "total": total,
        "returned": len(selected),
        "filters": {key: value for key, value in (requirements or {}).items() if value is not None},
        "rank": "basic_first",
    }


def get_part(lcsc_code: str, db_path: str | Path | None = None) -> dict[str, Any] | None:
    code = _require_code(lcsc_code)
    path = resolve_db_path(db_path)
    if not path.is_file():
        return None
    with _connection(path) as conn:
        row = conn.execute(
            "SELECT * FROM parts WHERE lcsc_code=?", (code,)
        ).fetchone()
        if row is None:
            return None
        usage = _usage_for(conn, code)
    part = _row_to_part(row, len(usage), ",".join(item["project"] for item in usage))
    part["usage"] = usage
    return part


def part_class_map(
    codes: Iterable[str] | None = None,
    db_path: str | Path | None = None,
) -> dict[str, dict[str, Any]]:
    path = resolve_db_path(db_path)
    if not path.is_file():
        return {}
    wanted = {code for code in (normalize_code(item) for item in (codes or [])) if code}
    with _connection(path) as conn:
        rows = conn.execute(
            "SELECT lcsc_code, jlcpcb_class, jlcpcb_stock, lcsc_stock, last_jlcpcb_at "
            "FROM parts"
        ).fetchall()
    result: dict[str, dict[str, Any]] = {}
    for row in rows:
        code = row["lcsc_code"]
        if wanted and code not in wanted:
            continue
        result[code] = {
            "jlcpcb_class": row["jlcpcb_class"] or "Unknown",
            "jlcpcb_stock": row["jlcpcb_stock"],
            "lcsc_stock": row["lcsc_stock"],
            "last_jlcpcb_at": row["last_jlcpcb_at"],
        }
    return result


def basic_codes(db_path: str | Path | None = None) -> list[str]:
    path = resolve_db_path(db_path)
    if not path.is_file():
        return []
    with _connection(path) as conn:
        rows = conn.execute(
            "SELECT lcsc_code FROM parts WHERE jlcpcb_class='Basic' ORDER BY lcsc_code"
        ).fetchall()
    return [row["lcsc_code"] for row in rows]


def status(db_path: str | Path | None = None) -> dict[str, Any]:
    path = resolve_db_path(db_path)
    if not path.is_file():
        return {
            "ok": True,
            "db_path": str(path),
            "exists": False,
            "size_bytes": 0,
            "schema_version": None,
            "parts": {"total": 0, "basic": 0, "extended": 0, "unknown": 0, "in_stock": 0},
            "usage": {"rows": 0, "projects": 0, "parts": 0},
            "last_jlcpcb_basic_sync": None,
            "last_jlcpcb_check": None,
            "last_lcsc_check": None,
        }
    with _connection(path) as conn:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        if "parts" not in tables:
            return {
                "ok": True,
                "db_path": str(path),
                "exists": True,
                "size_bytes": path.stat().st_size,
                "schema_version": None,
                "parts": {"total": 0, "basic": 0, "extended": 0, "unknown": 0, "in_stock": 0},
                "usage": {"rows": 0, "projects": 0, "parts": 0},
                "last_jlcpcb_basic_sync": None,
                "last_jlcpcb_check": None,
                "last_lcsc_check": None,
            }
        classes = {
            row["jlcpcb_class"] or "Unknown": row["n"]
            for row in conn.execute(
                "SELECT jlcpcb_class, COUNT(*) AS n FROM parts GROUP BY jlcpcb_class"
            ).fetchall()
        }
        total = sum(int(value) for value in classes.values())
        in_stock = conn.execute(
            "SELECT COUNT(*) FROM parts "
            "WHERE COALESCE(jlcpcb_stock, lcsc_stock, 0) > 0"
        ).fetchone()[0]
        usage = conn.execute(
            "SELECT COUNT(*) AS rows, COUNT(DISTINCT project) AS projects, "
            "COUNT(DISTINCT lcsc_code) AS parts FROM usage"
        ).fetchone()
        return {
            "ok": True,
            "db_path": str(path),
            "exists": True,
            "size_bytes": path.stat().st_size,
            "schema_version": _get_meta(conn, "schema_version"),
            "parts": {
                "total": int(total),
                "basic": int(classes.get("Basic", 0)),
                "extended": int(classes.get("Extended", 0)),
                "unknown": int(classes.get("Unknown", total - classes.get("Basic", 0) - classes.get("Extended", 0))),
                "in_stock": int(in_stock),
            },
            "usage": {
                "rows": int(usage["rows"] or 0),
                "projects": int(usage["projects"] or 0),
                "parts": int(usage["parts"] or 0),
            },
            "last_jlcpcb_basic_sync": _get_meta(conn, "last_jlcpcb_basic_sync"),
            "last_jlcpcb_check": conn.execute(
                "SELECT MAX(last_jlcpcb_at) FROM parts"
            ).fetchone()[0],
            "last_lcsc_check": conn.execute(
                "SELECT MAX(last_lcsc_at) FROM parts"
            ).fetchone()[0],
        }
