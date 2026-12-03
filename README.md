# SmartDwa — assistant pharmacien en darija marocaine (RAG + FastAPI + Streamlit + Docker)

> **Outil éducatif.** Aucune dose, aucun diagnostic, aucune prescription. Pour toute décision : pharmacien ou médecin. Urgence : SAMU 141, Protection civile 15 (message fixe du système).
> Projet universitaire d'IA. Ce document va « de A à Z » : contexte, architecture, données, lancement, métriques, limites, feuille de route, préparation du rapport et de la présentation.

---

## 1. Ce que fait SmartDwa

L'utilisateur écrit en **darija** (arabe, arabizi, français ou mélange). Le système :
1. comprend **l'intention** de la question (prix, interaction, contre-indication, effets secondaires, alternative, infos sur le médicament, urgence, symptômes, hors-sujet…) ;
2. reconnaît le(s) **médicament(s)** cité(s) (marques, DCI, fautes de frappe, noms arabes) ;
3. répond avec des **faits sourcés** : prix PPV (AMMPS), contre-indications (§4.3) et interactions (§4.5) des notices officielles RCP/BDPM ;
4. **refuse** les doses, diagnostics et prescriptions ; traite les **urgences** avec un message fixe ;
5. n'utilise un **générateur** (Atlas-Chat-2B + LoRA) que pour des questions de santé générale, derrière un garde-fou, et peut **s'abstenir** (« je ne sais pas »).

Principe central : **neuro-symbolique**. Le ML comprend la question ; les faits viennent de sources officielles ; le modèle de langage n'invente jamais un prix ou une interaction.

## 2. Architecture

```
Utilisateur (Streamlit :8501)
      │
      ▼
  FastAPI /chat  (backend, Docker)
      │ 1. garde urgence déterministe (guards + safety/redflags)
      │ 2. linker : médicament(s) dans le texte
      │ 3. intention : XLM-R distant (Colab/PC)  ou  sklearn/règles (repli)
      ▼
 ┌──────────── routage ────────────┐
 │ price / alternative → catalogue AMMPS (9 755 lignes)         │
 │ interaction / contraindication / side_effects / drug_info    │
 │        → RAG (BM25 + TF-IDF + RRF) sur RCP/BDPM, 100 molécules│
 │        → paires d'interactions curatées (29) + extra (811)   │
 │ dosage → refus fixe        emergency → message fixe          │
 │ symptoms_query → porte GEN_GATE → Atlas (Ollama)             │
 │        → [option] entropie sémantique → garde-fou v2         │
 │ out_of_scope → message court fixe                            │
 └──────────────────────────────────┘
```

| Composant | Rôle | Où ça tourne |
|---|---|---|
| `backend/` FastAPI | orchestration, règles, RAG, sécurité | Docker local |
| `ui/` Streamlit | interface de chat | Docker local |
| Ollama + GGUF Q4_K_M (`smartdwa-atlas`) | générateur santé générale | PC ou Colab (GPU) |
| Serveur d'intention XLM-R (`ml/colab_intent_server.py`) | classe l'intention (+ route `/embed`) | PC ou Colab |
| Proxy à jeton + tunnel cloudflared | expose Colab au backend local, seules routes `/api/chat`, `/intent`, `/embed` | Colab |

## 3. Données et sources

| Donnée | Contenu | Source / état |
|---|---|---|
| Prix | 9 755 lignes, PPV nettoyés | AMMPS (extraction datée `AMMPS_DATE`) |
| Marques | 4 015 marques reconnues ; 519 noms arabes (CC0, sous condition de correspondance de la molécule) | CNOPS/AMMPS + fichier égyptien CC0 |
| RAG | **100 molécules** (20 RCP + 80 notices BDPM), **677 chunks** (239 RCP + 438 notice) | BDPM / RCP, §4.3 et §4.5 |
| Interactions | 29 paires curatées (prioritaires) + 811 paires extra lues par IA (925 lues : 685 oui, 126 « à revoir », 114 non) ; niveau affiché seulement pour 337 (confiance moyenne/haute, texte clair) | notices, citations vérifiées mot à mot par script |
| Intention | 10 classes, v5 (frames IA + variantes + MedQA pour `symptoms_query`) | `ml/intent_v5_data.py`, `colab_v5/intent_v5_dataset.csv` |
| Générateur | LoRA sur Atlas-Chat-2B (20 000 exemples, 1 epoch) | `colab_chat2/` |

⚠️ Toutes les paires « extra » sont marquées `AI_READ_NEEDS_HUMAN_CHECK` : relecture humaine (surtout niveaux 3–4) encore à faire. Toutes les données d'intention sont **écrites par une IA** : les scores sont optimistes face à de vrais utilisateurs.

## 4. Les 10 intentions
`price`, `interaction`, `contraindication`, `dosage`, `side_effects`, `alternative`, `drug_info`, `emergency`, `symptoms_query`, `out_of_scope`. Politique d'étiquetage : `docs/politique_labels_intent_fr.md`.

## 5. Sécurité (règles qui ne changent jamais)
- **Urgence** : garde déterministe (`guards.is_emergency` + `safety/redflags.py`) avant tout modèle ; P(emergency) ≥ 0,35 suffit côté modèle (on préfère le rappel).
- **Dosage** : refus fixe (`guards.asks_dose`) ; le générateur n'est jamais appelé pour doses, urgences ou questions médicament.
- **Premiers secours** (crise, malaise, étouffement, brûlure, hémorragie…) : message fixe, jamais de génération.
- **Garde-fou v2** sur chaque réponse générée (règles + filtre ML) ; repli fixe si bloquée.
- **Abstention** : porte d'accès au générateur + entropie sémantique (voir §8).
- `USE_LLM` reste **false** ; `USE_HEALTH_GENERATOR` est **false** par défaut.
- Aucun médicament n'a été retiré de la liste des 100 (décision du projet).

## 6. Lancer le projet

### 6.1 Mode minimal (Docker seul, sans modèle)
Prérequis : Docker Desktop (WSL2). PC 7 Go : créer `C:\Users\<nom>\.wslconfig` avec `[wsl2] memory=3GB processors=2`, puis `wsl --shutdown`. Détails : `DOCKER_GUIDE.md`.
```
docker compose up --build
```
UI http://localhost:8501 · API http://localhost:8000/docs · état http://localhost:8000/health
Sans modèle, l'intention vient de sklearn/règles et le générateur est éteint.

### 6.2 Mode A — Générateur + intention sur Colab (actuel)
1. Colab, runtime **GPU** (T4/L4, jamais TPU) → ouvrir `SmartDwa_Ollama_Colab_Tunnel.ipynb`, exécuter les cellules dans l'ordre. Le notebook utilise le cache Drive `MyDrive/smartdwa_cache` (binaires Ollama/cloudflared) — *cache non testé sur un vrai Colab*.
2. La dernière cellule affiche un bloc `.env` (URL du tunnel + jeton). Le copier dans `.env` du projet, puis `docker compose up -d`.
3. Vérifier `/health` : `intent_backend=remote`, `intent_remote_error=null`.
L'URL et le jeton **changent à chaque exécution** ; ne jamais réutiliser un jeton collé dans un chat.

### 6.3 Mode B — Les deux modèles sur le PC (sans Colab)
- Générateur : dossier contenant le GGUF et le `Modelfile` → `ollama create smartdwa-atlas -f Modelfile` (Ollama Windows). `OLLAMA_URL=http://host.docker.internal:11434`.
- Intention : dézipper `weights_intent_v5.zip` (dossier `best_model`), puis `pip install torch transformers` et `python ml/colab_intent_server.py best_model 8001 64 0.0.0.0` (pare-feu : réseau privé seulement). `INTENT_BACKEND=remote`, `INTENT_URL=http://host.docker.internal:8001`.
- RAM 7 Go : fermer les autres applications ; si insuffisant, mode C.

### 6.4 Mode C — Hybride
`INTENT_URL` et `OLLAMA_URL` sont indépendants : par exemple intention locale + générateur sur Colab.

## 7. Variables d'environnement (`.env`)
| Variable | Défaut | Rôle |
|---|---|---|
| `USE_LLM` | false | doit rester false |
| `USE_HEALTH_GENERATOR` | false | active Atlas pour la santé générale |
| `OLLAMA_URL`, `HEALTH_GEN_MODEL`, `HEALTH_GEN_TIMEOUT`, `HEALTH_GEN_KEEPALIVE`, `HEALTH_GEN_TOKEN` | host.docker.internal:11434, smartdwa-atlas, 90, 30m, vide | accès à Ollama (jeton seulement derrière le proxy Colab) |
| `INTENT_BACKEND` | local | `remote` = XLM-R via `INTENT_URL` |
| `INTENT_URL`, `INTENT_TOKEN`, `INTENT_TIMEOUT`, `INTENT_MIN_CONF` | vide, =HEALTH_GEN_TOKEN, 8, 0.5 | serveur d'intention ; sous `INTENT_MIN_CONF` → règles |
| `GEN_GATE` | both | `either` / `conf` / `both` : quand Atlas peut répondre (voir §8) |
| `SYMPTOMS_MIN_CONF` | 0.9 | confiance minimale de `symptoms_query` pour `conf`/`both` |
| `USE_SEMANTIC_ENTROPY` | false | active l'entropie sémantique |
| `SE_SAMPLES`, `SE_TEMPERATURE`, `SE_THRESHOLD`, `SE_SIM`, `SE_EMBED` | 5, 0.8, 0.5, 0.8, auto | paramètres (seuil **non calibré**) |
| `AMMPS_DATE` | 2026-11-10 | date affichée des prix |

## 8. Abstention (« je ne sais pas ») — étape sans entraînement
Détail, chiffres et limites : `docs/abstention_fr.md`. Résumé :
- **Problème** : un hors-sujet (« شكون ربح الماتش البارح؟ ») classé `symptoms_query` partait chez Atlas, qui répondait à côté.
- **Porte d'accès** (`GEN_GATE=both`, défaut) : Atlas n'est appelé que si le modèle dit `symptoms_query` (conf ≥ 0,9) **et** que le lexique de santé est d'accord. Mesuré sur des prédictions XLM-R existantes : fuite hors-sujet **0/326** (avant 45/326) ; coût : seulement **524/809 ≈ 65 %** des vraies questions de symptômes atteignent Atlas (les autres reçoivent le message sûr). Le seuil de confiance seul ne suffit pas (erreurs à 0,99–1,00).
- **Entropie sémantique** (optionnelle) : 5 réponses échantillonnées, regroupées par sens, entropie normalisée ≥ 0,5 → message d'abstention. Testée avec des mocks (17 tests) ; **non testée avec le vrai Atlas ni de vrais embeddings** ; seuil à calibrer avec `ml/calibrate_abstention.py`.
- Ne détecte pas une erreur **cohérente** ; latence × N.

## 9. Résultats et métriques (tout ce qui a été mesuré)

### 9.1 Intention v5 — XLM-R base, 3 graines (7, 11, 23), données IA
| Jeu | Accuracy (moyenne ± écart-type) |
|---|---|
| val | 0,935 ± 0,005 |
| test | 0,911 ± 0,007 |
| test_gold (176, anciennes questions écrites à la main par IA) | 0,938 ± 0,005 (vote 3 graines : 0,949) |
| test_fresh (301, nouveaux gabarits) | 0,929 ± 0,010 (vote : 0,953) |
Comparaisons : sklearn de production sur gold 0,807 ; LogReg sur fresh v5 0,890. **L'objectif de 95 % n'est pas atteint** de façon indépendante. Les erreurs ont souvent une confiance ≥ 0,97 : le softmax est mal calibré.
Urgence : rappel du modèle seul 0,90 (fresh) / 0,944 (gold) ; 1,0 avec la garde lexicale (circulaire sur fresh, qui a servi à étendre le lexique).
Prédiction sélective (conf ≥ τ), test_fresh τ=0,99 : accuracy 0,961 pour 94 % de couverture ; val 0,9686/92,8 % ; test 0,9595/91,4 % ; gold 0,9576/93,8 %.
Historique v3 (XLM-R, test) : accuracy 0,859 / F1 macro 0,840 (AraBERT 0,743, DarijaBERT 0,720, TF-IDF+LogReg 0,716).

### 9.2 Autres modèles
| Élément | Résultat | Réserve |
|---|---|---|
| RAG (Recall@3, hybride + pondération de section) | 98 % (Recall@5 100 %) sur 40 questions IA | questions et lexique écrits par IA, optimiste |
| Linker (fautes de frappe) | 0 faute : 100 % ; 1 faute : 97,3 % ; 2 fautes : 68,4 % ; 62 cas manuels : 84 % strict / 100 % lenient, 0 erreur actionnable | borne haute (mêmes vocabulaires) |
| Spécialité médicale (20 classes) | AraBERT v2 : 0,711 / F1 macro 0,677 (v2) | plafond ≈ 0,70 (étiquettes bruitées), 0,36–0,46 sur MedAraBench |
| Filtre de sécurité ML | acc 0,992, F1 « non sûr » 0,824 | étiquettes issues de règles |
| LoRA Atlas-Chat-2B | perplexité 12,89 → 4,94 | la sécurité **n'est pas démontrée** ; ≥ 6/100 réponses non sûres relues à la main |

### 9.3 Tests automatiques
`python -m pytest tests` (≈ 2–3 min). Couvrent : API, générateur et garde-fou, premiers secours, intention distante, RAG 100 molécules, étiquetage des sources, paires extra, abstention (porte + entropie).

## 10. Structure du dépôt
| Dossier | Contenu |
|---|---|
| `backend/app/` | `main.py`, `orchestrator.py`, `intent.py`, `health.py`, `semantic.py`, `guards.py`, `linking.py`, `catalog.py`, `scope.py`, `rag/`, `safety/` |
| `ui/app.py` | interface Streamlit |
| `data/` | `raw/`, `processed/`, `rag/`, `models/` (intent.joblib sklearn) |
| `scripts/` | préparation AMMPS, extraction RCP, index RAG, scope 100, interactions |
| `ml/` | données et notebooks d'intention, serveur d'intention, `eval_gate.py`, `calibrate_abstention.py`, `abstention_questions.csv` |
| `colab_v*/`, `colab_chat*/` | paquets d'entraînement Colab (intention, spécialité, LoRA) |
| `eval/` | rapports d'évaluation |
| `docs/` | guides (`intent_v5_guide_fr.md`, `rag_100_molecules_fr.md`, `abstention_fr.md`, `politique_labels_intent_fr.md`), PDF de bilan |
| `tests/` | tests pytest |

## 11. Commandes utiles
| But | Commande |
|---|---|
| Lancer | `docker compose up --build` / `up -d` |
| Logs | `docker compose logs -f backend` |
| Tests | `python -m pytest tests` |
| Recalculer AMMPS | remplacer `data/raw/ammps_medicaments.csv`, `docker compose run --rm prepare`, `curl -X POST localhost:8000/admin/reload` |
| RCP → RAG | `docker compose run --rm rcp-extract` puis `rag-index` |
| Durée de garde du modèle en RAM | `GET/POST /admin/keepalive` |
| Évaluer la porte d'accès | `python ml/eval_gate.py <dossier xlmr>` |
| Calibrer l'entropie | `python ml/calibrate_abstention.py score …` puis `fit …` |
Endpoints : `GET /health`, `POST /link`, `POST /chat`, `GET /catalog/search`, `POST /admin/reload`, `GET|POST /admin/keepalive`.

## 12. Dépannage
- *Backend « ما جاوبش »* : attendre ~30 s (indexation au démarrage).
- *Code 137* : mémoire ; augmenter `mem_limit` ou la RAM WSL.
- */health* `intent_remote_error` non nul : tunnel expiré → relancer le notebook, mettre à jour `.env`, `docker compose up -d`.
- *Toujours « not_a_drug_question » pour une vraie question de santé* : normal avec `GEN_GATE=both` si le lexique ne reconnaît pas les mots ; passer à `conf` ou enrichir le lexique.
- *Port 8000/8501 occupé* : changer le port dans `docker-compose.yml`.

## 13. Limites connues (à dire honnêtement dans le rapport)
1. Données d'intention 100 % IA ; pas encore de vraies questions (`colab_v5/real_questions_template.csv`, 30–100 à collecter : priorité P0).
2. 95 % d'accuracy d'intention non atteint de façon indépendante.
3. Paires d'interactions extra lues par IA, non validées par un pharmacien ; niveaux 3–4 à relire.
4. Sécurité du générateur non démontrée ; entropie sémantique et cache Drive jamais exécutés sur un vrai Colab / Atlas.
5. `asks_dose` : faux positifs sur des questions de prix (« combien coûte… ») et rate « حبتين / أقصى حد » ; stop-word « فالفارماسيان » ; libellé UI « RCP » codé en dur pour des notices BDPM (`ui/app.py`) — **corrections non faites** (en attente d'accord).
6. Le lexique de santé n'attrape que ~65 % des vraies questions de symptômes (conséquence de `GEN_GATE=both`).
7. Jeu de test d'intention répétitif (gabarits) : les chiffres sur « test » sont plus fragiles que sur « fresh/gold ».

## 14. Feuille de route
| Priorité | Tâche |
|---|---|
| Fait | intent v5, mode distant, RAG 100, 925 paires lues, abstention (porte + entropie), README/PDF |
| P0 | collecter 30–100 vraies questions (`ml/check_real_questions.py`), mesurer la vraie accuracy |
| P0 | calibrer `SE_THRESHOLD` avec Atlas réel (25 questions fournies) |
| P1 | relecture pharmacien/médecin des paires niveaux 3–4 |
| P1 | corrections `asks_dose`, stop-words, libellé UI (sur accord) |
| P2 | données d'intention v6 (sport, actualités, culture générale) + réentraînement — **refusé pour l'instant** |
| P2 | sauvegarder les 3 graines pour le vote ; prédiction conforme |
| Final | rapport + présentation |

## 15. Préparer le rapport et la présentation
**Plan de rapport** : 1 Contexte et problème → 2 Architecture neuro-symbolique → 3 Données (sources, nettoyage, limites) → 4 Intention (modèles comparés, v3→v5, métriques) → 5 RAG et interactions → 6 Générateur LoRA et sécurité → 7 Abstention (porte + entropie sémantique) → 8 Résultats globaux → 9 Limites et éthique → 10 Perspectives. Annexes : tableaux de métriques, matrices de confusion (`eval/`).
**Plan de présentation (≈ 12 diapositives)** : problème · architecture (schéma §2) · données · intention (tableau 9.1) · RAG 100 · sécurité · abstention (avant/après : 45/326 → 0/326) · démo · limites · suite.
**Scénario de démo** (4 minutes) : 1) « شحال ثمن Doliprane » (prix) ; 2) « clopidogrel m3a omeprazole » (interaction, source BDPM) ; 3) « شحال ناخد من دوليبران » (refus de dose) ; 4) « ولدي بلع علبة ديال Spasfon » (urgence) ; 5) « شكون ربح الماتش البارح » (hors-sujet : message sûr, pas d'Atlas) ; 6) « عندي وجع فراسي » (santé générale, générateur si activé).
**Définitions pour l'oral** : accuracy, précision, rappel, F1 macro, κ de Cohen, MCC, top-k, matrice de confusion, perplexité (`eval/presentation_resultats_fr.md` §5) ; entropie sémantique et prédiction sélective (`docs/abstention_fr.md`).

## 16. Licences et sources
AMMPS (prix), BDPM / RCP (notices), Atlas-Chat-2B (MBZUAI-Paris), XLM-RoBERTa base, MedQA_MA, fichier de noms arabes CC0. Inspiration RAG : projet `pharmacy-assistant-darija`. Vérifier les licences de chaque source avant toute diffusion.
