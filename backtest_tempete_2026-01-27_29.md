# Backtest - tempete record Montreal 2026-01-27..29 (donnees ouvertes transactions, echantillon n=808)

Source: dataset vmtl-contrats-transaction-deneigement, ressource f9250133-843f-4cbf-bb1f-f758587bc312
(183 510 transactions saison 2025-26). leg = DateDechargement - DateChargement (trajet + file + deversement).
File estimee = leg - baseline paire secteur->depot (leg min observe sur la saison = trajet+deversement sans file).

## Files observees par jour (min)
- jours calmes: p50 0-8, p90 14-24
- 2026-01-27: p50 7, p90 16, max 24
- 2026-01-28 (jour record, 14 407 dechargements): p50 6, p90 16, max 80
- 2026-01-29: p50 4, p90 17, max 122

## Par site, jour record 2026-01-28 (p90 / max, min)
St-Michel Robert 32/80, Sartelon 32/32, De la Salle 29/29, Jules-Poitras 26/26,
Saint-Pierre 19/19, Verdun 19/21, Armand-Chaput 18/26, Ray-Lawson 18/22, Angrignon 13/75...
=> la Ville repartit deja bien (gros sites centraux servent 20-50+ secteurs); la file residuelle
   au pic = p90 ~16 min, max ~80-120 min par camion.

## Volume par camion (echantillon): moyenne 39.6 m3, max 83.6 m3

## ordres de grandeur du gain potentiel d'un dispatch dynamique
~36 000 visites-camions sur les 3 jours de tempete; gagner 5-10 min/visite en moyenne
= 3 000-6 000 camion-heures par mega-tempete; a ~100-150 $/h (entrepreneur loue)
= ~0.5-1 M$ par grosse tempete, plusieurs par hiver -> potentiel bas single-digit M$/an.

## Fichiers associes (repo)
- modele_markov_decharges_neige.py (modele jouet, politique dynamique vs statique)
- simulation_donnees_reelles_decharges.py + decharges_montreal_2025-2026.json (simu 25 vrais sites)
