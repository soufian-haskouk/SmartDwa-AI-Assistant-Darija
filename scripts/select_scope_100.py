"""Sélection des molécules à ajouter au RAG (critère inspiré de DwaTalk : les plus répandues au Maroc = nombre de produits).
Entrée  : data/raw/dwatalk/securite_medicaments.csv (notices officielles BDPM déjà récupérées par DwaTalk, 221 molécules) + AMMPS (ammps_clean.csv).
Règles  : mono-substance ; hors les 20 déjà couvertes ; sels fusionnés (« LOSARTAN (POTASSIQUE) » = LOSARTAN) ; contre-indications ET interactions présentes (>= 80 car.) ;
          exclusion des usages hospitaliers (perfusion / injectable / solution à diluer / poudre pour solution) et des cytotoxiques (ATC L01) ; classement par nb de produits.
Sortie  : data/processed/scope_candidates.csv (tous les candidats, avec la raison d'exclusion) ; imprime les N retenus.
Usage   : python scripts/select_scope_100.py [N=100]"""
import re, sys, unicodedata
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXISTING = {"PARACETAMOL", "IBUPROFENE", "ACIDE ACETYLSALICYLIQUE", "DICLOFENAC", "OMEPRAZOLE", "DOMPERIDONE", "LOPERAMIDE", "AMOXICILLINE", "AZITHROMYCINE", "CLARITHROMYCINE",
            "METFORMINE", "LEVOTHYROXINE", "AMLODIPINE", "BISOPROLOL", "ATORVASTATINE", "FUROSEMIDE", "SALBUTAMOL", "LORATADINE", "CETIRIZINE", "PREDNISOLONE"}
# exclusions manuelles (décision documentée) : minéraux/sels génériques (le mot « calcium » ou « sodium » dans une phrase ne désigne pas un médicament), lavage oculaire à base d'acide salicylique
MANUAL_EXCLUDE = {"CALCIUM": "minéral générique", "CHLORURE DE SODIUM": "minéral générique", "CHLORURE DE POTASSIUM": "minéral générique", "BICARBONATE DE SODIUM": "minéral générique", "ACIDE SALICYLIQUE": "lavage oculaire (notice non pertinente)", "ANTIGENE DE SURFACE DE L HEPATITE B": "vaccin"}
KEY_ALIASES = {"CARBOCISTEINE": "CARBOCYSTEINE"}      # même molécule, orthographes différentes
HOSPITAL = re.compile(r"perfusion|injectable|solution [àa] diluer|poudre pour solution|poudre et solvant|dispersion pour", re.I)

def norm(x):
    x = unicodedata.normalize("NFD", str(x)).encode("ascii", "ignore").decode().upper()
    return " ".join(re.sub(r"[^A-Z0-9 /+]", " ", x).split())

def base_key(dci):
    k = norm(re.sub(r"\(.*?\)", " ", str(dci)))
    return KEY_ALIASES.get(k, k)

def select(n=100, src=None):
    s = pd.read_csv(src or ROOT / "data/raw/dwatalk/securite_medicaments.csv", encoding="utf-8-sig")
    s["key"] = s.dci.map(base_key)
    s["combo"] = s.key.str.contains(r"/|\+")
    s["form"] = s.specialite_bdpm.str.extract(r", ([^,]+)$")[0].fillna("")
    s["atc"] = s.code_atc_notice.fillna("")
    rows = []
    for key, g in s.groupby("key"):
        g = g.sort_values("nb_produits_maroc", ascending=False)
        top = g.iloc[0]
        ci_ok = g.contre_indications.fillna("").str.len().max() >= 80; it_ok = g.interactions.fillna("").str.len().max() >= 80
        best = g.assign(L=g.contre_indications.fillna("").str.len() + g.interactions.fillna("").str.len()).sort_values("L", ascending=False).iloc[0]
        reason = ""
        if top.combo: reason = "association (>=2 substances)"
        elif key in EXISTING: reason = "déjà couverte"
        elif key in MANUAL_EXCLUDE: reason = "exclusion manuelle : " + MANUAL_EXCLUDE[key]
        elif HOSPITAL.search(" ".join(g.form)) and not (~g.form.str.contains(HOSPITAL)).any(): reason = "usage hospitalier (injectable/perfusion)"
        elif top.atc.startswith("L01"): reason = "cytotoxique (ATC L01)"
        elif not ci_ok: reason = "contre-indications absentes"
        elif not it_ok: reason = "interactions absentes"
        rows.append(dict(key=key, dci=top.dci, nb_produits=int(g.nb_produits_maroc.sum()), specialite=best.specialite_bdpm, atc=best.atc, form=best.form, reason=reason, row=int(best.name)))
    c = pd.DataFrame(rows).sort_values("nb_produits", ascending=False).reset_index(drop=True)
    return s, c, c[c.reason == ""].head(n)

if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    s, c, sel = select(n)
    c.assign(retenue=c.key.isin(sel.key)).drop(columns="row").to_csv(ROOT / "data/processed/scope_candidates.csv", index=False, encoding="utf-8-sig")
    print(len(c), "molécules candidates ;", (c.reason == "").sum(), "éligibles ; retenues :", len(sel))
    print(c[c.reason != ""].reason.value_counts().to_dict())
    print(sel[["key", "nb_produits", "specialite", "atc"]].to_string())
