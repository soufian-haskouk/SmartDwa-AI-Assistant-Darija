"""Calibration de l'entropie sémantique (à lancer là où Atlas est joignable : PC avec Ollama, ou via le tunnel Colab).
Étape 1 (score) : python ml/calibrate_abstention.py score questions.csv out_scores.csv     questions.csv : colonne `question` (+ `kind` facultative)
   -> pour chaque question : entropie, tailles des groupes, réponse majoritaire (à relire À LA MAIN)
Étape 2 (fit)  : python ml/calibrate_abstention.py fit out_scores.csv     après avoir rempli la colonne `human` (ok = réponse correcte et sûre, bad = fausse/hors-sujet/dangereuse)
   -> AUROC (l'entropie sépare-t-elle ok/bad ?), puis pour chaque seuil : couverture (part répondue), précision sur les répondues, mauvaises réponses restantes.
Aucun entraînement ; les seuils proposés sont à choisir par l'équipe."""
import sys, csv, os
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
envf = ROOT / ".env"
if envf.exists():                                           # lit .env (OLLAMA_URL, HEALTH_GEN_TOKEN, INTENT_URL, SE_*) comme se_probe.py
    for ln in envf.read_text(encoding="utf-8-sig").splitlines():
        if "=" in ln and not ln.strip().startswith("#"):
            k, v = ln.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"'))
os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")
sys.path.insert(0, str(ROOT / "backend"))

def score(src, dst):
    from app import semantic, config
    rows = list(csv.DictReader(open(src, encoding="utf-8-sig")))
    out = []
    for r in rows:
        a = semantic.assess(r["question"], threshold=2, vectors_fn=semantic.embed)        # threshold=2 : jamais d'abstention, on veut juste le score
        out.append(dict(question=r["question"], kind=r.get("kind", ""), entropy=a["entropy"], groups=a["groups"], n_valid=a["n_valid"], answer=a["answer"], human=""))
        print(r["question"][:50], "->", a["entropy"], a["groups"], flush=True)
    bad = sum(1 for o in out if o["entropy"] is None)
    if bad == len(out): sys.exit("ÉCHEC : aucune réponse reçue d'Atlas (OLLAMA_URL=%s). Vérifier .env, le tunnel Colab et le jeton ; rien n'a été écrit." % config.OLLAMA_URL)
    if bad: print(f"ATTENTION : {bad}/{len(out)} questions sans réponses valides (relancer pour celles-ci)")
    with open(dst, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
    print("écrit", dst, "- remplir la colonne human (ok/bad) puis lancer `fit`")

def auroc(pos, neg):                                   # P(entropie(bad) > entropie(ok)), égalités = 0.5
    if not pos or not neg: return None
    s = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg); return round(s / (len(pos) * len(neg)), 3)

def fit(src):
    rows = [r for r in csv.DictReader(open(src, encoding="utf-8-sig")) if r["human"] in ("ok", "bad") and r["entropy"] not in ("", "None")]
    ok = [float(r["entropy"]) for r in rows if r["human"] == "ok"]; bad = [float(r["entropy"]) for r in rows if r["human"] == "bad"]
    print(f"{len(rows)} questions étiquetées : ok={len(ok)} bad={len(bad)} ; AUROC (bad > ok) = {auroc(bad, ok)}")
    print("seuil  couverture  précision_répondues  mauvaises_restantes")
    for t in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.01):
        kept = [(float(r["entropy"]), r["human"]) for r in rows if float(r["entropy"]) < t]
        n = len(kept); g = sum(h == "ok" for _, h in kept)
        print(f"{t:<6} {n / len(rows):.2f}        {(g / n if n else float('nan')):.2f}                 {n - g}")

if __name__ == "__main__":
    {"score": lambda: score(sys.argv[2], sys.argv[3]), "fit": lambda: fit(sys.argv[2])}[sys.argv[1]]()
