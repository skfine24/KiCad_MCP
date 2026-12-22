"""Tests for the SQLite JLCPCB/LCSC parts library."""

import csv
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kicad_mcp import core_server, legacy  # noqa: E402
from kicad_mcp.parts import library_db  # noqa: E402
from kicad_mcp.services import parts as parts_service  # noqa: E402


@pytest.fixture
def isolated_db(monkeypatch, tmp_path):
    db = tmp_path / "parts.sqlite3"
    monkeypatch.setenv("KICAD_MCP_PARTS_DB", str(db))
    return db


def _jlc(code, model="PART", library="Basic", stock=100, price=0.01, **extra):
    data = {
        "site": "jlcpcb",
        "code": code,
        "model": model,
        "manufacturer": "UNI-ROYAL",
        "package": "0402",
        "description": "10Ω ±1% 62.5mW 0402 Thick Film Resistor",
        "category": "Chip Resistor - Surface Mount",
        "library_type": library,
        "stock": stock,
        "price": price,
        "price_tiers": [{"min_qty": 1, "price": price, "currency": "USD"}],
        "parameters": [{"name": "Resistance", "value": "10Ω"}],
        "jlcpcb_url": f"https://jlcpcb.com/partdetail/{code}",
    }
    data.update(extra)
    return data


def _lcsc(code, model="PART", stock=500, price=0.02, **extra):
    data = {
        "site": "lcsc",
        "code": code,
        "model": model,
        "brand": "Samsung Electro-Mechanics",
        "package": "0402",
        "description": "10Ω ±1% 62.5mW 0402 Ceramic Resistor",
        "catalog": "Chip Resistor - Surface Mount",
        "stock": stock,
        "min_qty": 100,
        "pack_qty": 10000,
        "price": price,
        "price_tiers": [{"min_qty": 100, "price": price, "currency": "USD"}],
        "parameters": [{"name": "Resistance", "value": "10Ω"}],
        "url": f"https://www.lcsc.com/product-detail/{code}.html",
        "pdf_url": "https://example.test/ds.pdf",
    }
    data.update(extra)
    return data


def test_default_db_path_honors_env_and_source_checkout(monkeypatch, tmp_path):
    override = tmp_path / "custom.sqlite3"
    monkeypatch.setenv("KICAD_MCP_PARTS_DB", str(override))
    assert library_db.default_db_path() == override.resolve()
    monkeypatch.delenv("KICAD_MCP_PARTS_DB", raising=False)
    path = library_db.default_db_path()
    assert path.name == "parts.sqlite3"
    assert path.parent.name == "data"


def test_sync_basic_is_idempotent_and_reports_status(isolated_db, monkeypatch):
    calls = []

    def fake_fetch(session, page_size=100):
        calls.append(page_size)
        return [
            _jlc("C1001", "P1", stock=100, price=0.01),
            _jlc("C1002", "P2", stock=0, price=0.02),
        ]

    monkeypatch.setattr(library_db.jlcpcb, "fetch_basic_parts", fake_fetch)
    first = library_db.sync_basic(session=object())
    assert first["ok"] is True
    assert first["fetched"] == 2
    assert first["added"] == 2
    assert first["updated"] == 0
    assert first["basic_total"] == 2

    def fake_fetch_updated(session, page_size=100):
        return [
            _jlc("C1001", "P1", stock=150, price=0.01),
            _jlc("C1002", "P2", stock=20, price=0.02),
        ]

    monkeypatch.setattr(library_db.jlcpcb, "fetch_basic_parts", fake_fetch_updated)
    second = library_db.sync_basic(session=object())
    assert second["added"] == 0
    assert second["updated"] == 2

    status = library_db.status()
    assert status["exists"] is True
    assert status["parts"] == {
        "total": 2,
        "basic": 2,
        "extended": 0,
        "unknown": 0,
        "in_stock": 2,
    }
    assert status["last_jlcpcb_basic_sync"] is not None
    assert library_db.basic_codes() == ["C1001", "C1002"]
    part = library_db.get_part("C1001")
    assert part["jlcpcb_class"] == "Basic"
    assert part["jlcpcb_stock"] == 150
    assert part["mpn"] == "P1"
    assert part["price_tiers"][0]["price"] == 0.01


def test_refresh_merges_jlcpcb_and_lcsc_and_survives_missing_lcsc(isolated_db, monkeypatch):
    jlc_items = {
        "C1002": _jlc("C1002", "GZ1608D601TF", library="Basic", stock=795610),
        "C22365183": _jlc(
            "C22365183",
            "PMEG3020ER-FS",
            library="Extended",
            stock=2624,
            description="Diode 30V 2A SOD-123W",
            package="SOD-123W",
        ),
    }
    lcsc_items = {
        "C22365183": _lcsc(
            "C22365183",
            "PMEG3020ER-FS",
            stock=2620,
            price=0.0671,
            package="SOD-123W",
            description="Diode 30V 2A Surface Mount SOD-123W",
        ),
        "C1002": {"site": "lcsc", "code": None},
    }
    monkeypatch.setattr(library_db.jlcpcb, "lookup", lambda session, code: jlc_items.get(code))
    monkeypatch.setattr(library_db.lcsc, "product", lambda session, code: lcsc_items[code])
    result = library_db.refresh_codes(
        ["C1002", "C22365183"],
        jlc_session=object(),
        lcsc_session=object(),
    )
    assert result["ok"] is True
    assert result["jlcpcb_found"] == ["C1002", "C22365183"]
    assert result["lcsc_found"] == ["C22365183"]
    assert result["missing_lcsc"] == ["C1002"]
    assert result["errors"] == []

    c1002 = library_db.get_part("C1002")
    assert c1002["jlcpcb_class"] == "Basic"
    assert c1002["jlcpcb_stock"] == 795610
    assert c1002["lcsc_stock"] is None
    c223 = library_db.get_part("C22365183")
    assert c223["jlcpcb_class"] == "Extended"
    assert c223["jlcpcb_stock"] == 2624
    assert c223["lcsc_stock"] == 2620
    assert c223["lcsc_price_usd"] == 0.0671
    assert c223["lcsc_moq"] == 100


def test_refresh_reports_network_error_without_erasing_existing(isolated_db, monkeypatch):
    conn = library_db.connect()
    library_db.upsert_jlcpcb_part(conn, _jlc("C1001", "P1", stock=100))
    conn.commit()
    conn.close()

    def boom(session, code):
        raise RuntimeError("jlc down")

    monkeypatch.setattr(library_db.jlcpcb, "lookup", boom)
    monkeypatch.setattr(library_db.lcsc, "product", lambda session, code: _lcsc(code))
    result = library_db.refresh_codes(["C1001"], jlc_session=object(), lcsc_session=object())
    assert result["ok"] is False
    assert result["errors"][0]["site"] == "jlcpcb"
    part = library_db.get_part("C1001")
    assert part["jlcpcb_class"] == "Basic"
    assert part["jlcpcb_stock"] == 100
    assert part["lcsc_stock"] == 500


def test_import_bom_records_usage_idempotently_and_derives_project(isolated_db, tmp_path):
    bom = tmp_path / "P3" / "manufacturing" / "bom.csv"
    bom.parent.mkdir(parents=True)
    with bom.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "Refs",
                "LCSC Part",
                "Value",
                "Footprint",
                "Qty",
                "MPN",
                "Manufacturer",
                "Package",
                "JLCPCB Class",
                "JLCPCB Stock",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "Refs": "C1,C2",
                "LCSC Part": "C1001",
                "Value": "4.7u",
                "Footprint": "Capacitor_SMD:C_0603_1608Metric",
                "Qty": "2",
                "MPN": "P1",
                "Manufacturer": "Samsung",
                "Package": "0603",
                "JLCPCB Class": "Basic",
                "JLCPCB Stock": "1000",
            }
        )
        writer.writerow(
            {
                "Refs": "R1-R3",
                "LCSC Part": "C1002",
                "Value": "10k",
                "Footprint": "Resistor_SMD:R_0402_1005Metric",
                "Qty": "",
                "MPN": "P2",
                "Manufacturer": "UNI-ROYAL",
                "Package": "0402",
                "JLCPCB Class": "Extended",
                "JLCPCB Stock": "50",
            }
        )
        writer.writerow({"Refs": "J2", "LCSC Part": "", "Value": "BT2.0"})

    first = library_db.import_bom(bom)
    assert first["project"] == "P3"
    assert first["rows"] == 3
    assert first["imported_rows"] == 2
    assert first["unique_codes"] == 2
    assert first["parts_added"] == 2
    assert first["missing_lcsc_count"] == 1
    assert first["missing_lcsc_rows"][0]["refs"] == "J2"

    second = library_db.import_bom(bom)
    assert second["imported_rows"] == 2
    assert second["parts_added"] == 0
    status = library_db.status()
    assert status["parts"]["total"] == 2
    assert status["usage"] == {"rows": 2, "projects": 1, "parts": 2}
    part = library_db.get_part("C1002")
    assert part["usage_count"] == 1
    assert part["usage"][0]["qty"] == 3  # blank Qty expands R1-R3
    assert part["projects"] == ["P3"]
    assert part["jlcpcb_class"] == "Extended"
    assert part["jlcpcb_stock"] == 50


def test_import_bom_refresh_calls_refresh_once(isolated_db, tmp_path, monkeypatch):
    bom = tmp_path / "bom.csv"
    bom.write_text(
        "Refs,LCSC Part,Qty\nR1,C1001,1\nC1,C1002,1\n",
        encoding="utf-8",
    )
    captured = {}

    def fake_refresh(codes, **kwargs):
        captured["codes"] = list(codes)
        return {"ok": True}

    monkeypatch.setattr(library_db, "refresh_codes", fake_refresh)
    result = library_db.import_bom(bom, project="Test", refresh=True)
    assert result["refresh"] == {"ok": True}
    assert captured["codes"] == ["C1001", "C1002"]


def test_record_use_and_get_part(isolated_db):
    first = library_db.record_use(
        "C1001",
        project="P3",
        refs="C1,C2",
        value="4.7u",
        footprint="0603",
        qty=2,
    )
    assert first["ok"] is True
    library_db.record_use("C1001", project="P4", refs="C1", qty=1)
    part = library_db.get_part("C1001")
    assert part["usage_count"] == 2
    assert part["projects"] == ["P3", "P4"]
    assert {entry["project"] for entry in part["usage"]} == {"P3", "P4"}
    assert part["jlcpcb_class"] == "Unknown"


def test_search_ranks_basic_first_and_filters(isolated_db, monkeypatch):
    conn = library_db.connect()
    library_db.upsert_jlcpcb_part(conn, _jlc("C1001", "B10", library="Basic", stock=100))
    library_db.upsert_jlcpcb_part(
        conn,
        _jlc("C1002", "E10", library="Extended", stock=5000),
    )
    library_db.upsert_jlcpcb_part(
        conn,
        _jlc(
            "C1003",
            "B1K",
            library="Basic",
            stock=10,
            description="1kΩ ±1% 62.5mW 0402 Thick Film Resistor",
            parameters=[{"name": "Resistance", "value": "1kΩ"}],
        ),
    )
    library_db.upsert_jlcpcb_part(
        conn,
        _jlc(
            "C1004",
            "B10CAP",
            library="Basic",
            stock=500,
            description="4.7uF 16V X5R 0603 Ceramic Capacitor",
            package="0603",
            category="Multilayer Ceramic Capacitors MLCC - SMD/SMT",
        ),
    )
    conn.commit()
    conn.close()

    result = library_db.search_parts(query="0402", db_path=isolated_db)
    assert result["status"] == "ok"
    assert [item["lcsc_code"] for item in result["items"]] == ["C1001", "C1003", "C1002"]
    assert all(item["jlcpcb_class"] == "Basic" for item in result["items"][:2])

    basic = library_db.search_parts(query="0402", db_path=isolated_db, basic_only=True)
    assert [item["lcsc_code"] for item in basic["items"]] == ["C1001", "C1003"]

    option_req = parts_service._filter_requirements(
        package="0402",
        category="resistor",
        resistance="10",
    )
    filtered = library_db.search_parts(db_path=isolated_db, requirements=option_req)
    assert [item["lcsc_code"] for item in filtered["items"]] == ["C1001", "C1002"]

    cap_req = parts_service._filter_requirements(
        package="0603",
        category="capacitor",
        capacitance="4.7u",
        voltage_v="16",
    )
    caps = library_db.search_parts(db_path=isolated_db, requirements=cap_req)
    assert [item["lcsc_code"] for item in caps["items"]] == ["C1004"]

    low = library_db.search_parts(query="0402", db_path=isolated_db, min_stock=50)
    assert [item["lcsc_code"] for item in low["items"]] == ["C1001", "C1002"]
    in_stock = library_db.search_parts(query="0402", db_path=isolated_db, in_stock=True)
    assert len(in_stock["items"]) == 3


def test_search_used_only_and_project_filter(isolated_db):
    library_db.record_use("C1001", project="P3", refs="R1", qty=1)
    library_db.record_use("C1002", project="P4", refs="R1", qty=1)
    p3 = library_db.search_parts(db_path=isolated_db, used_only=True, project="P3")
    assert [item["lcsc_code"] for item in p3["items"]] == ["C1001"]
    assert p3["items"][0]["usage_count"] == 1
    assert p3["items"][0]["projects"] == ["P3"]
    any_used = library_db.search_parts(db_path=isolated_db, used_only=True)
    assert [item["lcsc_code"] for item in any_used["items"]] == ["C1001", "C1002"]


def test_search_missing_database_does_not_create_file(tmp_path):
    missing = tmp_path / "absent.sqlite3"
    result = library_db.search_parts(db_path=missing)
    assert result["status"] == "no_results"
    assert result["warnings"] == ["parts_db_not_initialized"]
    assert not missing.exists()


def test_services_database_status_and_core_tool(isolated_db):
    assert "parts_db" in legacy.CORE_TOOLS
    status = core_server.parts_db(action="status")
    assert status["exists"] is False
    library_db.record_use("C1001", project="P3", refs="R1", qty=1)
    status = core_server.parts_db(action="status")
    assert status["parts"]["total"] == 1
    assert status["usage"]["rows"] == 1
    fetched = core_server.parts_db(action="get", lcsc_code="C1001")
    assert fetched["found"] is True
    assert fetched["part"]["usage"][0]["project"] == "P3"


def test_online_parts_search_prefers_and_filters_basic_via_db(monkeypatch, tmp_path):
    db = tmp_path / "parts.sqlite3"
    monkeypatch.setenv("KICAD_MCP_PARTS_DB", str(db))
    conn = library_db.connect()
    library_db.upsert_jlcpcb_part(conn, _jlc("C1001", "BASIC10", stock=100))
    library_db.upsert_jlcpcb_part(
        conn,
        _jlc("C1002", "EXT10", library="Extended", stock=5000),
    )
    conn.commit()
    conn.close()
    items = [
        {"code": "C1002", "model": "EXT10", "package": "0402"},
        {"code": "C1001", "model": "BASIC10", "package": "0402"},
    ]
    monkeypatch.setattr(
        parts_service.lcsc,
        "search",
        lambda session, query, limit, catalog_ids=None: {"items": list(items)},
    )
    result = parts_service.search("10 ohm", site="lcsc", retries=0)
    assert [item["code"] for item in result["items"]] == ["C1001", "C1002"]
    assert result["items"][0]["jlcpcb_class"] == "Basic"
    assert result["items"][1]["jlcpcb_class"] == "Extended"
    only = parts_service.search("10 ohm", site="lcsc", retries=0, basic_only=True)
    assert [item["code"] for item in only["items"]] == ["C1001"]
    assert only["filtered_out"] == 1

    empty_db = tmp_path / "empty.sqlite3"
    monkeypatch.setenv("KICAD_MCP_PARTS_DB", str(empty_db))
    warned = parts_service.search("10 ohm", site="lcsc", retries=0, basic_only=True)
    assert any("basic_filter_unavailable" in warning for warning in warned["warnings"])
    assert not empty_db.exists()


def test_legacy_search_lcsc_uses_db_basic_fallback(monkeypatch, tmp_path):
    from kicad_mcp import server

    db = tmp_path / "parts.sqlite3"
    monkeypatch.setenv("KICAD_MCP_PARTS_DB", str(db))
    conn = library_db.connect()
    library_db.upsert_jlcpcb_part(conn, _jlc("C1001", "BASIC10"))
    conn.commit()
    conn.close()
    monkeypatch.setattr(
        server.lcsc,
        "search",
        lambda session, query, limit, page=1, catalog_ids=None: {
            "items": [{"code": "C1001"}, {"code": "C1002"}],
            "query": query,
        },
    )
    result = server.search_lcsc("10 ohm", basic_only=True)
    assert [item["code"] for item in result["items"]] == ["C1001"]
    assert "warnings" not in result
