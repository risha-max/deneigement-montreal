# Déneigement à Montréal : le choix de la décharge à neige

Analyse des données ouvertes de la Ville de Montréal sur le transport de la neige (saison 2025-2026).
La question de départ : quand un camion de déneigement est chargé, vers quel site d'élimination
de la neige l'envoyer, et peut-on faire mieux que les choix observés ?

## Résumé des résultats

- **Rejeu de la saison 2025-2026** (183 426 transactions, 25 sites, 118 secteurs) : environ 19 %
  des chargements vont à un dépôt autre que le plus proche parmi ceux que leur secteur utilise
  habituellement.
- **Rejeu contrefactuel** : le gain possible vient surtout d'une meilleure affectation
  **statique** secteur → dépôt (plafond d'environ 0,7 M$ par hiver), et presque pas d'un
  dispatch en temps réel (environ 0,01 M$ par hiver).
- **Ce plafond n'est pas un gain garanti.** Le choix du site ne dépend pas que de la distance.
  La Ville indique qu'elle tient compte des **types de véhicules acceptés**, de la **capacité**
  des sites, du **débit** de camions par heure et des **coûts d'exploitation**, pour optimiser
  le réseau entier plutôt que chaque trajet.
- **Modèle par quart de travail** (note 2) : un problème de localisation d'installations avec
  capacités, sur plusieurs quarts (MIP résolu avec HiGHS), qui choisit quels sites ouvrir à chaque
  quart et quel secteur envoyer où, avec une calibration inverse sur les données observées.

Les chiffres sont des ordres de grandeur issus d'hypothèses (distance à vol d'oiseau × 1,35,
coûts de site supposés). Les limites sont détaillées dans les notes.

## Contenu

| Fichier | Rôle |
|---|---|
| `notes_01_choix_decharge.md` | Note principale : problème, état de l'art, modèle de files (Markov), simulations, rejeu contrefactuel, limites |
| `notes_02_localisation_par_quart.md` | Quels sites ouvrir à chaque quart et quel secteur envoyer où (MIP, HiGHS) |
| `backtest_tempete_2026-01-27_29.md` | Backtest de la tempête du 27 au 29 janvier 2026 |
| `modele_markov_decharges_neige.py` | Modèle jouet des files d'attente aux décharges |
| `simulation_donnees_reelles_decharges.py` | Simulation avec les 25 vrais sites (scénario illustratif) |
| `backtest_complet_transactions.py` | Backtest descriptif sur toutes les transactions |
| `rejeu_contrefactuel.py` | Rejeu : politique observée contre politiques alternatives |
| `localisation_sites_quarts.py` | Solveur MIP par quart (cas de base) |
| `calibration_inverse_quarts.py`, `calibration_inverse_calme.py` | Calibration inverse (fenêtre de tempête, fenêtre calme) |
| `*_run.log` | Sorties des exécutions |
| `decharges_montreal_2025-2026.json` | Les 25 sites d'élimination (type, capacité, position) |
| `secteurs_montreal_2025-2026.json` | Centroïdes des secteurs de déneigement |

## Reproduire

1. Installer Python 3.12 et les dépendances :
   ```bash
   pip install -r requirements.txt
   ```
2. Télécharger les données brutes dans un dossier `donnees/` à la racine du dépôt
   (elles ne sont pas incluses, car trop volumineuses) :
   - `donnees/transactions_deneigement_2025-2026.csv` : ressource « Transactions de
     déneigement - Saison 2025-2026 » du jeu
     [Contrats et transactions de déneigement](https://donnees.montreal.ca/dataset/contrats-transaction-deneigement).
   - `donnees/secteurs_deneigement_2025-2026.geojson` : jeu « Secteurs de déneigement »
     (GeoJSON) sur le [portail des données ouvertes](https://donnees.montreal.ca/).
3. Lancer les scripts depuis la racine du dépôt, par exemple :
   ```bash
   python rejeu_contrefactuel.py
   python localisation_sites_quarts.py
   ```

## Données et licence des données

Données ouvertes de la Ville de Montréal, sous licence
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fr) :
[Contrats et transactions de déneigement](https://donnees.montreal.ca/dataset/contrats-transaction-deneigement),
[Dépôts à neige](https://donnees.montreal.ca/dataset/depot-neige), secteurs de déneigement.

Ce travail est indépendant et n'est ni produit ni approuvé par la Ville de Montréal.
