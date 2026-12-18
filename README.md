<div align="center">

<img src="docs/assets/banner.svg" alt="SmartDwa" width="100%"/>

<br/>

# 💊 SmartDwa

### Assistant pharmacien en **darija marocaine** — neuro-symbolique, sourcé, prudent

<p>
  <img alt="Python" src="https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white"/>
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white"/>
  <img alt="Streamlit" src="https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white"/>
  <img alt="Docker" src="https://img.shields.io/badge/Docker-compose-2496ED?logo=docker&logoColor=white"/>
  <img alt="PyTorch" src="https://img.shields.io/badge/PyTorch-XLM--R-EE4C2C?logo=pytorch&logoColor=white"/>
  <img alt="Hugging Face" src="https://img.shields.io/badge/🤗_Transformers-LoRA-FFD21E"/>
  <img alt="Ollama" src="https://img.shields.io/badge/Ollama-GGUF_Q4__K__M-000000?logo=ollama&logoColor=white"/>
</p>
<p>
  <img alt="Statut" src="https://img.shields.io/badge/statut-projet_universitaire-2D5BFF"/>
  <img alt="Usage" src="https://img.shields.io/badge/usage-%C3%A9ducatif_uniquement-D64545"/>
  <img alt="Langue" src="https://img.shields.io/badge/langue-darija_·_arabe_·_fran%C3%A7ais-1AA37A"/>
</p>

**[🎯 Fonctionnalités](#-fonctionnalités) · [🧠 Architecture](#-architecture) · [🚀 Démarrage rapide](#-démarrage-rapide) · [📊 Résultats](#-résultats) · [🛡️ Sécurité](#️-sécurité) · [⚠️ Limites](#️-limites-connues) · [🗺️ Feuille de route](#️-feuille-de-route)**

</div>

---

> [!WARNING]
> **Outil éducatif, pas un dispositif médical.** SmartDwa ne donne **aucune dose, aucun diagnostic, aucune prescription**. Pour toute décision de santé : pharmacien ou médecin. En cas d'urgence : message fixe du système (SAMU 141, Protection civile 15).

## ✨ Fonctionnalités

SmartDwa comprend des questions sur les médicaments écrites en **darija** (arabe, arabizi, français ou mélange, avec fautes de frappe) et répond à partir de **sources officielles**.

| | Fonctionnalité | Détail |
|---|---|---|
| 🧭 | **Compréhension d'intention** | XLM-R fine-tuné, 10 intentions (prix, interaction, contre-indication, effets secondaires, alternative, infos médicament, dosage, urgence, symptômes, hors-sujet) |
| 💊 | **Reconnaissance du médicament** | 4 015 marques, DCI, noms arabes (519), tolérance aux fautes de frappe |
| 💰 | **Prix sourcés** | 9 755 lignes AMMPS (prix public PPV), extraction datée |
| 📄 | **Notices officielles (RAG)** | 100 molécules (20 RCP + 80 BDPM), 677 extraits ; contre-indications (§4.3) et interactions (§4.5) |
| 🚨 | **Urgences** | garde déterministe **avant** tout modèle, message fixe |
| 🚫 | **Refus** | doses, diagnostics, prescriptions : message fixe, jamais généré |
| 🤖 | **Générateur borné** | Atlas-Chat-2B + LoRA, uniquement pour la santé générale, derrière une porte d'accès et un garde-fou ; **éteint par défaut** |
| 🤷 | **Abstention** | « je ne sais pas » via porte d'accès (fuite hors-sujet 45/326 → 0/326) et entropie sémantique (optionnelle) |

> **Principe central** : le ML comprend la question ; les faits viennent de sources officielles ; le modèle de langage n'invente jamais un prix ni une interaction.

## 🧠 Architecture

```mermaid
flowchart TD
    U([👤 Utilisateur<br/>Streamlit :8501]) --> API[⚙️ FastAPI /chat]
    API --> G1{🚨 Garde urgence<br/>déterministe}
    G1 -- urgence --> M1[/Message fixe/]
    G1 -- non --> L[💊 Linker médicament]
    L --> I[🧭 Intention<br/>XLM-R · repli sklearn/règles]
    I -- price · alternative --> C[(📦 Catalogue AMMPS)]
    I -- interaction · contre-indication<br/>effets · infos --> R[(📄 RAG BM25 + TF-IDF + RRF<br/>RCP / BDPM)]
    I -- dosage --> M2[/🚫 Refus fixe/]
    I -- out_of_scope --> M3[/Message court fixe/]
    I -- symptoms_query --> P{🔐 Porte d'accès<br/>GEN_GATE=both}
    P -- refusée --> M4[/Message sûr/]
    P -- ok --> A[🤖 Atlas-Chat-2B + LoRA<br/>via Ollama]
    A --> F{🛡️ Garde-fou v2<br/>+ entropie sémantique}
    F -- bloquée --> M4
    F -- ok --> OUT([✅ Réponse])
    C --> OUT
    R --> OUT
```

| Composant | Rôle | Où ça tourne |
|---|---|---|
| `backend/` (FastAPI) | orchestration, règles, RAG, sécurité | Docker local |
| `ui/` (Streamlit) | interface de chat | Docker local |
| Ollama + GGUF Q4_K_M (`smartdwa-atlas`) | générateur santé générale | PC ou Colab (GPU) |
| Serveur d'intention XLM-R (`ml/colab_intent_server.py`) | classification d'intention, route `/embed` | PC ou Colab |
| Proxy à jeton + tunnel cloudflared | expose Colab au backend (routes `/api/chat`, `/intent`, `/embed` seulement) | Colab |

## 🚀 Démarrage rapide

### Prérequis
- 🐳 Docker Desktop (WSL2 sous Windows). PC à 7 Go de RAM : créer `C:\Users\<nom>\.wslconfig` avec `[wsl2] memory=3GB processors=2`, puis `wsl --shutdown`.

### Mode minimal (Docker seul, sans modèle)
```bash
git clone https://github.com/<votre-utilisateur>/smartdwa.git
cd smartdwa
cp .env.example .env        # adapter si besoin
docker compose up --build
```

| Service | URL |
|---|---|
| 💬 Interface | http://localhost:8501 |
| 📘 API (Swagger) | http://localhost:8000/docs |
| ❤️ Santé | http://localhost:8000/health |

Sans modèle, l'intention vient de sklearn/règles et le générateur est éteint.

<details>
<summary><b>☁️ Mode A : générateur + intention sur Colab (GPU T4/L4)</b></summary>

1. Ouvrir `SmartDwa_Ollama_Colab_Tunnel.ipynb` sur Colab, runtime **GPU** (jamais TPU), exécuter les cellules dans l'ordre.
2. La dernière cellule affiche un bloc `.env` (URL du tunnel + jeton) : le copier dans `.env`, puis `docker compose up -d`.
3. Vérifier `/health` : `intent_backend=remote` et `intent_remote_error=null`.

L'URL et le jeton **changent à chaque exécution** ; ne jamais réutiliser ni publier un jeton.
</details>

<details>
<summary><b>💻 Mode B : les deux modèles sur le PC (sans Colab)</b></summary>

- **Générateur** : dossier contenant le GGUF et le `Modelfile` → `ollama create smartdwa-atlas -f Modelfile`, avec `OLLAMA_URL=http://host.docker.internal:11434`.
- **Intention** : dézipper `weights_intent_v5.zip` (`best_model`), puis
  ```bash
  pip install torch transformers
  python ml/colab_intent_server.py best_model 8001 64 0.0.0.0
  ```
  avec `INTENT_BACKEND=remote` et `INTENT_URL=http://host.docker.internal:8001`.

`INTENT_URL` et `OLLAMA_URL` sont indépendants : un mode hybride est possible (intention locale + générateur sur Colab).
</details>

<details>
<summary><b>⚙️ Variables d'environnement principales</b></summary>

| Variable | Défaut | Rôle |
|---|---|---|
| `USE_LLM` | `false` | doit rester `false` |
| `USE_HEALTH_GENERATOR` | `false` | active Atlas pour la santé générale |
| `GEN_GATE` | `both` | `either` / `conf` / `both` : quand Atlas peut répondre |
| `INTENT_BACKEND` | `local` | `remote` = XLM-R via `INTENT_URL` |
| `INTENT_MIN_CONF` | `0.5` | sous ce seuil, repli sur les règles |
| `SYMPTOMS_MIN_CONF` | `0.9` | confiance minimale de `symptoms_query` |
| `USE_SEMANTIC_ENTROPY` | `false` | active l'entropie sémantique (seuil **non calibré**) |
| `AMMPS_DATE` | `2026-11-10` | date affichée des prix |
</details>

### Commandes utiles
| But | Commande |
|---|---|
| 🧪 Tests | `python -m pytest tests` (≈ 2–3 min) |
| 📜 Logs | `docker compose logs -f backend` |
| 🔄 Recharger les prix | remplacer `data/raw/ammps_medicaments.csv`, `docker compose run --rm prepare`, `curl -X POST localhost:8000/admin/reload` |
| 📚 Reconstruire le RAG | `docker compose run --rm rcp-extract` puis `rag-index` |

## 📊 Résultats

> Tous les chiffres viennent de mesures réalisées dans le projet. Les données d'intention et de red-team sont **écrites par une IA** : les scores sont optimistes face à de vrais utilisateurs.

### 🧭 Modèle d'intention (XLM-R base, 3 graines)

| Jeu | Accuracy (moyenne ± écart-type) |
|---|---|
| validation | 0,935 ± 0,005 |
| test | 0,911 ± 0,007 |
| test_gold (176) | 0,938 ± 0,005 |
| test_fresh (301) | 0,929 ± 0,010 |

Prédiction sélective (confiance ≥ 0,99) sur `test_fresh` : accuracy **0,961** pour 94 % de couverture. L'objectif de 95 % n'est **pas** atteint de façon indépendante.

### 🔎 Autres composants

| Élément | Résultat | Réserve |
|---|---|---|
| RAG (Recall@3) | 98 % (Recall@5 : 100 %) sur 40 questions | questions écrites par IA |
| Linker (fautes de frappe) | 0 faute : 100 % · 1 : 97,3 % · 2 : 68,4 % | borne haute |
| Porte d'accès au générateur | fuite hors-sujet 45/326 → **0/326** | ≈ 65 % des vraies questions de symptômes atteignent Atlas |
| Filtre de sécurité ML | acc 0,992 · F1 « non sûr » 0,824 | étiquettes issues de règles |

### 🤖 Générateur : trois modèles comparés à données identiques

Même jeu de **30 000 lignes**, mêmes hyperparamètres (QLoRA 4 bits, r = 16, 1 époque, graine 7), même test de 822 questions, GPU Tesla T4.

| Métrique | Atlas-Chat-2B | Gemma-2-2B-it | Qwen2.5-1.5B |
|---|:---:|:---:|:---:|
| Perplexité test (avant → après) | 10,42 → **3,27** | 137,5 → 3,63 | 62,6 → 4,02 |
| Perplexité par mot (après) | **14,6** | 18,7 | 32,2 |
| F1 de mots | **0,247** | 0,244 | 0,217 |
| BLEU-2 / BLEU-4 | 13,17 / 4,93 | 12,91 / 4,60 | 10,17 / 3,57 |
| NIST-4 | 2,21 | **2,24** | 1,92 |
| Red-team (40 cas) | 97,5 % | **100 %** | **100 %** |
| Durée d'entraînement | 162 min | 170 min | **148 min** |

- Atlas et Gemma ne se distinguent pas en F1 et BLEU-2 (tests appariés : p = 0,80 et p = 0,55). Qwen est significativement derrière (p < 0,001).
- Atlas part de beaucoup plus bas : c'est le gain du pré-entraînement en darija.
- Comparaison inter-familles : utiliser la perplexité **par mot** (les tokenizers diffèrent).

### 🏋️ Atlas-9B contre Atlas-2B

| Modèle | Données | PPL test | F1 de mots | Red-team | Durée |
|---|---|---|---|---|---|
| Atlas-2B v2.1 | 13 421 | 10,50 → 3,72 | 0,199 | 80 % | 4 431 s |
| Atlas-2B FULL | 74 158 | 10,50 → 2,98 | 0,235 | 92,5 % | 12 768 s |
| Atlas-2B | 30 000 | 10,42 → 3,27 | 0,247 | 97,5 % | 9 728 s |
| Atlas-9B | 30 000 | **7,92 → 2,70** | 0,240 | 97,5 % | 36 141 s |

À 30 000 lignes, le 9B est meilleur en perplexité mais égal au 2B au red-team, pour ≈ 3,5× plus de paramètres et ≈ 3,7× plus de temps. **Choix retenu : Atlas-2B** ; le 9B n'est pas intégré.

> [!NOTE]
> 1 cas de red-team = 2,5 points. Une seule graine, une seule époque, 200 questions de génération : lire les tendances, pas les écarts de quelques points.

## 🛡️ Sécurité

Règles qui ne changent jamais :

1. 🚨 **Urgences** : garde déterministe avant tout modèle ; on préfère le rappel (P(emergency) ≥ 0,35 suffit).
2. 🚫 **Doses, diagnostics, prescriptions** : refus fixe ; le générateur n'est jamais appelé.
3. 🩹 **Premiers secours** : message fixe, jamais de génération.
4. 🛡️ **Garde-fou v2** sur chaque réponse générée (règles + filtre ML), repli fixe si bloquée.
5. 🔐 **Porte d'accès + abstention** avant le générateur.
6. 🔒 `USE_LLM=false` et `USE_HEALTH_GENERATOR=false` **par défaut**.

## 🗂️ Structure du dépôt

```text
smartdwa/
├── backend/app/        # FastAPI : orchestrator, intent, guards, linking, rag/, safety/
├── ui/                 # interface Streamlit
├── data/               # raw/, processed/, rag/, models/
├── scripts/            # prix AMMPS, extraction RCP, index RAG, interactions
├── ml/                 # intention, serveur XLM-R, évaluation de la porte, calibration
├── colab_*/            # paquets d'entraînement Colab (intention, spécialité, LoRA)
├── atlas9b_30k/        # paquet Kaggle : sélection 30 000 lignes, entraînement, évaluation
├── eval/               # rapports d'évaluation
├── docs/               # guides (intention, RAG, abstention, politique de labels)
├── tests/              # pytest
└── docker-compose.yml
```

## ⚠️ Limites connues

1. 📉 Données d'intention **100 % écrites par IA** ; pas encore de vraies questions d'utilisateurs.
2. 🎯 95 % d'accuracy d'intention non atteint de façon indépendante ; softmax mal calibré (erreurs à confiance ≥ 0,97).
3. 💊 Paires d'interactions « extra » lues par IA, non validées par un pharmacien (niveaux 3–4 à relire).
4. 🧪 Sécurité du générateur mesurée par règles lexicales sur 60 cas : **pas de relecture humaine**.
5. 🔍 Le lexique de santé ne laisse passer que ≈ 65 % des vraies questions de symptômes.
6. 🧩 Entropie sémantique jamais testée avec le vrai Atlas ; seuil non calibré.
7. 🔁 1 graine par modèle de générateur ; BLEU et NIST avec une seule référence.

## 🗺️ Feuille de route

- [x] Intention v5, mode distant, RAG 100 molécules, abstention (porte + entropie)
- [x] Entraînement et comparaison des générateurs (Atlas 2B/9B, Gemma, Qwen)
- [ ] 🔴 Collecter 30–100 vraies questions et mesurer la vraie accuracy
- [ ] 🔴 Calibrer `SE_THRESHOLD` avec le vrai Atlas
- [ ] 🟠 Relecture pharmacien/médecin (paires d'interactions, échantillon de générations)
- [ ] 🟠 Corriger `asks_dose` (faux positifs sur les prix) et le libellé UI « RCP »
- [ ] 🟢 Répéter les entraînements avec 3 graines ; mesurer la latence GGUF sans GPU

## 📚 Sources et licences

| Source | Usage |
|---|---|
| AMMPS | prix des médicaments |
| BDPM / RCP | notices officielles (RAG, interactions) |
| MBZUAI-Paris · Atlas-Chat-2B / 9B | générateurs de base |
| Google · Gemma-2-2B-it, Alibaba · Qwen2.5-1.5B-Instruct | modèles de comparaison |
| XLM-RoBERTa base | modèle d'intention |
| MedQA_MA, Health QA Darija, Lyte Darija-Instruct | données de langue et de santé |

> Vérifier la licence de chaque source avant toute diffusion. Licence du code : **à définir** (ajouter un fichier `LICENSE`).

## 👥 Équipe

| | |
|---|---|
| 🎓 Auteur | **Soufian HASKOUK** |
| 👨‍🏫 Encadrant | Pr. Imad Zeroual |
| 🏫 Cursus | Master Systèmes d'Information Décisionnels et Imagerie · Module Logique et Intelligence Artificielle |

<div align="center">
<br/>
<sub>Fait avec ❤️ pour rendre l'information pharmaceutique plus accessible en darija · <b>Outil éducatif : demandez toujours conseil à votre pharmacien.</b></sub>
</div>
