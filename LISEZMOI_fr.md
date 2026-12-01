# Patch : RAG 100 molécules + interactions des 80 nouvelles (925 paires relues)

Copier ces fichiers par-dessus votre projet (mêmes chemins), puis `docker compose up -d --build`.
`GET /health` : `rag_chunks` = 677, `interaction_pairs` = 29, `interaction_pairs_extra` = 811.
Lire d'abord `docs/rag_100_molecules_fr.md` (méthode, limites, §6 interactions).
⚠️ `main.py` et `orchestrator.py` contiennent aussi les changements des patchs précédents (keepalive, intent_remote) : appliquez-les d'abord si ce n'est pas fait ; fusion manuelle si vous avez modifié ces fichiers.
Rien n'est retiré du périmètre : les 100 molécules restent.
