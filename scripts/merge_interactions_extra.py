"""Fusionne les lots relus (interaction_work/reviewed_XX.jsonl) en 3 tables :
  - interactions_reviewed_extra.csv     : toutes les lignes lues (une par paire) + citations + vérification
  - class_matches_not_applied_extra.csv : paires jugées « no » (jamais supprimées silencieusement)
  - interaction_pairs_extra.csv         : paires utilisables par le moteur (applies = yes ou review), même schéma que interaction_pairs.csv
Règle de prudence : le niveau n'est AFFICHÉ (engine_level_max) que si la lecture est de confiance medium/high, level_basis != ai_default et le texte clair ;
sinon niveau vide (= « interaction possible, gravité non déterminée ») + needs_review. Toute lecture reste une lecture IA non validée par un pharmacien.
Usage : python scripts/validate_interactions_review.py all && python scripts/merge_interactions_extra.py"""
import csv, glob, json
from pathlib import Path
import pandas as pd
ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "data/processed/interaction_work"; P = ROOT / "data/processed"

def main():
    batches = {json.loads(l)["pair_id"]: json.loads(l) for f in sorted(glob.glob(str(W / "batch_*.jsonl"))) for l in open(f, encoding="utf-8") if l.strip()}
    R = [json.loads(l) for f in sorted(glob.glob(str(W / "reviewed_*.jsonl"))) for l in open(f, encoding="utf-8") if l.strip()]
    assert len(R) == len(batches), (len(R), len(batches))
    full, no_rows, pair_rows = [], [], []
    for r in R:
        a, b = r["pair_id"].split("|"); pair = " | ".join(sorted([a, b]))
        refs = sorted({e["source_ref"] for e in batches[r["pair_id"]]["evidence"]})
        quotes = " || ".join(f'[{e["chunk_id"]}] {e["quote"]}' for e in r["evidence"])
        row = dict(pair=pair, drug_a=a, drug_b=b, applies=r["applies"], level=r["level"], level_basis=r["level_basis"], condition=r["condition"], dose_dependent=r["dose_dependent"],
                   effect_fr=r["effect_fr"], action_text=r["action_text"], evidence_quotes=quotes, confidence=r["confidence"], text_clarity=r["text_clarity"],
                   match_scope=r["match_scope"], reason_if_no=r["reason_if_no"], sources=" ; ".join(refs), review_status="AI_READ_NEEDS_HUMAN_CHECK", quotes_verified="yes")
        full.append(row)
        if r["applies"] == "no": no_rows.append(row); continue
        solid = r["applies"] == "yes" and r["confidence"] in ("medium", "high") and r["level_basis"] != "ai_default" and r["text_clarity"] == "clear" and r["level"] is not None
        pair_rows.append(dict(pair=pair, n_sources=len(refs), engine_level_max=(int(r["level"]) if solid else ""), levels_seen=(str(r["level"]) if r["level"] is not None else ""),
                              level_conflict=False, dose_dependent=bool(r["dose_dependent"]), needs_review=(not solid) or r["confidence"] == "low", source_ids=r["pair_id"], sources=" ; ".join(refs)))
    pd.DataFrame(full).to_csv(P / "interactions_reviewed_extra.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(no_rows).to_csv(P / "class_matches_not_applied_extra.csv", index=False, encoding="utf-8-sig")
    dfp = pd.DataFrame(pair_rows)
    assert dfp.pair.is_unique
    old = set(pd.read_csv(P / "interaction_pairs.csv", encoding="utf-8-sig").pair)
    dup = old & set(dfp.pair)
    if dup: print("⚠️ paires déjà présentes dans la table d'origine (l'originale prime) :", sorted(dup)[:5], len(dup))
    dfp = dfp[~dfp.pair.isin(old)]
    dfp.to_csv(P / "interaction_pairs_extra.csv", index=False, encoding="utf-8-sig")
    lv = dfp.engine_level_max.replace("", pd.NA).dropna().astype(int).value_counts().sort_index().to_dict()
    print(f"{len(full)} paires lues | utilisables {len(dfp)} (dont niveau affiché {sum(v for v in lv.values())} : {lv} ; niveau non déterminé {len(dfp) - sum(lv.values())}) | rejetées 'no' {len(no_rows)}")

if __name__ == "__main__":
    main()
