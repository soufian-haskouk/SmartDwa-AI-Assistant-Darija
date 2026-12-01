"""Périmètre élargi (20 RCP + 80 notices BDPM) : couverture, étiquetage honnête de la source, interactions sans table curée."""
import json, os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
os.environ["PROJECT_ROOT"] = str(ROOT)
sys.path.insert(0, str(ROOT / "backend"))
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app import scope


def chat(q):
    with TestClient(app) as c:
        return c.post("/chat", json={"message": q}).json()


def test_extra_scope_size_and_chunks():
    ex = scope.extra()
    assert len(ex) == 80
    chunks = [json.loads(l) for l in open(ROOT / "data/rag/chunks.jsonl", encoding="utf-8")]
    assert len({c["substance_id"] for c in chunks}) == 100
    notice = [c for c in chunks if c.get("doc") == "notice"]
    assert notice and all(c["section"] in ("4.3", "4.5") for c in notice)
    for sid in ex:     # chaque molécule ajoutée a au moins un chunk 4.3 et un 4.5
        secs = {c["section"] for c in notice if c["substance_id"] == sid}
        assert {"4.3", "4.5"} <= secs, sid


def test_original_20_untouched():
    chunks = [json.loads(l) for l in open(ROOT / "data/rag/chunks.jsonl", encoding="utf-8")]
    assert sum(1 for c in chunks if c.get("doc", "rcp") == "rcp") == 239


@pytest.mark.parametrize("name", ["Tramadol", "Losartan", "Metronidazole", "Clopidogrel", "Sertraline"])
def test_contraindication_on_new_substance_labels_notice(name):
    r = chat(f"موانع استعمال {name}")
    assert r["route"] == "contraindication" and r["rag_used"]
    assert "BDPM" in r["answer"] and "RCP" not in r["answer"]
    assert all(p["source"].startswith("Notice BDPM") for p in r["passages"])


def test_original_substance_still_says_rcp():
    r = chat("موانع استعمال Doliprane")
    assert r["route"] == "contraindication" and "RCP" in r["answer"]


def test_pair_from_extra_table_is_found_with_unreviewed_warning():
    r = chat("clopidogrel w omeprazole wach 3adi")
    assert r["route"] == "interaction" and r["interactions"] and r["passages"]
    assert "ما راجعوش صيدلي" in r["answer"] and "ما لقيتش تداخل" not in r["answer"]


def test_low_confidence_pair_shows_no_level():
    import pandas as pd
    p = pd.read_csv(ROOT / "data/processed/interaction_pairs_extra.csv", encoding="utf-8-sig")
    rv = pd.read_csv(ROOT / "data/processed/interactions_reviewed_extra.csv", encoding="utf-8-sig").set_index("pair")
    low = p[(p.engine_level_max.isna())]
    assert len(low) > 0
    shown = p[p.engine_level_max.notna()]
    assert all(rv.loc[x, "confidence"] in ("medium", "high") and rv.loc[x, "level_basis"] != "ai_default" for x in shown.pair)
    r = chat("fluconazole w simvastatine wach 3adi")   # lecture de faible confiance -> gravité non déterminée
    assert "الخطورة ما تحدداتش" in r["answer"]


def test_extra_tables_consistent():
    import pandas as pd
    full = pd.read_csv(ROOT / "data/processed/interactions_reviewed_extra.csv", encoding="utf-8-sig")
    no = pd.read_csv(ROOT / "data/processed/class_matches_not_applied_extra.csv", encoding="utf-8-sig")
    p = pd.read_csv(ROOT / "data/processed/interaction_pairs_extra.csv", encoding="utf-8-sig")
    assert len(full) == 925 and len(no) == (full.applies == "no").sum() and len(p) == len(full) - len(no)
    assert (full.quotes_verified == "yes").all() and full.review_status.eq("AI_READ_NEEDS_HUMAN_CHECK").all()
    orig = set(pd.read_csv(ROOT / "data/processed/interaction_pairs.csv", encoding="utf-8-sig").pair)
    assert not (orig & set(p.pair))      # la table d'origine (29 paires) n'est pas écrasée


def test_original_pair_untouched():
    r = chat("clarithromycine w domperidone wach 3adi")
    assert r["interactions"] and r["interactions"][0]["level"] == 4


def test_pair_without_any_evidence_keeps_cautious_message():
    r = chat("metronidazole w fluconazole wach 3adi")
    assert not r["passages"] and "سول الصيدلي" in r["answer"]


def test_price_for_new_brand():
    r = chat("combien coûte Cozaar")
    assert r["route"] == "price"


def test_health_reports_both_pair_tables():
    with TestClient(app) as c:
        h = c.get("/health").json()
        assert h["interaction_pairs"] == 29 and h["interaction_pairs_extra"] == 811 and h["rag_chunks"] == 677
