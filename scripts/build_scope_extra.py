"""Élargit le périmètre du RAG de 20 à ~120 molécules, SANS toucher aux 20 d'origine ni à leurs chunks RCP.
Ce que fait ce script (idempotent : on peut le relancer) :
  1. sélectionne les molécules (scripts/select_scope_100.py) ;
  2. crée data/rag/chunks_notice.jsonl : contre-indications (section « 4.3 ») et interactions (section « 4.5 ») tirées des NOTICES officielles BDPM
     (texte récupéré par DwaTalk, conservé mot pour mot) ; chaque chunk porte `doc="notice"` et le nom de la spécialité de référence ;
  3. fusionne chunks.jsonl = chunks RCP (20 molécules) + chunks notice ;
  4. écrit data/processed/scope_extra.json (noms, graphies arabes, classes) lu par le linker, le catalogue et le RAG ;
  5. met à jour alias_table.csv : ajoute les noms de molécules et RE-ÉTIQUETTE les marques CNOPS mono-substance déjà présentes en « OUT:<DCI> » ;
  6. écrit data/processed/scope_extra_report.csv.
⚠️ Les notices décrivent la MOLÉCULE d'après une spécialité de référence (colonne `product`) : conditionnement, dosage et titulaire marocains peuvent différer.
⚠️ Les graphies arabes sont des semences écrites par l'IA (source « manual-seed-REVIEW »).
Usage : python scripts/build_scope_extra.py [N=100]"""
import json, re, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT / "backend"))
import select_scope_100 as SEL
import scope_extra_meta as META
from app.rag.chunking import make_chunks            # même découpeur que pour les RCP
import drug_linker as DL

P, RAG = ROOT / "data" / "processed", ROOT / "data" / "rag"
SECTIONS = {"contre_indications": ("4.3", "contre-indications"), "interactions": ("4.5", "interactions médicamenteuses")}

def stem(key):
    return re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_")

def build_chunks(s, sel):
    out = []
    for r in sel.itertuples():
        row = s.loc[r.row]
        for field, (sec, label) in SECTIONS.items():
            txt = str(row[field])
            if txt in ("nan", ""): continue
            for i, (cat, t) in enumerate(make_chunks(txt)):
                out.append(dict(id=f"{stem(r.key)}_{sec}_{i:02d}", substance_id=r.key, stem=stem(r.key), section=sec, category=cat, product=str(row.specialite_bdpm),
                                source=f"Notice BDPM {r.key} ({row.specialite_bdpm}) — {label}", doc="notice", source_url=str(row.source_url), text=t))
    return out

def main(n=100):
    s, cand, sel = SEL.select(n)
    unknown = set(sel.key) - set(META.M)
    assert not unknown, f"métadonnées manquantes : {unknown}"
    # ---- 2/3 chunks
    nch = build_chunks(s, sel)
    RAG.mkdir(parents=True, exist_ok=True)
    with open(RAG / "chunks_notice.jsonl", "w", encoding="utf-8") as f:
        for c in nch: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    base = [json.loads(l) for l in open(RAG / "chunks.jsonl", encoding="utf-8")]
    base = [c for c in base if c.get("doc") != "notice"]               # idempotence
    with open(RAG / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in base + nch: f.write(json.dumps(c, ensure_ascii=False) + "\n")
    if (RAG / "embeddings.npy").exists(): print("⚠️ embeddings.npy existe : il est périmé (les lignes ne correspondent plus) -> relancer build_rag_index.py --embedder e5")
    # ---- 4 scope_extra.json
    extra = {}
    for r in sel.itertuples():
        disp, names, ar, cls, terms = META.M[r.key]
        extra[r.key] = dict(display=disp, names=names, ar=ar, cls=cls, terms=[(t, "class") for t in terms] + [(nm, "name") for nm in names],
                            reference_product=r.specialite, nb_produits_maroc=int(r.nb_produits))
    (P / "scope_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")
    # ---- 5 alias_table
    a = pd.read_csv(P / "alias_table.csv", dtype=str, keep_default_na=False)
    a = a[~a.source.isin(["scope-extra", "scope-extra-REVIEW"])]          # idempotence
    for out_sid in a[a.substance_id.str.startswith("OUT:")].substance_id.unique(): pass
    rel = 0
    key_of = {}                                                          # OUT:<norm DCI> -> clé nouvelle molécule (mono-substance exact uniquement)
    for k, m in extra.items():
        for nm in m["names"]: key_of["OUT:" + DL.normalize(nm).upper()] = k
        key_of["OUT:" + DL.normalize(k).upper()] = k
    mask = a.substance_id.isin(key_of)
    rel = int(mask.sum())
    a.loc[mask, "substance_id"] = a.loc[mask, "substance_id"].map(key_of)
    a.loc[mask & (a.alias_type == "brand_other"), "alias_type"] = "brand"
    a.loc[mask & (a.alias_type == "dci_other"), "alias_type"] = "dci"
    a.loc[mask & (a.source == "cnops-out"), "source"] = "cnops"
    add = []
    for k, m in extra.items():
        for nm in m["names"]: add.append(dict(alias=nm, alias_type="dci", lang="fr/en", substance_id=k, is_combination="False", source="scope-extra"))
        for nm in m["ar"]: add.append(dict(alias=nm, alias_type="dci", lang="ar", substance_id=k, is_combination="False", source="scope-extra-REVIEW"))
    add = pd.DataFrame(add); add["norm"] = add.alias.map(DL.normalize); add["skel"] = add.alias.map(DL.skeleton)
    a = pd.concat([a, add], ignore_index=True)
    a = a[a.norm.str.len() >= 3].drop_duplicates(subset=["norm", "substance_id"], keep="first").reset_index(drop=True)
    a.to_csv(P / "alias_table.csv", index=False, encoding="utf-8-sig")
    # ---- 6 rapport
    rep = []
    cc = pd.DataFrame(nch)
    for r in sel.itertuples():
        g = cc[cc.substance_id == r.key]
        rep.append(dict(substance=r.key, nb_produits_maroc=r.nb_produits, produit_reference=r.specialite, chunks_4_3=int((g.section == "4.3").sum()), chunks_4_5=int((g.section == "4.5").sum()),
                        marques_cnops_reliees=int(((a.substance_id == r.key) & (a.alias_type == "brand")).sum())))
    pd.DataFrame(rep).to_csv(P / "scope_extra_report.csv", index=False, encoding="utf-8-sig")
    print(f"{len(sel)} molécules | {len(nch)} chunks notice (+{len(base)} chunks RCP) | alias re-étiquetés OUT→in-scope : {rel} | alias ajoutés : {len(add)}")

if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 100)
