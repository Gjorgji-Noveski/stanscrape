"""Load config.yaml and merge CLI overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Criteria:
    min_area: float
    max_area: float
    min_price: float
    max_price: float


@dataclass
class Config:
    criteria: Criteria
    exclude_municipalities: list[str] = field(default_factory=list)
    exclude_words: list[str] = field(default_factory=list)
    reject_words: list[str] = field(default_factory=list)
    per_m2_band: tuple[float, float] = (500, 6000)
    include_unknown: bool = True
    mkd_per_eur: float = 61.5
    download_delay: float = 2.0
    screenshots: bool = True
    output_dir: Path = Path("output")
    data_dir: Path = Path("data")
    sites: dict[str, dict[str, Any]] = field(default_factory=dict)


def load_config(path: str | Path, overrides: dict[str, Any] | None = None) -> Config:
    path = Path(path)
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    base = path.parent

    crit = dict(raw.get("criteria") or {})
    for k, v in (overrides or {}).items():
        if v is not None:
            crit[k] = v
    missing = [k for k in ("min_area", "max_area", "min_price", "max_price") if crit.get(k) is None]
    if missing:
        raise SystemExit(f"Missing criteria (set in config.yaml or CLI): {', '.join(missing)}")
    criteria = Criteria(**{k: float(crit[k]) for k in ("min_area", "max_area", "min_price", "max_price")})
    if criteria.min_area > criteria.max_area or criteria.min_price > criteria.max_price:
        raise SystemExit("min must be <= max for area and price")

    band = raw.get("per_m2_band") or [500, 6000]
    return Config(
        criteria=criteria,
        exclude_municipalities=[str(x).lower() for x in raw.get("exclude_municipalities") or []],
        exclude_words=[str(x) for x in raw.get("exclude_words") or []],
        reject_words=[str(x) for x in raw.get("reject_words") or []],
        per_m2_band=(float(band[0]), float(band[1])),
        include_unknown=bool(raw.get("include_unknown", True)),
        mkd_per_eur=float(raw.get("mkd_per_eur", 61.5)),
        download_delay=max(2.0, float(raw.get("download_delay", 2.0))),
        screenshots=bool(raw.get("screenshots", True)),
        output_dir=(base / raw.get("output_dir", "output")).resolve(),
        data_dir=(base / raw.get("data_dir", "data")).resolve(),
        sites=raw.get("sites") or {},
    )
