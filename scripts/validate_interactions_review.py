"""Valide data/processed/interaction_work/reviewed_XX.jsonl : schéma, une ligne par paire du lot, citations retrouvées MOT POUR MOT (comparaison normalisée) dans le chunk cité.
Usage : python scripts/validate_interactions_review.py 00      (ou 'all')"""
import json, re, sys, glob, unicodedata
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
W = ROOT / "data/processed/interaction_work"

def nz(s):
    s = unicodedata.normalize("NFKD", str(s).lower()); s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("’", "'").replace("‘", "'").replace("«", '"').replace("»", '"')
    return re.sub(r"[^a-z0-9']+", " ", s).strip()

REQ = {"pair_id", "applies", "level", "level_basis", "condition", "dose_dependent", "effect_fr", "action_text", "evidence", "confidence", "text_clarity", "match_scope", "reason_if_no"}
def check(batch, quiet=False):
    chunks = {}
    for l in open(ROOT / "data/rag/chunks.jsonl", encoding="utf-8"):
        c = json.loads(l); chunks[c["id"]] = nz(c["text"])
    inp = [json.loads(l) for l in open(W / f"batch_{batch}.jsonl", encoding="utf-8")]
    ids = {p["pair_id"]: p for p in inp}
    out_path = W / f"reviewed_{batch}.jsonl"
    if not out_path.exists(): print("ERREUR : fichier de sortie absent", out_path); return 1
    errs, seen = [], set()
    for n, l in enumerate(open(out_path, encoding="utf-8"), 1):
        if not l.strip(): continue
        try: r = json.loads(l)
        except Exception as e: errs.append(f"ligne {n}: JSON invalide ({e})"); continue
        pid = r.get("pair_id")
        if pid not in ids: errs.append(f"ligne {n}: pair_id inconnu {pid}"); continue
        if pid in seen: errs.append(f"{pid}: doublon")
        seen.add(pid)
        miss = REQ - set(r)
        if miss: errs.append(f"{pid}: champs manquants {sorted(miss)}"); continue
        if r["applies"] not in ("yes", "no", "review"): errs.append(f"{pid}: applies invalide")
        if r["applies"] == "yes" and r["level"] not in (0, 1, 2, 3, 4): errs.append(f"{pid}: level invalide pour yes")
        if r["applies"] != "yes" and r["level"] is not None: errs.append(f"{pid}: level doit être null si applies != yes")
        if r["applies"] == "no" and not str(r["reason_if_no"]).strip(): errs.append(f"{pid}: reason_if_no vide")
        if r["level_basis"] not in ("rcp_heading", "rcp_wording", "notice_wording", "ai_default"): errs.append(f"{pid}: level_basis invalide")
        if r["confidence"] not in ("high", "medium", "low"): errs.append(f"{pid}: confidence invalide")
        if r["text_clarity"] not in ("clear", "ambiguous", "garbled"): errs.append(f"{pid}: text_clarity invalide")
        if r["match_scope"] not in ("name", "class", "both"): errs.append(f"{pid}: match_scope invalide")
        if not isinstance(r["dose_dependent"], bool): errs.append(f"{pid}: dose_dependent doit être booléen")
        ev = r["evidence"]
        if not isinstance(ev, list) or not (1 <= len(ev) <= 3): errs.append(f"{pid}: evidence doit contenir 1 à 3 éléments"); continue
        valid_chunks = {e["chunk_id"] for e in ids[pid]["evidence"]}
        for e in ev:
            cid, q = e.get("chunk_id"), e.get("quote", "")
            if cid not in valid_chunks: errs.append(f"{pid}: chunk_id {cid} absent des preuves de la paire"); continue
            if len(q.split()) > 30: errs.append(f"{pid}: citation trop longue ({len(q.split())} mots)")
            if not nz(q) or nz(q) not in chunks.get(cid, ""): errs.append(f"{pid}: citation NON retrouvée dans {cid}: « {q[:80]} »")
    for pid in ids:
        if pid not in seen: errs.append(f"{pid}: paire non traitée")
    if not quiet:
        print(f"lot {batch}: {len(seen)}/{len(ids)} paires lues ; {len(errs)} erreur(s)")
        for e in errs[:40]: print("  -", e)
        if len(errs) > 40: print("  ...", len(errs) - 40, "autres")
    return 1 if errs else 0

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"
    batches = sorted(re.search(r"batch_(\d+)", p).group(1) for p in glob.glob(str(W / "batch_*.jsonl"))) if arg == "all" else [arg]
    sys.exit(max(check(b) for b in batches))
