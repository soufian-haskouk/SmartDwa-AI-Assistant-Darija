"""Candidats d'interactions pour le périmètre élargi (100 molécules) : pour chaque chunk §4.5, on cherche la mention (nom ou classe) d'une AUTRE molécule du périmètre.
Sortie : data/processed/interaction_candidates_extra.csv (une ligne par paire ordonnée source→cible + extrait) ; n'écrase rien d'existant.
Ne concerne que les paires dont au moins une molécule fait partie des 80 ajoutées (les 29 paires d'origine restent telles quelles).
Usage : python scripts/build_interactions_extra.py"""
import csv, importlib.util, json, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from app import scope
from app.rag import lexicon

spec = importlib.util.spec_from_file_location("ers", ROOT / "scripts" / "extract_rcp_sections.py")
ers = importlib.util.module_from_spec(spec); spec.loader.exec_module(ers)
TERMS = {k: [(t, ty) for t, ty in v] for k, v in ers.TERMS.items()}
for k, e in scope.extra().items(): TERMS[k] = [(t, ty) for t, ty in e["terms"]]
NEW = set(scope.extra())
GENERIC_CLASS = {"diuretiques", "antibiotiques", "antidepresseurs", "antipsychotiques", "neuroleptiques"}   # trop larges seuls : classe acceptée seulement avec un nom ou un contexte

def excerpt_orig(text, term, maxlen=650):
    """phrases du texte ORIGINAL contenant le terme (comparaison sans accents/casse) + la phrase suivante ; borné à maxlen caractères"""
    segs = [x.strip() for x in re.split(r"(?<=[.;:!?])\s+|\n+", text) if x.strip()]
    t = lexicon.normalize(term)
    hit = [i for i, g in enumerate(segs) if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", lexicon.normalize(g))]
    if not hit: return " ".join(text.split())[:maxlen]
    i = hit[0]; out = " ".join(segs[max(0, i - 1):i + 2])
    return out[:maxlen]

def write_packets(rows, chunks, n_batches=10, per_dir=2):
    """Un paquet par paire non ordonnée (preuves des deux sens, <= per_dir par sens), réparti en lots équilibrés pour la relecture."""
    import collections
    info = {c["id"]: c for c in chunks}
    ex = scope.extra()
    nb = {k: ex[k].get("nb_produits_maroc", 0) for k in ex}
    by = collections.defaultdict(list)
    for r in rows: by[tuple(sorted((r["source"], r["target"])))].append(r)
    packets = []
    for (x, y), rs in by.items():
        ev = []
        for sa, sb in ((x, y), (y, x)):
            L = sorted([r for r in rs if r["source"] == sa and r["target"] == sb], key=lambda r: (r["match_type"] != "name", len(r["excerpt"])))
            seen_c = set()
            for r in L:
                if r["chunk_id"] in seen_c: continue
                seen_c.add(r["chunk_id"]); ev.append(dict(direction=f"{sa} -> {sb}", chunk_id=r["chunk_id"], doc=r["doc"], match_type=r["match_type"], matched_term=r["matched_term"], excerpt=r["excerpt"], source_ref=r["source_ref"]))
                if len([e for e in ev if e["direction"] == f"{sa} -> {sb}"]) >= per_dir: break
        has_name = any(e["match_type"] == "name" for e in ev)
        packets.append(dict(pair_id=f"{x}|{y}", a=x, b=y, a_class=ex.get(x, {}).get("cls", ""), b_class=ex.get(y, {}).get("cls", ""), has_name=has_name,
                            pop=nb.get(x, 0) + nb.get(y, 0), evidence=ev))
    packets.sort(key=lambda p: (not p["has_name"], -p["pop"]))
    work = ROOT / "data/processed/interaction_work"; work.mkdir(exist_ok=True)
    for i in range(n_batches):
        with open(work / f"batch_{i:02d}.jsonl", "w", encoding="utf-8") as f:
            for p in packets[i::n_batches]: f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(len(packets), "paquets ->", work)

def main():
    chunks = [json.loads(l) for l in open(ROOT / "data/rag/chunks.jsonl", encoding="utf-8")]
    rows, seen = [], set()
    for c in chunks:
        if c["section"] != "4.5": continue
        a = c["substance_id"]; n = lexicon.normalize(c["text"])
        for b, tl in TERMS.items():
            if b == a or (a not in NEW and b not in NEW): continue
            for term, ty in tl:
                t = lexicon.normalize(term)
                mo = re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", n) if len(t) > 3 else None
                if not mo: continue
                key = (a, b, ty, term, c["id"])
                if key in seen: continue
                seen.add(key)
                rows.append(dict(source=a, target=b, match_type=ty, matched_term=term, chunk_id=c["id"], doc=c.get("doc", "rcp"), excerpt=excerpt_orig(c["text"], term), source_ref=c["source"]))
    out = ROOT / "data/processed/interaction_candidates_extra.csv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    write_packets(rows, chunks)
    pairs = {tuple(sorted((r["source"], r["target"]))) for r in rows}
    names = {tuple(sorted((r["source"], r["target"]))) for r in rows if r["match_type"] == "name"}
    print(len(rows), "mentions ;", len(pairs), "paires non ordonnées ;", len(names), "avec au moins une mention par NOM ->", out)

if __name__ == "__main__":
    main()
