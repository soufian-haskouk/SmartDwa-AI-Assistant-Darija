# Élargissement du RAG : de 20 à 100 molécules

> Outil éducatif. Aucune dose, aucun diagnostic, aucune prescription ; renvoi vers le pharmacien/médecin.

## 1) Ce qui a été fait (et vérifié)
| Élément | Avant | Après |
|---|---|---|
| Molécules couvertes par le RAG (contre-indications §4.3 + interactions §4.5) | 20 (RCP) | **100** (20 RCP + 80 notices BDPM) |
| Chunks | 239 | **677** (239 RCP + 438 notice) |
| Reconnaissance des marques / prix AMMPS | 4 015 marques | inchangé (les prix couvraient déjà tout AMMPS) |

Vérifications exécutées (et leurs limites) :
- Les 20 molécules d'origine et leurs 239 chunks RCP sont **inchangés** (test automatique).
- Les 80 molécules ajoutées ont toutes ≥ 1 chunk §4.3 et ≥ 1 chunk §4.5 ; la question « موانع استعمال <molécule> » renvoie bien la voie `contraindication` avec des passages pour **80/80**, et « شحال ثمن <molécule> » la voie prix pour **80/80**.
- 15 couples d'interactions connus (ex. tramadol + fluoxétine, simvastatine + clarithromycine, méthotrexate + ibuprofène, clopidogrel + oméprazole…) : **14/15** renvoient un passage officiel qui nomme l'autre médicament (métronidazole + fluconazole : aucun passage → réponse prudente). ⚠️ Cela mesure que le texte cité *mentionne* le partenaire, pas que le niveau de gravité est connu : **aucune gravité n'est donnée pour les nouveaux couples**.
- 100 tests automatiques passent (11 nouveaux).

## 2) Comment les molécules ont été choisies (méthode inspirée de DwaTalk)
- Source : `data/raw/dwatalk/securite_medicaments.csv` = notices officielles BDPM (ANSM, **Licence Ouverte**) déjà récupérées par le projet DwaTalk (221 molécules parmi les 300 les plus répandues au Maroc).
- Critère de classement : **nombre de produits au Maroc** (AMMPS), comme DwaTalk.
- Règles (`scripts/select_scope_100.py`) : mono-substance ; hors les 20 déjà couvertes ; sels fusionnés (« LOSARTAN (POTASSIQUE) » = LOSARTAN) ; contre-indications **et** interactions présentes (≥ 80 caractères) ; exclusion des formes hospitalières (perfusion, injectable…) et des cytotoxiques ATC L01 ; exclusions manuelles documentées dans le script. Tous les candidats et la raison d'exclusion sont dans `data/processed/scope_candidates.csv`.
- Construction (`scripts/build_scope_extra.py`, idempotent) : chunks notice (`doc="notice"`), `scope_extra.json` (noms, graphies arabes, classes), `alias_table.csv` mis à jour, rapport `scope_extra_report.csv`.

## 3) Limites à connaître (honnêteté)
1. **Notice ≠ RCP.** Les 80 nouvelles molécules s'appuient sur la **notice patient** (« Ne prenez jamais… », « Autres médicaments et… »), moins précise que le RCP professionnel. L'interface le dit : « نشرة الدوا الرسمية (BDPM) » pour ces molécules, « RCP » pour les 20 d'origine.
2. Le texte décrit la **molécule d'après une spécialité française de référence** (champ `product`) ; conditionnement, dosage et titulaire marocains peuvent différer.
3. **Interactions des nouvelles molécules : lecture IA, jamais validée par un pharmacien** (voir §6). Quand un couple n'a aucune lecture, le bot affiche les passages officiels qui nomment l'autre médicament et dit qu'il n'a pas de niveau de gravité ; il ne dit plus « aucune interaction » quand le texte en cite une.
4. Les **graphies arabes** des 80 molécules sont des semences écrites par l'IA (`manual-seed-REVIEW`) : à relire par un arabophone.
5. Pas de §4.8 (effets indésirables) ni de §4.2 (posologie, volontairement exclue).
6. Le prix « le moins cher » peut être une forme hospitalière (ex. poche de métronidazole) : à filtrer si gênant.
7. **Décision : aucune des 100 molécules n'est retirée** (y compris méthotrexate, fentanyl, lamivudine, déférasirox, létrozole, anastrozole, bicalutamide, dihydroergotamine, valproate, codéine, zolpidem). Elles restent traitées comme les autres : texte officiel + renvoi au pharmacien.

## 4) Utilisation
1. Copier les fichiers du patch par-dessus le projet (mêmes chemins).
2. `docker compose up -d --build`, puis `GET /health` : `rag_chunks` doit valoir **677**.
3. Régénérer : `python scripts/build_scope_extra.py 100` (le script est idempotent, il ne touche pas aux 20 d'origine).

## 5) Suite possible
- Faire valider par un pharmacien ou un étudiant en pharmacie au moins les couples de niveau 3-4 (37 affichés) et un échantillon des niveaux 1-2 (`interactions_reviewed_extra.csv`, colonne `evidence_quotes`).
- Remplacer les notices par les RCP (§4.3/§4.5) molécule par molécule si l'accès aux RCP le permet.
- Relire les graphies arabes ; ajouter §4.8 si vous le souhaitez.

Source des textes : Base de données publique des médicaments (ANSM, HAS, UNCAM), Licence Ouverte. Méthode de sélection inspirée du projet DwaTalk (pharmacy-assistant-darija).

## 6) Interactions des 80 nouvelles molécules (relecture de 925 paires)
**Univers** : toute paire (A, B) dont un chunk §4.5 (RCP ou notice) de A ou de B cite l'autre, par son nom ou par sa classe, avec au moins une des deux molécules parmi les 80 ajoutées : **925 paires** (`scripts/build_interactions_extra.py`). Les 4 950 couples possibles n'ont pas tous une trace dans les textes : ceux sans mention n'ont **pas** été évalués (≠ « sûrs »).
**Lecture** : 100 % des 925 paires lues par des sous-agents IA selon `interaction_work/RUBRIC.md` (même échelle 0-4 et mêmes règles que les 29 premières). Chaque ligne porte une **citation copiée mot pour mot**, vérifiée par script dans le chunk cité (`scripts/validate_interactions_review.py` : 0 erreur sur les 925).
| Résultat | Nombre |
|---|---|
| Interaction retenue (`yes`) | 685 (niveau 4 : 20 ; 3 : 34 ; 2 : 317 ; 1 : 314) |
| Doute (`review`) | 126 |
| Non applicable (`no`, conservé dans `class_matches_not_applied_extra.csv` avec la raison) | 114 |
**Ce que le bot affiche** (`interaction_pairs_extra.csv`, 811 paires utilisables) : le niveau n'est montré que si la lecture est de confiance medium/high, texte clair et base ≠ `ai_default` → **337 paires avec niveau** (1 : 36 ; 2 : 252 ; 3 : 32 ; 4 : 17). Les 474 autres affichent « interaction possible, gravité non déterminée » et le texte officiel. La table d'origine (29 paires) n'est pas modifiée et reste prioritaire.
**Contrôle de qualité (limité)** : relecture par moi de 18 paires tirées au hasard parmi les niveaux affichés : 16 cohérentes avec leurs citations, 2 douteuses (classe citée peu claire, ex. bétaméthasone + telmisartan). Ce n'est **pas** une validation : ≈ 10 % d'erreurs possibles ; les niveaux 1-2 viennent surtout de formulations de notice patient (« prévenez votre médecin ») traduites en niveaux par l'IA.
**Régénérer** : `python scripts/build_interactions_extra.py` (paquets), relecture des lots, `python scripts/validate_interactions_review.py all`, puis `python scripts/merge_interactions_extra.py`.
