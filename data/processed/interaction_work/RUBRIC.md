# Consigne de relecture des paires d'interactions (périmètre 100 molécules)

Tu lis des extraits OFFICIELS français (RCP §4.5 pour 20 molécules ; NOTICE patient BDPM pour 80 molécules). Pour chaque paire (A,B) tu décides s'il existe une interaction entre A et B
d'après CES extraits seulement, et à quel niveau. Tu n'ajoutes AUCUNE connaissance extérieure, AUCUNE dose, AUCUN conseil. Tu ne reformules pas une contre-indication en son contraire.

## Entrée
`batch_XX.jsonl` : une ligne JSON par paire : pair_id, a, b, a_class, b_class, evidence[] (direction "X -> Y", chunk_id, doc rcp|notice, match_type name|class, matched_term, excerpt, source_ref).
`direction "A -> B"` = l'extrait vient du texte de A et mentionne B (par son nom, ou par une CLASSE qui contient B).

## Sortie
`reviewed_XX.jsonl` : EXACTEMENT une ligne JSON par paire d'entrée (même pair_id), champs :
- pair_id (str, identique)
- applies : "yes" | "no" | "review"
  * yes = un extrait décrit bien un risque/précaution entre A et B (ou entre A et la classe qui contient B, et B appartient réellement à cette classe sans restriction du texte).
  * no  = l'extrait ne concerne PAS cette paire : ex. la classe citée ne contient pas B (« bêta-bloquants non sélectifs » vs un bêtabloquant cardiosélectif ; « diurétiques épargneurs de potassium » vs furosémide),
          la mention désigne la molécule elle-même, ou le contexte n'est pas une interaction (liste d'exemples de médicaments contre l'hypotension sans risque décrit, etc.). Dans ce cas : reason_if_no obligatoire.
  * review = doute réel (texte ambigu, tableau illisible, restriction de dose/sélectivité qu'on ne peut pas trancher).
- level : 0..4 ou null  (null si applies != "yes")
  * 4 = contre-indiquée (« ne prenez jamais … avec », « contre-indiqué », « ne doit pas être associé »)
  * 3 = déconseillée (« déconseillé », « à éviter », « ne pas associer sauf avis du médecin »)
  * 2 = précaution (« prévenez votre médecin/pharmacien », « surveillance », « adaptation du traitement », « risque majoré de … »)
  * 1 = à prendre en compte (mention générale « peut modifier l'effet / être modifié », sans consigne)
  Si le texte est une simple énumération sans consigne, niveau 1 maximum ; si l'extrait vient d'un RCP avec en-tête de catégorie visible, utilise l'en-tête (level_basis = rcp_heading).
- level_basis : "rcp_heading" | "rcp_wording" | "notice_wording" | "ai_default" (aucune consigne claire)
- condition : condition de dose / population / sélectivité écrite dans le texte ("" sinon)
- dose_dependent : true si une dose ou un facteur de risque conditionne le niveau, sinon false
- effect_fr : 1 phrase FRANÇAISE, paraphrase fidèle de l'effet décrit dans le texte (≤ 30 mots). "" si applies = no
- action_text : consigne du texte telle quelle ou résumée fidèlement ("" si le texte n'en donne pas). Jamais de dose chiffrée inventée.
- evidence : liste de 1 à 3 objets {chunk_id, quote}. `quote` = copie MOT POUR MOT (≤ 25 mots, casse/accents/apostrophes comme dans l'extrait) d'un passage de l'extrait du chunk_id cité. Un script vérifie que la citation existe dans le chunk ; si elle n'existe pas la ligne sera rejetée.
  Si applies = "no", donne quand même 1 citation (celle qui a trompé la détection).
- confidence : "high" | "medium" | "low"
- text_clarity : "clear" | "ambiguous" | "garbled"
- match_scope : "name" (le texte nomme l'autre molécule) | "class" (seulement via la classe) | "both"
- reason_if_no : str ("" si applies != no)

## Règles de prudence
- Quand deux sens (A→B et B→A) donnent des niveaux différents, mets le niveau le PLUS élevé et cite les deux extraits.
- Si le texte dit seulement « informez votre médecin si vous prenez d'autres médicaments tels que … » sans décrire de risque : applies="yes", level=1, confidence="low".
- Les familles larges (« antidépresseurs », « anti-inflammatoires », « corticoïdes », « diurétiques ») : applies="yes" seulement si B appartient clairement à la famille ET l'extrait décrit un risque pour la famille.
- Toute décision de classe médicale reste une LECTURE IA non validée : mets confidence="low" au moindre doute.

## Vérification
Après écriture, exécute : `python /home/claude/smartdwa/scripts/validate_interactions_review.py <numéro de lot>` (ex. `00`) : corrige jusqu'à 0 erreur de format. Les citations non retrouvées sont à corriger (recopie exacte).

## Reprise (fichier de sortie partiellement rempli)
`reviewed_XX.jsonl` contient peut-être déjà des lignes valides : NE LES RÉÉCRIS PAS. Lance d'abord `python /home/claude/smartdwa/scripts/validate_interactions_review.py XX | grep "non traitée"` pour connaître les paires manquantes, lis seulement ces lignes dans batch_XX.jsonl (par ex. avec grep -n sur le pair_id) et AJOUTE leurs lignes (append).
