"""Molécules ajoutées au périmètre en plus des 20 d'origine (data/processed/scope_extra.json, généré par scripts/build_scope_extra.py).
Absent => comportement historique (20 molécules)."""
import json
from functools import lru_cache
from . import config


@lru_cache(maxsize=1)
def extra() -> dict:
    p = config.PROCESSED / "scope_extra.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def reset():
    extra.cache_clear()
