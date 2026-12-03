"""Domain models used by the service layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class Revision:
    path: str
    sha256: str | None
    exists: bool
    mtime: str | None = None
    size: int | None = None

    @classmethod
    def from_dict(cls, data: dict) -> "Revision":
        return cls(
            path=str(data.get("path") or ""),
            sha256=data.get("sha256"),
            exists=bool(data.get("exists")),
            mtime=data.get("mtime"),
            size=data.get("size"),
        )


@dataclass
class BoardSummary:
    board_size: dict | None = None
    board_thickness_mm: float | None = None
    stackup: list[dict] | None = None
    layers: list[str] = field(default_factory=list)
    copper_layers: int | None = None
    net_count: int | None = None
    nets: list[str] = field(default_factory=list)
    netclasses: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    footprint_count: int = 0
    unconnected_pad_count: int = 0

    def to_dict(self) -> dict:
        return {
            "board_size": self.board_size,
            "board_thickness_mm": self.board_thickness_mm,
            "stackup": self.stackup,
            "layers": self.layers,
            "copper_layers": self.copper_layers,
            "net_count": self.net_count,
            "nets": self.nets,
            "netclasses": self.netclasses,
            "stats": self.stats,
            "footprint_count": self.footprint_count,
            "unconnected_pad_count": self.unconnected_pad_count,
        }


@dataclass
class PowerRequirement:
    net: str
    current_a: float
    copper_oz: float | None = None
    temp_rise_c: float | None = None
    max_drop_mv: float | None = None
    external: bool = True

    @classmethod
    def from_value(cls, value: "PowerRequirement | dict") -> "PowerRequirement":
        if isinstance(value, cls):
            return value
        return cls(
            net=str(value.get("net") or ""),
            current_a=float(value.get("current_a") or 0),
            copper_oz=value.get("copper_oz"),
            temp_rise_c=value.get("temp_rise_c"),
            max_drop_mv=value.get("max_drop_mv"),
            external=bool(value.get("external", True)),
        )


@dataclass
class PowerResult:
    net: str
    status: str
    required_width_mm: float
    min_width_mm: float | None
    estimated_drop_mv: float | None
    reason: str
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReviewReport:
    status: str
    board: dict
    schematic: dict | None
    manufacturing: dict | None
    findings: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ok": True,
            "status": self.status,
            "board": self.board,
            "schematic": self.schematic,
            "manufacturing": self.manufacturing,
            "findings": self.findings,
        }
