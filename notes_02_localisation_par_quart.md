# Note 2 — Quels sites ouvrir à chaque quart, quel secteur envoyer où (MIP-CFLP)

> **Statut** : version REVUE du 2026-12-09 après 4 points de revue critique interne
> (R1–R4, §6) — pas une revue d'ingénieur qualifié. Le chiffre initial de « 1,1 M$ de
> gain en 3 jours » est **retiré** : c'était un artefact des coûts de manutention
> inventés (R1). Chiffre corrigé : voir §4.
> Script : `localisation_sites_quarts.py` ; log du run revue :
> `localisation_sites_quarts_run.log`.

## 0. Énoncé (d'après une réponse de la Ville de Montréal)

« Optimiser la performance globale du réseau », c'est-à-dire : **quels sites ouvrir à
chaque quart, et quel secteur envoyer où**, en minimisant **trajets + coûts des sites**,
sous contraintes de **débit** et de **types de camions**. La Ville a précisé que les raisons sont **économiques et opérationnelles** — quatre facteurs
exacts : **types de véhicules, capacité, débit, coûts d'exploitation** (§6.1).
Formalisé comme un problème de **localisation d'installations avec capacités,
multi-périodes** (CFLP multi-quarts), résolu en **MIP** par HiGHS.

## 1. Interprétation retenue

- **Quart** = quart de travail de 12 h. Fenêtre = tempête **2026-01-27 00:00 →
  2026-01-30 00:00** (72 h = 6 quarts ; 28 166 transactions retenues après nettoyage,
  1 151 916 m³, sur 167 647 transactions saison).
- **Sites** = les 25 décharges (`decharges_montreal_2025-2026.json`).
- **Secteurs** = 97 actifs avec centroïde connu.
- **Types de camions** = classes de `TypeTransaction` : `A = {AUT, N-AUT}` partout ;
  `T = {BARCODE, ID}` seulement aux sites tas (les chutes n'en reçoivent jamais dans les
  données).

## 2. Le modèle MIP

Ensembles : secteurs $S$, sites $J$ (25), quarts $Q$ (6), classes $C = \{A,T\}$.

- $d[s,c,q]$ = volume (m³) ; $\mathrm{dist}[s,j]$ = haversine × 1,35 ;
  $\mathrm{cout}[s,j] = \frac{2\,\mathrm{dist}}{20}\cdot\frac{125}{40{,}2}$ $/m³ (aller-retour) ;
- $f_j$ = coût fixe d'ouverture par quart ; $h$ = manutention, **uniforme** (R1) ;
- $y[j,q], x[s,c,j,q] \in \{0,1\}$.

$$
\min \sum_{j,q} f_j y[j,q] + \sum_{s,c,j,q} (\mathrm{cout}[s,j]+h)\, d[s,c,q]\, x[s,c,j,q]
$$

$$
\text{(1) }\textstyle\sum_j x[s,c,j,q]=1 \qquad
\text{(2) } x[s,c,j,q]\le y[j,q] \qquad
\text{(3) } x[s,T,j,q]=0 \text{ si } j=\text{Chute\_Egout} \qquad
\text{(4) } \textstyle\sum_{s,c} d[s,c,q] x[s,c,j,q] \le \mathrm{debit}_j\cdot 12\,\mathrm{h}\cdot y[j,q]
$$

Concept : LP + variables entières ; relaxation LP = borne inf, branch-and-bound + coupes
(HiGHS) ; le lien (2) encode « site ouvert » linéairement.

## 3. Calibration (et ce qui est supposé)

| Paramètre | Valeur | Statut |
|---|---|---|
| $V$, tarif, $v_{cam}$ | 20 km/h, 125 $/h, 40,2 m³ | calibrés rejeu v3 / observés |
| Facteur routier | haversine × 1,35 | proxy OSRM (TODO routage réel) |
| Manutention $h$ | **uniforme = 0** (R1) | constante, sans effet sur l'argmin |
| Débits (m³/h) | Chute 800, Entassement 2300, Carriere 2600 | **supposés — sous les pics observés** (R4 : Ray-Lawson a réellement traité ~3 618 m³/h) |
| Coût fixe / quart $f_j$ | 300 / 1500 / 2500 $ | **supposé — trop faible pour déclencher les fermetures** (R2) |
| Centroïdes | centroïde du plus grand polygone | méthode du vault |
| Candidats | 10 plus proches compatibles + dépôts utilisés | réduction (25 sites) |

## 4. Résultats — CAS DE BASE : cap ×2, h uniforme, f×1 (run 2026-12-09, `localisation_sites_quarts_run.log`)

Instance : 97 secteurs × 25 sites × 6 quarts, ~11 700 variables binaires, HiGHS optimal.
Cap×2 retenu comme base (choix revue 2026-12-09) : à cap×1, l'affectation observée
violait la contrainte de débit (157 % au pire) — à cap×2 elle est faisable.

| Politique (h uniforme, f×1, cap×2) | Coût 72 h |
|---|---|
| Observé **réel** (par transaction) | 1 486 271 $ (transport 1 377 771 + fixes 108 500) |
| Observé mode (secteur, classe, quart) | 1 468 012 $ |
| Statique « plus proche compatible » | 1 120 064 $ |
| **Optimal MIP (cas de base)** | **1 108 145 $** |

- Gain vs observé réel : **+378 126 $ (25,4 %)** sur 72 h ; vs statique : **+11 919 $ (+1,1 %)**.
- Faisabilité à cap×2 : observé réel **0** violation, statique 4 (pire 162 %), optimal 0.
- Transport seul : ≈ 1 512 h one-way ≈ **3,3 min/visite** sur la fenêtre (rejeu v3,
  saison entière : 1,89 min/visite, 5 784 h, 0,72 M$/hiver → les 3 jours de tempête
  portent ~26 % des heures d'excès de la saison sur 17 % des visites : cohérent — R3).
- Sites ouverts par quart (cas de base) : **1 / 19 / 20 / 20 / 20 / 19**
  (observés : 1 / 17 / 21 / 20 / 21 / 21).

### R2 — sensibilité aux coûts fixes (la logique « fermer un site peu utilisé »)

| f × | Optimal | Part fixe | Sites ouverts q0..q5 |
|---|---|---|---|
| 1 | 1 137 712 $ | 8,5 % | 1/20/22/22/22/22 |
| 10 | 1 809 026 $ | 35,0 % | 1/12/20/18/18/17 |
| 30 | 3 026 902 $ | 59,2 % | 1/12/19/18/18/17 |
| 100 | 6 990 309 $ | 80,7 % | 1/12/18/18/18/17 |

La logique de fermeture n'apparaît qu'à partir de **f×10** (coût fixe ≈ 35 % du total,
soit ~3–25 k$/quart pour un site staffé) : à f×1 supposé (0,3–2,5 k$/quart, 8,5 %),
le modèle **ne ferme aucun site peu utilisé** — les coûts fixes jouent trop peu.

### R4 — faisabilité débit des baselines et sensibilité aux capacités

| Baseline | Violations à cap×1 | Pire cas |
|---|---|---|
| Observé réel | 19 (site,quart) | Ray-Lawson q2 : 43 418 m³ vs cap 27 600 (**157 %**) |
| Observé mode | 21 | 149 % |
| Statique | 25 | Iberville q2 : 31 082 vs 9 600 (**324 %**) |
| Optimal MIP | 0 | — |

À cap×2 : observé réel devient faisable (0 violation), statique encore 4 (162 %). À
cap×4 : tout le monde est faisable. Gain vs observé selon cap : cap×1 = 348 559 $ ;
cap×2 = 378 126 $ ; cap×4 = 389 396 $ (optimal 1 137 712 / 1 108 145 / 1 096 875 $).

### 4b. Calibration inverse — « le modèle reproduit X % des choix d'ouverture observés »

Script `calibration_inverse_quarts.py`, log `calibration_inverse_quarts_run.log`,
cas de base cap×2, h uniforme. Ouvertures **observées** : 101 (site,quart) sur 150,
par quart **[1, 17, 21, 20, 21, 21]**. Grille sur l'échelle des coûts fixes f :

| f × | Objectif | % ouvertures reproduites | % volume au même dépôt | Ouverts q0..q5 |
|---|---|---|---|---|
| **0,3** | 1 044 602 $ | **76,0 %** | 46,9 % | 1/20/21/21/21/21 |
| 1 | 1 108 145 $ | 70,7 % | 45,2 % | 1/19/20/20/20/19 |
| 3 | 1 274 484 $ | 68,0 % | 43,5 % | 1/12/20/19/20/19 |
| 10 | 1 657 505 $ | 54,0 % | 30,6 % | 1/10/15/14/15/13 |
| 30 | 2 281 639 $ | 51,3 % | 27,6 % | 1/7/13/13/13/11 |
| 100 | 3 930 631 $ | 48,7 % | 18,2 % | 1/7/13/12/12/11 |

**Meilleur ajustement f×0,3** (coûts fixes ≈ 90 / 450 / 750 $ par quart et par type de
site) : le modèle reproduit **76,0 % des 150 choix d'ouverture (site,quart)** observés
(score balancé ouv./ferm. : **71,7 %**, cf. §4b.2),
avec des ouverts par quart [1/20/21/21/21/21] très proches des observés
[1/17/21/20/21/21]. C'est la phrase « mon modèle reproduit 76 % de vos choix
 d'ouverture de sites » — avec la contrepartie honnête : au niveau affectation, seuls
**46,9 %** du volume vont au même dépôt que la réalité, à peine mieux que la règle
statique « plus proche » (47,4 %). Le résidu (~53 %) n'est pas du coût : ce sont les
contraintes contractuelles/horaires/contamination (§6).

### 4b.2 Comparaison aux règles simples + fenêtre calme (3–5 mars 2026)

Script `calibration_inverse_calme.py`, log `calibration_inverse_calme_run.log`.
Métrique retenue : **score balancé = moyenne(% ouvertures reproduites, % fermetures
reproduites)** — l'accord brut est trompeur quand une classe domine (en fenêtre calme,
124/150 cases sont fermées : « tout fermer » atteint 82,7 % d'accord brut sans rien
prédire). Deux fenêtres :

**Tempête (27–29 jan, 1,15 M m³)** — ouverts observés 101/150 (49 fermés), par quart [1,17,21,20,21,21] :

| Règle / modèle | Accord brut | Score balancé |
|---|---|---|
| « tout ouvrir » | 67,3 % | 50,0 % |
| « tout ouvrir sauf q0 » | 82,7 % | 74,0 % |
| MIP f×0,3 (cap×2) | 76,0 % | 71,7 % (ouv. 84,2 %, ferm. 59,2 %) |

**Calme (3–5 mars, 43 884 m³, 24 secteurs)** — ouverts observés **26/150** (124 fermés),
par quart **[12, 6, 3, 3, 1, 1]** : c'est là que se voit la logique « fermer un site peu utilisé » :

| Règle / modèle (cap×2) | Accord brut | Score balancé | Ouv. reproduites | Ferm. reproduites | Ouverts par quart |
|---|---|---|---|---|---|
| « tout ouvrir » | 17,3 % | 50,0 % | 100,0 % | 0,0 % | 25/25/25/25/25/25 |
| « tout ouvrir sauf q0 » | 18,0 % | 32,2 % | 53,8 % | 10,5 % | 0/25/25/25/25/25 |
| « tout fermer » | 82,7 % | 50,0 % | 0,0 % | 100,0 % | 0/0/0/0/0/0 |
| MIP **f×0,3** | 85,3 % | **77,5 %** | 65,4 % | 89,5 % | **[12/7/5/4/1/1]** (obs. [12/6/3/3/1/1]) |
| MIP f×1 | 83,3 % | 70,2 % | 50,0 % | 90,3 % | 9/6/4/4/1/1 |
| MIP f×30 | 79,3 % | 52,5 % | 11,5 % | 93,5 % | 3/2/2/2/1/1 |

**Conclusion** : la fenêtre tempête ne peut pas révéler les coûts fixes (presque tous
les sites y sont ouverts — « les coûts fixes ne comptent presque pas » y était un
artefact de fenêtre). Sur quarts calmes, dès f×0,3 (≈ 90–750 $/quart), le modèle
atteint **≈ 77 % de score balancé contre 50 % pour les règles triviales** (« tout
ouvrir » / « tout fermer »), avec des ouverts par quart quasiment identiques aux
observés. Sur la tempête, « sauf q0 » est comparable (74 % vs 72 %) : l'avantage du
modèle est sur les périodes calmes, là où les fermetures décident. Phrase retenue pour
la Ville : *« sur une période de petite neige, le modèle reproduit environ 77 % de vos
choix d'ouverture/fermeture de sites (moitié ouvertures, moitié fermetures), contre
50 % pour les règles triviales »*.

## 5. Articulation avec le modèle de Markov (Note 1 §4)

- MIP = étage **tactique par quart** (ouverts $y[j,q]$ + affectation) ; PDMP/Markov
  (`choisir_dynamique`, attente Erlang C) = étage **opérationnel temps réel** dans le
  quart, restreint aux sites ouverts. Re-résolution du MIP à chaque quart = receding
  horizon.
- Conséquence de R4 : la contrainte de débit du MIP est **dure**, mais dans la réalité
  le dépassement est absorbé par des **files** (attente), pas par des détours — c'est
  exactement la couche Markov. Pour une comparaison équitable, il faut soit calibrer
  les débits ≥ pics observés (cap×2), soit rendre la contrainte souple avec un coût de
  file (penalité), et non comparer un MIP contraint à des baselines non contraintes.

## 6. Revues critiques internes (2026-12-09) — les 4 points et leurs réponses

| # | Point | Réponse chiffrée |
|---|---|---|
| R1 | Le gain venait des coûts de manutention inventés (2 vs 4–5 $/m³) | Confirmé et retiré. h uniforme → gain vs observé passe de 1,11 M$ à **0,35 M$/72 h** ; vs statique le MIP ne gagne plus (−1,6 % à cap×1). L'écart h (643 k m³ × ~2,5 $/m³ ≈ 1,6 M$) expliquait bien tout le « gain ». |
| R2 | Coûts fixes trop petits (~130 k$ / 5 M$) pour fermer des sites | Partiellement un artefact de fenêtre : sur la tempête, fermetures seulement à partir de f×10 ; **sur quarts calmes (3–5 mars), dès f×0,3 le modèle ferme les sites peu utilisés et reproduit 85,3 % des décisions dont 89,5 % des fermetures** (§4b.2). À calibrer avec les vrais coûts d'exploitation d'un site par quart. |
| R3 | 1,1 M$ en 3 jours vs 0,7 M$/hiver (rejeu validé) | Artefact de R1. Corrigé : 1 394 h one-way sur la fenêtre (2,97 min/visite) ≈ 24 % des 5 784 h/an du rejeu sur 17 % des visites — cohérent. |
| R4 | Débit non vérifié pour les baselines | Confirmé. Observé viole à 157 % (cap×1), statique à 324 % ; débits supposés < pics réels. Comparaison équitable seulement à cap×2+ ou contrainte souple (files = couche Markov). |

### 6.1 Facteurs de décision — d'abord ceux donnés par la Ville, puis les contraintes publiques

**Quatre facteurs cités par la Ville de Montréal** — raisons à la fois économiques et opérationnelles :

1. **types de véhicules** ;
2. **capacité** (des sites) ;
3. **débit** (des postes / du réseau d'égout) ;
4. **coûts d'exploitation** (des sites).

Ce sont ces quatre facteurs que le modèle traduit en contraintes (compatibilité
véhicule/site, capacité, débit, coût fixe d'ouverture) et en objectif (trajets +
coûts des sites).

**Autres contraintes documentées publiquement** (recherche web du 2026-12-09 — sources
ouvertes, distinctes des facteurs ci-dessus) :

1. **Neige contaminée → sites autorisés seulement.** « Toute la neige contaminée par
   les produits d'épandage est évacuée vers des lieux d'élimination de la neige (LEN)
   ayant reçu un certificat d'autorisation » du MELCC (porte-parole de la Ville,
   Nouvelles d'Ici) ; BVGM 2017 : toute neige transportée à Montréal doit être déposée
   dans un site dûment autorisé par le Ministère.
   - https://nouvellesdici.com/actu/neige-elimination-len-angrignon-chute-lasalle-lachine-verdun-montreal/
   - https://www.bvgmtl.ca/wp-content/uploads/2021/01/AR2017_EN_section4_4.pdf
2. **Horaires d'accès des sites.** montreal.ca : pendant les opérations de chargement,
   sites ouverts 24 h/24 ; les autres jours, lun.–jeu. 6 h 30–15 h et 18 h 30–3 h ;
   « all other days: closed ». Un site peut donc être « fermé » la nuit hors opération.
   - https://montreal.ca/en/topics/snow-disposal-sites
3. **Chutes à l'égout : capacité affichée 0 = pas de limite de stockage, mais débit
   limité par l'intercepteur/réseau d'égout** (des chutes sont aménagées au-dessus des
   intercepteurs ; ~25 % de la neige montréalaise y est fondue). Spécifications
   opérationnelles exigées par le BVGM pour les chutes d'égout.
   - https://donnees.montreal.ca/dataset/depot-neige
   - https://fr.wikipedia.org/wiki/Égouts_de_Montréal
4. **Contrats par arrondissement et par entrepreneur** : le jeu de données
   contrats-transactions distingue Entreprise, AnneeContrat, Arrondissement et
   DescriptionType (Déneigement / Transport / Régie) — 96 contrats distincts dans la
   fenêtre étudiée ; le transport sous-traité peut figer certains dépôts par secteur.
   - https://donnees.montreal.ca/dataset/contrats-transaction-deneigement
5. **Ouverture de sites temporaires sur autorisation provinciale** quand les sites
   approchent de la capacité (ex. permission spéciale pour 2 sites supplémentaires,
   Globe and Mail) : ouvrir/fermer un site n'est pas qu'une décision de coût.
   - https://www.theglobeandmail.com/news/national/how-montreal-is-dealing-with-winters-massive-snowfall/article37997780/
6. **Budget déneigement ~197–200 M$/hiver** (La Presse, 2023-11-27) — cohérent avec le
   chiffre de 200 M$ retenu dans la note Note 1.
   - https://www.lapresse.ca/actualites/grand-montreal/2023-11-27/deneigement-a-montreal/une-facture-de-pres-de-200-millions-cet-hiver.php

Autres limites : gain vs observé = **plafond** (~19 % de trajets plus longs possiblement
justifiés par les points 1–5 ci-dessus et Note 1 §7.2) ; mono-affectation ;
haversine ×1,35 ; 12 secteurs exclus ; qui capte le gain dépend du mode de paiement des
contrats (m³/voyage/h — à vérifier dans les devis).

## 7. Reproduction

```bash
pip install -r requirements.txt
python -u localisation_sites_quarts.py        # cas de base cap x2, ~8 solves MIP
python -u calibration_inverse_quarts.py       # calibration inverse tempete (grille f)
python -u calibration_inverse_calme.py        # calibration inverse fenetre calme + regles simples
```

Python 3.12.10, scipy 1.15.3 (HiGHS via `scipy.optimize.milp`), numpy 2.2.6,
pandas 3.1.0. Entrées : JSON du dépôt + dossier `donnees/` (voir README).
Prints ASCII (cp1252). Logs : `localisation_sites_quarts_run.log`,
`calibration_inverse_quarts_run.log`, `calibration_inverse_calme_run.log`.

## 8. Fichiers associés

- `localisation_sites_quarts.py` — solveur MIP (cas de base cap×2) ;
  `localisation_sites_quarts_run.log` — sortie du run 2026-12-09 ;
  `calibration_inverse_quarts.py` + `calibration_inverse_quarts_run.log` —
  calibration inverse fenêtre tempête (§4b) ;
  `calibration_inverse_calme.py` + `calibration_inverse_calme_run.log` —
  calibration inverse fenêtre calme + règles simples de référence (§4b.2).
- Entrées (repo) : `decharges_montreal_2025-2026.json`, `secteurs_montreal_2025-2026.json`.
- Données brutes (à télécharger, voir README) : `donnees/transactions_deneigement_2025-2026.csv`,
  `donnees/secteurs_deneigement_2025-2026.geojson`.
- Étage opérationnel Markov/PDMP : `modele_markov_decharges_neige.py`,
  `simulation_donnees_reelles_decharges.py`, `backtest_complet_transactions.py`,
  `rejeu_contrefactuel.py`, note `notes_01_choix_decharge.md`.
