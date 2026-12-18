"""Diagnostic de l'entropie sémantique sur UNE ou plusieurs questions (aucun entraînement, ne modifie rien).
Usage (depuis la racine du projet, .env présent avec OLLAMA_URL / HEALTH_GEN_TOKEN / INTENT_URL) :
    pip install httpx
    python ml/se_probe.py "بدات كتجيني حريق في المعدة من بعد الماكلة، واش عادي؟" [autres questions...]
    python ml/se_probe.py --file ml/abstention_questions.csv      (colonne question)
Pour chaque question : les N réponses, la matrice de similarité (embeddings ET Jaccard), l'état de /embed, puis l'entropie obtenue
pour plusieurs seuils de similarité SE_SIM. Sert à choisir SE_SIM et SE_THRESHOLD AVANT de réactiver USE_SEMANTIC_ENTROPY."""
import os, sys, csv, itertools
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
envf = ROOT / ".env"
if envf.exists():                                           # mini-lecteur .env (sans dépendance)
    for ln in envf.read_text(encoding="utf-8-sig").splitlines():
        if "=" in ln and not ln.strip().startswith("#"):
            k, v = ln.split("=", 1); os.environ.setdefault(k.strip(), v.strip().strip('"'))
os.environ.setdefault("OLLAMA_URL", "http://localhost:11434")
sys.path.insert(0, str(ROOT / "backend"))
from app import config, health, semantic

args = sys.argv[1:]
if args and args[0] == "--file":
    qs = [r["question"] for r in csv.DictReader(open(args[1], encoding="utf-8-sig"))]
else:
    qs = args
if not qs: sys.exit(__doc__)

N, T = config.SE_SAMPLES, config.SE_TEMPERATURE
print(f"OLLAMA_URL={config.OLLAMA_URL}  INTENT_URL={config.INTENT_URL or '(vide)'}  N={N} T={T} SE_SIM={config.SE_SIM} SE_THRESHOLD={config.SE_THRESHOLD}\n")
for q in qs:
    print("=" * 90, "\nQ:", q)
    ans = semantic.sample_answers(q, N, T)
    print(f"{len(ans)}/{N} réponses valides")
    if len(ans) < 2: print("  -> trop peu de réponses : problème Ollama/tunnel (voir HEALTH_GEN_TOKEN, timeout)\n"); continue
    for i, a in enumerate(ans): print(f"  [{i}] {a[:160]}")
    vec = semantic.embed(ans)
    print("  /embed :", "OK" if vec else "INDISPONIBLE (repli Jaccard) -> vérifier INTENT_URL, jeton, serveur d'intention, 1er appel lent (chargement du modèle)")
    idx = range(len(ans))
    def mat(f, name):
        print(f"  similarité {name} (lignes = réponses) :")
        for i in idx: print("   ", " ".join(f"{f(i, j):.2f}" for j in idx))
    mat(lambda i, j: semantic.jaccard(ans[i], ans[j]), "Jaccard")
    if vec: mat(lambda i, j: semantic._cos(vec[i], vec[j]), "embeddings")
    print("  entropie selon SE_SIM :")
    for sim in (0.5, 0.6, 0.7, 0.8, 0.9):
        g = semantic.cluster(ans, sim=sim, vectors=vec)
        print(f"    SE_SIM={sim}: groupes={[len(x) for x in g]} entropie={semantic.entropy(g, len(ans))}")
    print()
