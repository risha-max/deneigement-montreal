# Note 1 — Camions de déneigement en attente aux décharges à neige de Montréal

> **Statut après trois revues critiques internes (2026-12-03/04)** : le rejeu contrefactuel v3
> (§7.2) montre que le gain vient d'une règle **statique** (dépôt autorisé le plus proche),
> pas du dispatch temps réel : **PLAFOND ≈ 0,7 M\$/hiver** pour la réaffectation statique,
> ≈ **0,01 M\$/hiver** pour la couche temps réel seule. La recommandation porte sur la réaffectation
> secteur→dépôt, la couche temps réel n'étant que de la robustesse (tempêtes extrêmes, sites
> pleins). Voir §12. (Note : « revue critique interne », pas une revue d'ingénieur qualifié.)

## 0. Énoncé original et traduction

**Original (EN)** : « Snow trucks waiting at Montréal's snow dumps. Snow removal costs about
\$200M a winter (2023-24 figure). Planning the routes is already well studied, but choosing a dump
as queues build during a storm is less so. »

**Traduction (FR)** : « Des camions de déneigement qui attendent aux décharges à neige de
Montréal. Le déneigement coûte environ 200 M\$ par hiver (chiffre 2023-2024). La planification des
itinéraires est déjà bien étudiée, mais le choix d'une décharge au fur et à mesure que les files
s'allongent pendant une tempête l'est beaucoup moins. »

## 1. Problématique détaillée

Pendant une tempête, des centaines de camions-bennes convergent vers les sites d'élimination de
la neige de la Ville (25 sites en saison 2025-2026). Chaque camion choisit une décharge qui
minimise son temps de cycle — trajet + attente en file + déchargement — alors que tout évolue en
temps réel : files qui s'allongent ($n_j(t)$), capacité restante qui diminue ($V_j(t)$), intensité
de la tempête non stationnaire ($\lambda(t)$), routes ralenties ($v$ plus faible).

L'affectation statique (secteur → décharge la plus proche) concentre la demande sur les petits
sites proches du centre. Coût de référence : environ **200 M\$ par hiver** (estimation 2023-2024,
CBC 2023-11-27 ; +100 % d'un an à l'autre dans certains arrondissements). Deux niveaux : le
*stratégique* (où installer les décharges, quelle capacité) est bien étudié ; l'*opérationnel*
(quelle décharge **maintenant**, pendant la tempête) est le créneau ouvert. Hors scope : le choix
des emplacements de sites (fixe, déjà bien étudié, y compris sites temporaires et plans d'eau).

## 2. Solutions existantes (état de l'art)

Le problème générique — « à quelle file ce véhicule se joint en temps réel » — est résolu et
déployé ailleurs ; ce qui manque est le transfert vers les décharges à neige.

| Famille | Exemples | Granularité | Limite |
|---|---|---|---|
| Enquêtes de référence (neige) | Perrier, Langevin & Campbell, 4 parties (2007-2008) | saisonnière | surtout statique |
| Affectation secteur→décharge | EJOR 2007 (sector design and assignment) | statique | pas de réaction aux files |
| Plus proche du dynamique (neige) | MDP à tournées flexibles **hebdomadaires** (−12-16 % capacité, 5 quartiers pilotes) | hebdomadaire | pas à l'échelle de la tempête |
| Tournées urbaines | Transportation Science 2008 ; MIP (van Hoeve) ; vision YOLOv5 (2023) | par quart | trajet optimisé, pas le choix de décharge |
| **Mines** | Komatsu DISPATCH, Modular Mining DISPATCH, Cat MineStar Command | **temps réel** | art antérieur clé (domaine minier) |
| **Théorie des files** | JSQ optimal; RJSQ quasi-optimal avec trajets (arXiv 2505.04942); Dantzig & Ramser 1959 | temps réel | suppose l'état connu |
| **Déchets** | routage dynamique vers landfills; brevets US11386362B1, CA3148905A1; WM (INFORMS 2025) | temps réel | — |
| Données Montréal | `depot-neige` (25 sites), transactions (183 510) | rétrospectif | pas de file en temps réel |
| Logiciels hiver | Routeware SmartCity, ZenduIT | itinéraire | pas le « quelle décharge maintenant » |

**Constat** : aucun dispatch temps réel « quelle décharge maintenant » publié pour la neige ;
aucune mesure de file en direct aux décharges.

## 3. Données réelles de Montréal (données ouvertes CC-BY Québec)

### 3.1 Les 25 sites (`depot-neige`, saison 2025-2026)

| Champ | Signification | Variable modèle |
|---|---|---|
| `TypeDepot` | `Carriere` / `Entassement` / `Chute_Egout` | $\rho_j = 0$ (tas) vs débit de fonte/égout limité |
| `Capacite` | m³ (`0` pour chutes à l'égout) | $V_{\max,j}$ |
| `VolumeDeverse` | volume déversé, année en cours | $V_j(t)$ observable |
| `Latitude`, `Longitude` | entrée du site | position $x_j$ |

Totaux : 12 chutes à l'égout, 2 carrières, 11 entassements ; capacité ~14 M m³ ; ~7 M m³ déversés
sur l'année en cours.

### 3.2 Transactions (183 510 enregistrements, saison 2025-26)

`DateChargement`, `DateDechargement`, `NomSecteur` (118 secteurs), `NomDepot`, `volume`, contrat.

- **Jour record 2026-01-28** : 14 407 déchargements ; pic ~853 déchargements/h (22 h).
- Volume/camion : moyenne 40,0 m³, max 83,6 m³.
- Leg (chargement→déchargement) : médian ~14 min, p90 ~30 min les jours de tempête.
- Affectation observée : les gros sites centraux servent de nombreux secteurs
  (St-Michel–Robert : 54 secteurs, Angrignon : 34, Ray-Lawson : 23) → la Ville répartit **déjà
  partiellement** la charge.

*Souveraineté* : serveur au Québec/Canada (Loi 25, hors CLOUD Act), cohérent avec la stratégie
CIPO. (Détail barycentre/latence coupé à la revue : un hébergement à Montréal suffit, latence
négligeable à l'échelle de l'île.)

## 4. Le modèle (définitions)

### 4.1 Structure — PDMP

Soit $K$ décharges ; la décharge $j$ a $c_j$ postes, service $\sim\mathrm{Exp}(\mu_j)$, un volume
tampon $V_{\max,j}$, un taux de fonte $\rho_j$ ($0$ pour les tas ; > 0 pour fonteuse/chute, avec
débit limité par le réseau d'égout), et chargement $v$ par camion.

**État** : $X(t) = (n_1..n_K, V_1..V_K)$. Comme $V_j$ est continu, le processus est un
**processus markovien déterministe par morceaux (PDMP)**, pas une CTMC pure : transitions de $n_j$
aux taux $\lambda_j$ (arrivée, décision) et $\min(n_j,c_j)\mu_j$ (fin de déversement), et
$\frac{dV_j}{dt} = -\rho_j + v\cdot(\text{taux d'arrivées à } j)$ entre les sauts.

**Pleine** : $V_j + v > V_{\max,j}$ → site fermé aux nouveaux camions.

### 4.2 Attente — file M/M/$c_j$

Erlang C (régime stationnaire, valide hors surcharge transitoire) :
$C(c_j,a) = \frac{\frac{a^{c_j}}{c_j!}\frac{1}{1-r}}{\sum_{k=0}^{c_j-1}\frac{a^k}{k!} + \frac{a^{c_j}}{c_j!}\frac{1}{1-r}}$,
$W_q = \frac{C(c_j,a)}{c_j\mu_j-\lambda_j}$, avec $a=\lambda_j/\mu_j$, $r=\lambda_j/(c_j\mu_j)$.

En surcharge transitoire (tempête), le simulateur utilise l'approximation fluide pour la décision :
$W_j(n_j) = \max(0, \frac{n_j-c_j+1}{c_j\mu_j})$ — choix justifié par la revue (Erlang C stationnaire
ne vaut pas en transitoire).

### 4.3 Politique myope

$$j^*(x,X) = \arg\min_{j\text{ ouvert}} [\, T(x,j) + W_j(n_j) + 1/\mu_j \,],\qquad
T(x,j) = \frac{\kappa\, d(x,j)}{v},\quad C = L + T + W_j + 1/\mu_j + T(j,x).$$

La myopie évite l'explosion du MDP complet ; JSQ/RJSQ justifie la quasi-optimalité. Avec information
retardée ($\tau$, pertes $p$), décisions sur $X(t-\tau)$ ; risque d'oscillation → RJSQ ou warning
avec temps-avant-remplissage $\frac{V_{\max,j}-V_j}{\text{débit}}$.

## 5. Simulation jouet (`modele_markov_decharges_neige.py`)

12 h, 50 camions, 6 décharges. Dynamique vs statique (plus proche) : attente/déversement
2,5-3,3 min vs 12,7-14,0 min ; robuste à info dégradée (τ=15 min + 50 % pertes → 6,5 min, toujours
mieux que statique). Scénario « site plein à 600 m³ » : remplissage, refus, reroute — la détection
pleine→fermeture→reroute fonctionne. (Scénario jouet, mécanismes seulement.)

## 6. Simulation 25 vrais sites (`simulation_donnees_reelles_decharges.py`) — scénario illustratif, hors recommandation

Entrées réelles (25 sites, profil 27-29 janvier 2026, 118 secteurs, flotte 1 300 camions),
capacité recalibrée à ~900/h (BAYS_TOTAL=90 ≥ pic réel 853/h). **Attention (revue)** : la politique
« statique = plus proche » de cette simu est un homme de paille — la pratique réelle répartit déjà
partiellement (§3.2, §7). Les écarts de ce scénario ne sont **pas citables** comme gain. Ce qui
reste : la contrainte qui bite en tempête est le débit des postes $c_j\mu_j$ (files au portail), pas
le volume des sites (remplissage < 50 %).

## 7. Mesures sur les vraies transactions

### 7.1 Backtest descriptif — 183 426 transactions (`backtest_complet_transactions.py`)

File estimée = leg − baseline paire secteur→dépot (baseline = p05). Moyenne 13,1 min, p50 9,
p90 25, p99 64 ; 29 % des transactions > 15 min. **Total 40 014 h de « leg en excès »** →
4,0-6,4 M\$/hiver à 100-160 \$/h (DTNI-11B). **Caveat (revue)** : c'est un excès de durée, pas une
file — ça inclut trafic de tempête, routes lentes, pauses, erreurs d'horodatage (max aberrant 7 j).
C'est une **borne haute large**, non un gain récupérable.

### 7.2 Rejeu contrefactuel v3 — décomposition statique vs temps réel (`rejeu_contrefactuel.py`)

Même arrivées réelles (183 426), mêmes 25 sites, positions des secteurs = centroïdes réels des
181 polygones GeoJSON, **dépôts autorisés = utilisés ≥ 5 % par le secteur** (revue 3), capacité
par site = part au pic global (~980/h), vitesse 20 km/h. **Validation** : sim obs leg moy 17,8 /
p50 15 / p90 30 vs réel 16,7 / 14 / 28 — le rejeu colle aux vrais legs.

Trois politiques rejouées (saison entière) :

| Politique | leg moy | leg p90 | file totale |
|---|---|---|---|
| réelle (`obs`) | 17,8 min | 30 | 1 456 h |
| **statique** : dépôt autorisé le plus proche (`nearest`) | 15,9 min | 27 | 1 361 h |
| dynamique temps réel (`dyn`, argmin trajet+file) | 15,9 min | 27 | 1 361 h |

**Décomposition du gain** (183 426 visites, 125 \$/h) :

| Composante | min/visite | heures/an | M\$/hiver |
|---|---|---|---|
| Statique : obs → nearest (règle fixe, sans serveur) | 1,89 | 5 784 | **0,72** |
| Temps réel : nearest → dyn | 0,00 | 0 | **0,00** |
| File seule (obs → dyn) | — | 95 h | 0,012 |
| **Total obs → dyn** | 1,89 | 5 784 | **0,72** |

**Biais centroïde testé** (revue 3) : gain dyn-vs-obs par taille de secteur — petits (<1,7 km²) :
5,16 min/visite ; moyens : 0,35 ; grands (>3,1 km²) : 0,80. Le gain est concentré dans les
*petits* secteurs (où le centroïde ≈ position réelle) → ce n'est **pas** un artefact de centroïde.

**Pourquoi ~19 % des camions vont-ils plus loin dans la pratique réelle ?** Le rejeu ne peut pas
le dire ; hypothèses non exclues, toutes liées aux contraintes §9.2 : horaires d'ouverture des
sites, contrats sectoriels qui imposent certains dépôts, neige contaminée routée vers des sites
spécifiques, position de la souffleuse dans le secteur (le centroïde n'est pas le point de
chargement réel), sites d'urgence/temporaires. Tant que ces raisons ne sont pas écartées,
**le 0,7 M\$ est un plafond**, pas un gain garanti.

**Conclusion (revue 3, confirmée par les chiffres)** : le gain vient à ~98 % du **trajet**
(règle statique « dépôt autorisé le plus proche »), pas de la file. Le dispatch temps réel n'apporte
en direct que ~95 h/an ≈ **12 k\$/hiver** — sa valeur est la **robustesse** (tempête extrême, site
plein, reroute). **Chiffre retenu : ≈ 0,7 M\$/hiver pour une réaffectation statique secteur→dépôt**
(0,5-1,0 M\$ avec incertitudes : haversine × 1,35 au lieu de routage OSRM, service synthétique).

## 8. Coût, gain et rentabilité (chiffres unifiés)

- **Gain : PLAFOND ≈ 0,7 M\$/hiver**, attribuable à la **réaffectation statique** secteur→dépôt
  (contrefactuel v3 §7.2). C'est un plafond, pas un gain garanti : les ~19 % de camions que la
  pratique réelle envoie **plus loin** que le dépôt autorisé le plus proche peuvent être
  justifiés (horaires d'ouverture des sites, contrats sectoriels, neige contaminée, position de
  la souffleuse vs centroïde du secteur — §9.2) ; dans ce cas le gain réel est inférieur à
  0,7 M\$. La couche dispatch temps réel seule ≈ 0,01 M\$ direct (robustesse seulement).
  Borne haute backtest 4-6 M\$ non récupérable en majorité (trafic/artefacts, §7.1).
- **Qui paie l'attente ?** (revue) : si les contrats de transport sont payés au m³ ou au voyage,
  le temps d'attente est un coût de l'entrepreneur, pas de la Ville ; le gain « Ville » passe alors
  par les prix des futurs appels d'offres. **À vérifier dans les devis de la Ville avant de
  chiffrer un gain Ville.**
- **Coût du produit retenu (réaffectation statique)** : quasi nul — analyste + données ouvertes.
  **Coût de la couche temps réel optionnelle**
  (robustesse uniquement, à ne financer que si la Ville la veut) : pilote 12-18 mois
  ~400-700 k\$ (éligible IRAP/Mitacs/InnovÉÉ), hébergement Québec 2-5 k\$/mois,
  run 150-250 k\$/an.
- **Verdict honnête (après revue 3)** : le produit à vendre n'est **pas** un dispatch temps réel
  (gain direct ≈ 12 k\$/hiver), mais une **réaffectation statique secteur→dépôt** (~0,7 M\$/hiver,
  outil offline, pas de serveur temps réel). Le dispatch temps réel ne se justifie que comme couche
  de robustesse (tempêtes extrêmes, sites pleins, reroute) — p99 des files 64 min. Coût d'une
  réaffectation statique : quasi nul (outil d'analyse sur données ouvertes).

## 9. Architecture et contraintes réelles

### 9.1 Architecture

- Serveur central au Québec (Loi 25, hors CLOUD Act) ; entrées = GPS camions + transactions
  (déjà collectés, CC-BY) → état estimé sans capteur : $n_j$ = camions au GPS dans un rayon du
  site, $V_j$ = cumul des chargements − $\rho_j t$. Fallback P2P (warnings + réservation).
- Hors scope : emplacements des sites (fixes) ; un site temporaire = une décharge de plus.

### 9.2 Contraintes réelles qui réduisent l'espace de décision (revue)

- affectations secteur→dépot souvent **contractuelles** ;
- horaires d'ouverture des sites ;
- débit des chutes à l'égout limité par le **réseau d'égout** (pas « capacité 0 = illimitée ») ;
- neige contaminée routée vers certains sites seulement ;
- entrepreneurs différents par arrondissement (la Ville opère par arrondissements).

## 10. Prochaines étapes

1. ~~Rejeu contrefactuel~~ **fait v3, validé** (§7.2) : gain = réaffectation statique, plafond
   ≈ 0,7 M\$/hiver ; dispatch temps réel ≈ 0,01 M\$ direct.
2. **Recommandation : réaffectation statique secteur→dépôt** — outil offline sur données ouvertes
   (quasi gratuit), pas de serveur de dispatch temps réel.
3. Affiner le plafond : routage réel (OSRM) au lieu de haversine × 1,35 ; vérifier dans les devis
   de la Ville le mode de paiement du transport (m³/voyage/h → qui capte le gain) et les raisons
   des ~19 % de trajets plus longs observés (horaires des sites, contrats, neige contaminée).

## 11. Fichiers associés (repo)

- `modele_markov_decharges_neige.py` — modèle jouet + robustesse (τ, pertes).
- `simulation_donnees_reelles_decharges.py` — simu 25 vrais sites (scénario illustratif §6).
- `backtest_complet_transactions.py` — backtest descriptif, 183 426 transactions.
- `rejeu_contrefactuel.py` — **rejeu contrefactuel** (politique observée vs dynamique).
- **Étage tactique par quart** (quels sites ouvrir, quel secteur envoyer où) :
  `localisation_sites_quarts.py` + `localisation_sites_quarts_run.log` +
  note `notes_02_localisation_par_quart.md`
  (MIP/CFLP multi-quarts résolu par HiGHS, **version revue 2026-12-09** : manutention
  uniforme, sensibilités coûts fixes/débits, faisabilité des baselines — §6 de la note
  4b ; le chiffre initial de 1,1 M$/3 j est retiré comme artefact). Le PDMP de §4 reste
  l'étage opérationnel temps réel, restreint aux sites ouverts par quart — §5 de la
  note 4b.
- `decharges_montreal_2025-2026.json` — 25 vrais sites. `secteurs_montreal_2025-2026.json` —
  centroïdes réels des 181 polygones de secteurs. `backtest_tempete_2026-01-27_29.md` — note.
- Données brutes (à télécharger, voir README) : `donnees/transactions_deneigement_2025-2026.csv`,
  `donnees/secteurs_deneigement_2025-2026.geojson`.

## 12. Réponse aux revues critiques internes (2026-12-03 et 2026-12-04)

*(Revue critique interne — pas une revue d'ingénieur qualifié.)*

**Revue 1 (2026-12-03)** :

| Point | Action |
|---|---|
| Retirer les « −77 % » de la recommandation | fait — §6 « hors recommandation », chiffrage unique §7.2/§8 |
| §6 mal calibrée (ρ≈1 construit, homme de paille) | recalibrée à ~900/h ≥ pic 853/h ; statique « plus proche » = scénario illustratif non citable |
| Backtest = excès de durée, pas file | acté §7.1 (borne haute large) |
| Manque le contrefactuel | fait v1 §7.2, puis v2 après revue 2 |
| Incohérence 0,3-2 vs 1-3 M\$ | unifié : un seul chiffre sourcé |
| Qui paie l'attente (contrat m³/voyage ?) | §8 — à vérifier dans les devis |
| Contraintes réelles absentes | §9.2 ajoutées |
| CTMP → PDMP ; Erlang C stationnaire seulement | §4.1/4.2 corrigés |
| §3.2 barycentre/latence inutile | coupé |
| Lignes dupliquées/cassées, coquille « naiant » | corrigées |

**Revue 2 (2026-12-04)** :

| Point | Action |
|---|---|
| Centroïde des dépôts utilisés fabrique le gain de trajet | positions réelles des secteurs : centroïdes des 181 polygones GeoJSON (`secteurs_montreal_2025-2026.json`) |
| Rejeu « obs » ne reproduit pas les vrais legs | **validation ajoutée** : vitesse calibrée à 20 km/h → sim obs p50 15 / p90 30 vs réel p50 14 / p90 28 ; écart obs/dyn lisible seulement après ça |
| « file ≈ 0 » = artefact de calibration | capacités par site = part au pic **global** (~980/h) ; la file simulée obs existe (1 456 h/an) et dyn en retire ~92 h |
| Script vs doc : dh (4 h) vs leg (1,7 min) | unifié : le gain retenu est l'écart de **leg**, écrit dans le script (« GAIN RETENU ») |
| Gain compté partout, sans contraintes | dyn restreint aux dépôts réellement utilisés par le secteur (proxy contrat §9.2) ; 19,4 % des transactions changent de dépôt |
| « revue ingénieur qualifié » = affirmation fausse | renommé « revue critique interne » (en-tête et §12) |
| Coquilles : « écartselow », « M\$/h », print « rho ~ 1 » | corrigés |
| OSRM plutôt que haversine | reste en TODO (§10 étape 2) |

**Revue 3 (2026-12-04, v3 du rejeu)** :

| Point | Action |
|---|---|
| Le gain vient du trajet, pas du dispatch → test politique « statique = dépôt autorisé le plus proche » | fait : `nearest` ajoutée ; elle capte 100 % du gain (1,89 min/visite), dyn ajoute 0,00 |
| Biais centroïde (grands secteurs) | testé : gain concentré dans les petits secteurs (5,16 min/visite), pas les grands → pas un artefact |
| Dépôts autorisés = utilisés ≥ 1 fois | filtrés à ≥ 5 % du secteur |
| Chiffre script/doc | unifié : gain = écart de leg, décomposition statique/temps réel imprimée |

**Chiffre final retenu : PLAFOND ≈ 0,7 M\$/hiver pour une réaffectation statique secteur→dépôt**
(rejeu contrefactuel v3 validé, §7.2) ; dispatch temps réel ≈ 0,01 M\$ direct (robustesse).

**Revue 4 (points restants, 2026-12-04)** :

| Point | Action |
|---|---|
| Les ~19 % de camions envoyés plus loin non expliqués → 0,7 M\$ = plafond | §7.2 : paragraphe ajouté (horaires, contrats, neige contaminée, souffleuse vs centroïde) ; §8 : « PLAFOND » affirmé |
| Étape brevet §10 | supprimée |
| Incohérences §8 (pilote 400-700 k\$ à côté de « coût quasi nul »), §10 (deux étapes « 4 », « pilote en temps réel ») | §8 scindé : coût statique quasi nul vs coût temps réel optionnel ; §10 renuméroté 1-3, brevet et pilote temps réel retirés |
