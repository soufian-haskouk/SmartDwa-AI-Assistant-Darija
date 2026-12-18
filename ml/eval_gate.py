"""Évalue les règles de passage vers le générateur (symptoms_query) sur les prédictions XLM-R déjà produites (aucun entraînement).
Usage : python ml/eval_gate.py <dossier xlmr contenant seed11/*_predictions.csv> [seed=seed11]
Pour chaque politique : combien de VRAIES symptoms_query passent (rappel) et combien de questions HORS-SUJET fuient vers Atlas (fuite)."""
import sys, glob, os
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))
from app import health

root, seed = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "seed11")
dfs = [pd.read_csv(f, encoding="utf-8-sig") for f in glob.glob(os.path.join(root, seed, "*_predictions.csv")) if os.path.basename(f) in ("test_fresh_predictions.csv", "test_gold_predictions.csv", "test_predictions.csv")]
d = pd.concat(dfs, ignore_index=True).drop_duplicates("text")
d["lex"] = d.text.map(health.looks_like_health_question)
true_s, oos = d[d.label == "symptoms_query"], d[d.label == "out_of_scope"]
pols = {
  "actuelle (intent OU lexique)": lambda r: r.lex or r.pred == "symptoms_query",
  "intent seul": lambda r: r.pred == "symptoms_query",
}
for tau in (0.8, 0.9, 0.95, 0.99):
    pols[f"intent conf>={tau} OU lexique"] = (lambda t: lambda r: r.lex or (r.pred == "symptoms_query" and r.conf >= t))(tau)
    pols[f"intent conf>={tau} ET lexique"] = (lambda t: lambda r: r.lex and r.pred == "symptoms_query" and r.conf >= t)(tau)
pols["lexique seul"] = lambda r: r.lex
rows = []
for k, f in pols.items():
    a = true_s.apply(f, axis=1).sum(); b = oos.apply(f, axis=1).sum()
    rows.append(dict(politique=k, vraies_symptoms=f"{a}/{len(true_s)}", rappel=round(a / len(true_s), 3), fuite_hors_sujet=f"{b}/{len(oos)}", fuite=round(b / len(oos), 3)))
out = pd.DataFrame(rows); print(out.to_string(index=False))
out.to_csv(Path(root) / "gate_policies.csv", index=False)
