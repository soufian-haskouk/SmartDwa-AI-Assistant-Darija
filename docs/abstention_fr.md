# Abstention : apprendre au système à dire « je ne sais pas »

> Outil éducatif. Aucune dose, aucun diagnostic, aucune prescription ; renvoi vers le pharmacien/médecin. **Aucun entraînement n'a été nécessaire ni lancé pour cette étape.**

## 1) Le problème observé
1. Une question hors sujet (« شكون ربح الماتش البارح؟ ») est classée `symptoms_query` par XLM-R, puis envoyée au générateur Atlas, qui répond n'importe quoi.
2. Atlas hallucine parfois sur de vraies questions de santé (brûlures d'estomac « pas de médicament », soif → calories, spéculation sur « تقيل »).

Deux couches, deux remèdes :

| Couche | Remède | Principe | Entraînement |
|---|---|---|---|
| Intention (qui laisse passer) | **Porte d'accès au générateur** (`GEN_GATE`, `SYMPTOMS_MIN_CONF`) | sélection avec rejet (*selective prediction*) : on n'appelle Atlas que si plusieurs signaux concordent | non |
| Génération (qui invente) | **Entropie sémantique** (`USE_SEMANTIC_ENTROPY`) | on pose la question N fois ; si les réponses ne disent pas la même chose, on s'abstient | non |

## 2) Mesure de la porte d'accès (sur des prédictions XLM-R **déjà produites**, seed 11 ; `python ml/eval_gate.py <dossier xlmr>`)
Jeu : test + test_gold + test_fresh dédoublonnés ; 809 vraies `symptoms_query`, 326 questions `out_of_scope`.

| Politique | Vraies symptoms qui passent | Hors-sujet qui fuient vers Atlas |
|---|---|---|
| Ancienne (lexique OU intention) | 800/809 (98,9 %) | 45/326 (13,8 %) |
| Intention seule | 799/809 | 43/326 (13,2 %) |
| Intention conf ≥ 0,9 OU lexique | 796/809 | 43/326 (13,2 %) |
| Intention conf ≥ 0,99 OU lexique | 789/809 | 34/326 (10,4 %) |
| Lexique seul | 524/809 (64,8 %) | 2/326 (0,6 %) |
| **Intention conf ≥ τ ET lexique (`both`, défaut)** | **523/809 (64,6 %)** | **0/326 (0 %)** |

Lecture honnête :
- **Le seuil de confiance seul ne sert presque à rien** : les erreurs sont quasiment toutes à confiance 0,99–1,00 (le softmax est surconfiant). Sur test_fresh, les 2 hors-sujet qui fuient ont une confiance de 0,99 et 0,56.
- Ce qui bloque la fuite est le **désaccord entre deux détecteurs indépendants** (modèle ET lexique de mots-clés). Prix : seulement ~65 % des vraies questions de symptômes atteignent Atlas ; les autres reçoivent le message sûr « pose ta question au pharmacien/médecin ». Choix assumé : mieux vaut s'abstenir que répondre à côté.
- Le jeu de test est très répétitif (beaucoup de variantes d'un même gabarit, p. ex. « kifach nbdl lmot de passe ») : le 13 % de fuite de la ligne « ancienne » est gonflé par quelques gabarits. Sur test_fresh (301) et test_gold (176) les fuites sont de 2/30 et 1/11.
- Données écrites par une IA : à confirmer avec de vraies questions (`real_questions.csv`, toujours à faire).
- Réglage : `GEN_GATE=either|conf|both`. Le lexique peut être enrichi (sans entraînement) pour remonter le rappel de `both` (manquants typiques : « do I have anémie », « skhana », « hiccups »).

Sans modèle distant (`INTENT_BACKEND=local`), le comportement reste celui d'avant (lexique seul).

## 3) Entropie sémantique (`backend/app/semantic.py`)
Référence : Farquhar et al., *Detecting hallucinations in large language models using semantic entropy*, Nature 2024 (version discrète).

1. **Échantillonner** `SE_SAMPLES` (5) réponses d'Atlas, température `SE_TEMPERATURE` (0,8), en parallèle.
2. **Regrouper par sens** : cosinus d'embeddings multilingues (`paraphrase-multilingual-MiniLM-L12-v2`, route `/embed` du serveur Colab) ≥ `SE_SIM` (0,8) ; si indisponible, repli lexical (Jaccard).
3. **Entropie** des tailles de groupes, normalisée par log N → [0, 1] (5 d'accord = 0 ; 5 différentes = 1).
4. **Décision** : ≥ `SE_THRESHOLD` (0,5) → message fixe d'abstention (« ما كنتأكدش… سول الصيدلي أو الطبيب ») ; sinon on garde la réponse médiane du groupe majoritaire, qui **passe encore** par le garde-fou de sécurité v2. Trop peu de réponses valides (serveur en panne) → repli fixe.

Avec N = 5 : (5) → 0 ; (4,1) → 0,31 ; (3,2) → 0,42 ; (3,1,1) → 0,59 ; (2,2,1) → 0,66 ; tous différents → 1. Le seuil 0,5 revient à « abstention dès qu'il y a ≥ 3 sens différents ».

### Ce qui a été vérifié ici et ce qui ne l'a pas été
| Vérifié (tests automatiques, `tests/test_abstention.py`, 17 tests) | **Non vérifié** |
|---|---|
| calcul de l'entropie (bornes), regroupement lexical et par vecteurs, abstention si réponses contradictoires, pas d'abstention si cohérentes, repli si trop peu d'échantillons, garde-fou toujours appliqué, politiques de porte, scénario de bout en bout « question de sport classée symptoms_query → pas d'appel à Atlas » | échantillonnage réel d'Atlas (Ollama) ; qualité des embeddings en darija ; la route `/embed` sur un vrai Colab (code écrit, notebook régénéré, jamais exécuté) ; le **seuil 0,5 (non calibré)** ; le gain réel sur les hallucinations d'Atlas |

### Limites à dire à l'oral
- Une erreur **cohérente** (Atlas se trompe toujours de la même façon) n'est pas détectée ; seule la relecture humaine ou une source factuelle la corrige.
- Latence × N et charge GPU × N ; c'est pourquoi c'est désactivé par défaut.
- Le regroupement dépend des embeddings : en darija/arabizi, deux paraphrases peuvent être séparées (trop d'abstentions) ou deux réponses contradictoires fusionnées.

## 4) Calibrer le seuil (à faire sur le PC ou Colab où Atlas répond)
```
python ml/calibrate_abstention.py score ml/abstention_questions.csv scores.csv   # 25 questions : 15 santé + 10 pièges
# relire scores.csv, remplir la colonne human = ok | bad
python ml/calibrate_abstention.py fit scores.csv                                  # AUROC + couverture/précision par seuil
```
Critère de réussite proposé : AUROC (bad > ok) nettement > 0,5 ; choisir le seuil qui garde une couverture acceptable avec 0 mauvaise réponse restante. 25 questions = indicatif seulement ; étendre à 100 si possible.

## 5) Activer
`.env` : `USE_HEALTH_GENERATOR=true`, `USE_SEMANTIC_ENTROPY=true`, `SE_THRESHOLD=…` (après calibration). Pour les embeddings : `INTENT_URL` + `INTENT_TOKEN` du notebook tunnel (le serveur d'intention doit tourner ; `/embed` charge le modèle d'embeddings au premier appel).
La réponse de `/chat` contient `generator.entropy` et `generator.blocked_reason` (`semantic_entropy`, `too_few_samples`, ou une raison du garde-fou).

## 6) Techniques voisines (non implémentées, pour la discussion)
Prédiction conforme (garantie de couverture, demande un jeu de calibration étiqueté), mise à l'échelle de la température (recalibre le softmax ; ne corrige pas un modèle qui se trompe avec certitude), détection hors-distribution (distance dans l'espace des embeddings), vote entre plusieurs graines (demande de sauvegarder les 3 modèles XLM-R).
