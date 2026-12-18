"""Entropie sémantique (Semantic Entropy, Farquhar et al. 2024, version discrète) pour le générateur Atlas.

Idée : on pose la même question N fois avec une température > 0. Si le modèle « sait », les N réponses disent la même chose (même avec des mots différents)
-> 1 seul groupe de sens -> entropie ~0. S'il invente, les réponses se contredisent -> plusieurs groupes -> entropie haute -> on s'abstient.
Étapes : (1) échantillonner N réponses ; (2) regrouper par sens (cosinus d'embeddings multilingues via {INTENT_URL}/embed, sinon Jaccard lexical) ;
(3) entropie de la distribution des groupes, normalisée par log N ; (4) abstention si >= seuil, sinon réponse du plus gros groupe.
Limites : une erreur COHÉRENTE (le modèle se trompe toujours pareil) n'est pas détectée ; latence x N ; qualité des embeddings en darija non mesurée."""
import math, re, logging
from concurrent.futures import ThreadPoolExecutor
import httpx
from . import config
from .intent_text import norm_text

log = logging.getLogger("smartdwa.semantic")
ABSTAIN_TEXT = "ما كنتأكدش من الجواب على هاد السؤال، وما بغيتش نعطيك معلومة غالطة. سول الصيدلي أو الطبيب."

# ---------------------------------------------------------------- échantillonnage
def sample_answers(question: str, n: int, temperature: float, one=None) -> list[str]:
    """n réponses indépendantes (en parallèle). `one(question, temperature) -> str|None` est injectable pour les tests."""
    from . import health
    one = one or health.generate_sample
    with ThreadPoolExecutor(max_workers=min(n, 5)) as ex:
        out = list(ex.map(lambda _: one(question, temperature), range(n)))
    return [a for a in out if a and a.strip()]

# ---------------------------------------------------------------- similarité
_TOK = re.compile(r"\w+", re.U)
def _toks(t: str) -> set[str]:
    return {w for w in _TOK.findall(norm_text(t)) if len(w) > 2}

def jaccard(a: str, b: str) -> float:
    A, B = _toks(a), _toks(b)
    return len(A & B) / len(A | B) if (A or B) else 1.0

def embed(texts: list[str]) -> list[list[float]] | None:
    """vecteurs via le serveur Colab ({INTENT_URL}/embed) ; None si indisponible (repli lexical)"""
    if config.SE_EMBED == "lexical" or not config.INTENT_URL: return None
    hdr = {"Authorization": f"Bearer {config.INTENT_TOKEN}"} if config.INTENT_TOKEN else {}
    try:
        r = httpx.post(f"{config.INTENT_URL}/embed", json={"texts": texts}, headers=hdr, timeout=config.INTENT_TIMEOUT * 2)
        r.raise_for_status(); v = r.json()["vectors"]
        if len(v) != len(texts): raise ValueError("size mismatch")
        return v
    except Exception as e:
        log.warning("embeddings unavailable (lexical fallback): %s", type(e).__name__); return None

def _cos(u, v):
    nu, nv = math.sqrt(sum(x * x for x in u)), math.sqrt(sum(x * x for x in v))
    return sum(x * y for x, y in zip(u, v)) / (nu * nv) if nu and nv else 0.0

def cluster(answers: list[str], sim: float | None = None, vectors=None) -> list[list[int]]:
    """regroupement glouton : une réponse rejoint le premier groupe dont le représentant lui ressemble >= sim"""
    sim = config.SE_SIM if sim is None else sim
    if vectors is None: vectors = embed(answers) if len(answers) > 1 else None
    groups: list[list[int]] = []
    for i, a in enumerate(answers):
        for g in groups:
            j = g[0]
            s = _cos(vectors[i], vectors[j]) if vectors else jaccard(a, answers[j])
            if s >= sim: g.append(i); break
        else: groups.append([i])
    return groups

def entropy(groups: list[list[int]], n: int | None = None) -> float:
    """entropie des tailles de groupes, normalisée par log(n) -> [0,1] (0 = tous d'accord, 1 = tous différents)"""
    n = n or sum(len(g) for g in groups)
    if n <= 1: return 0.0
    h = -sum((len(g) / n) * math.log(len(g) / n) for g in groups)
    return round(max(0.0, h / math.log(n)), 4)

def assess(question: str, n=None, temperature=None, threshold=None, one=None, vectors_fn=None) -> dict:
    """{abstain, entropy, groups, answer, n_valid, reason} ; abstention aussi si trop peu de réponses valides (serveur HS)"""
    n = n or config.SE_SAMPLES; threshold = config.SE_THRESHOLD if threshold is None else threshold
    ans = sample_answers(question, n, config.SE_TEMPERATURE if temperature is None else temperature, one)
    if len(ans) < max(2, (n + 1) // 2):
        return dict(abstain=True, entropy=None, groups=[], answer=None, n_valid=len(ans), reason="too_few_samples")
    vec = vectors_fn(ans) if vectors_fn else None
    groups = cluster(ans, vectors=vec)
    h = entropy(groups, len(ans))
    best = max(groups, key=len)
    rep = min((ans[i] for i in best), key=lambda a: abs(len(a) - sum(len(ans[i]) for i in best) / len(best)))   # réponse médiane du groupe majoritaire
    return dict(abstain=h >= threshold, entropy=h, groups=[len(g) for g in groups], answer=rep, n_valid=len(ans), reason="semantic_entropy" if h >= threshold else "")
