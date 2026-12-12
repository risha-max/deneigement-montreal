#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Localisation d'installations avec capacités, multi-quarts (CFLP multi-periodes)
=================================================================================
Version REVUE 2026-12-09 — repond aux 4 points de revue (cf. note "Probleme 4b") :

  R1  la manutention h_j est supposee IDENTIQUE partout (h = 0, constante sans effet
      sur l'argmin) : on refait le calcul pour voir ce que le gain doit au transport
      pur + coûts fixes, sans artefact de h chute=2 vs tas=4-5 $/m3.
  R2  sensibilité aux coûts fixes d'ouverture f_j (x1, x10, x30, x100) : a partir de
      quel niveau le modele reproduit "fermer un site peu utilise, envoyer plus loin".
  R3  ordre de grandeur : gain exprime en heures de trajet ONE-WAY et min/visite, a
      comparer au rejeu v3 (1,89 min/visite, 5 784 h/an, 0,72 M$/hiver, saison entiere).
  R4  faisabilite DEBIT des baselines (observe reel par transaction, observe mode,
      statique plus-proche) vs solution optimale ; sensibilite aux capacites
      (x1, x2, x4) pour voir si le gain est un artefact de la contrainte de debit.

Modele (voir note 4b §2) :
  min  sum f_j y[j,q] + sum (cout[s,j] + h) d[s,c,q] x[s,c,j,q]
  s.c. sum_j x = 1 ; x <= y ; x[s,T,chute,q] = 0 ;
       sum d x <= debit_j * 12h * y[j,q] ; y, x binaires.

Resolution : scipy.optimize.milp (HiGHS). Prints ASCII uniquement (cp1252).
"""

import json
import math
import sys
import unicodedata

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp

# ----------------------------------------------------------------------------
# Parametres
# ----------------------------------------------------------------------------
FENETRE_DEBUT = "2026-01-27 00:00:00"
FENETRE_FIN = "2026-01-30 00:00:00"
HEURES_QUART = 12
K_PLUS_PROCHES = 10

V_KMH = 20.0          # km/h en tempete (calibre rejeu v3)
TARIF_H = 125.0       # $/h (DTNI-11B, 100-160 $/h)
VOL_CAMION = 40.2     # m3/camion (moyenne observee)
ROAD_FACTOR = 1.35    # haversine x 1.35 (proxy OSRM)

H_UNIFORM = 0.0       # R1 : manutention identique partout ($/m3), constante
DEBIT_M3H = {"Chute_Egout": 800.0, "Entassement": 2300.0, "Carriere": 2600.0}
COUT_FIXE_QUART = {"Chute_Egout": 300.0, "Entassement": 1500.0, "Carriere": 2500.0}

SENS_F = [1, 10, 30, 100]     # R2 : echelle sur les coûts fixes
BASE_CAP = 2.0                # cas de base (choix revue 2026-12-09 : cap x2, observé alors faisable)
SENS_CAP = [2, 4, 8]          # R4 : echelle sur les capacités de débit

CLASSE_A = {"AUT", "N-AUT"}
CLASSE_T = {"BARCODE", "ID"}

TIME_LIMIT_S = 60.0
MIP_GAP = 0.01

import os
REPO = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(REPO, "donnees")


def norm(s):
    if not isinstance(s, str):
        return s
    return "".join(c for c in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(c)).casefold()


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def centroide_plus_grand_polygone(features):
    out = {}
    for f in features:
        nom = f["properties"].get("NomSecteur")
        if not nom:
            continue
        geom = f["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        best, best_area = None, -1.0
        for poly in polys:
            ring = poly[0]
            area = 0.0
            for i in range(len(ring) - 1):
                area += ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1]
            area = abs(area) / 2.0
            if area > best_area:
                best_area, best = area, ring
        if best and nom not in out:
            out[nom] = (sum(p[1] for p in best) / len(best),
                        sum(p[0] for p in best) / len(best))
    return out


def charger_donnees():
    sites = json.load(open(f"{REPO}/decharges_montreal_2025-2026.json", encoding="utf-8"))["sites"]
    gj = json.load(open(f"{ART}/secteurs_deneigement_2025-2026.geojson", encoding="utf-8"))
    centroids = centroide_plus_grand_polygone(gj["features"])
    sec_json = json.load(open(f"{REPO}/secteurs_montreal_2025-2026.json", encoding="utf-8"))["secteurs"]
    for k, v in sec_json.items():
        centroids.setdefault(k, (v["lat"], v["lon"]))

    df = pd.read_csv(f"{ART}/transactions_deneigement_2025-2026.csv", encoding="utf-8")
    df["DateChargement"] = pd.to_datetime(df["DateChargement"], format="mixed")
    df = df.dropna(subset=["NomSecteur"])
    w = df[(df["DateChargement"] >= FENETRE_DEBUT) & (df["DateChargement"] < FENETRE_FIN)].copy()
    w["quart"] = ((w["DateChargement"] - pd.Timestamp(FENETRE_DEBUT)).dt.total_seconds()
                  // (HEURES_QUART * 3600)).astype(int)
    w["classe"] = np.where(w["TypeTransaction"].isin(CLASSE_A), "A", "T")
    return sites, centroids, w, len(df)


def construire_instance(sites, centroids, w):
    jnoms = [s["nom"] for s in sites]
    jnorm = {norm(n): i for i, n in enumerate(jnoms)}
    jtype = {s["nom"]: s["type"] for s in sites}
    jlat = {s["nom"]: s["lat"] for s in sites}
    jlon = {s["nom"]: s["lon"] for s in sites}
    J = list(range(len(sites)))
    Q = int((pd.Timestamp(FENETRE_FIN) - pd.Timestamp(FENETRE_DEBUT)).total_seconds()
            // (HEURES_QUART * 3600))

    secteurs = sorted(s for s in w["NomSecteur"].unique() if s in centroids)
    s_idx = {s: i for i, s in enumerate(secteurs)}
    nS = len(secteurs)

    dem = w.groupby(["NomSecteur", "classe", "quart"])["volume"].sum()
    d = np.zeros((nS, 2, Q))
    cls_idx = {"A": 0, "T": 1}
    for (nom, cls, q), vol in dem.items():
        if nom in s_idx:
            d[s_idx[nom], cls_idx[cls], int(q)] = vol

    dist = np.zeros((nS, len(J)))
    cout = np.zeros((nS, len(J)))   # $/m3, transport seul (aller-retour)
    for si, s in enumerate(secteurs):
        lat, lon = centroids[s]
        for j in J:
            km = haversine_km(lat, lon, jlat[jnoms[j]], jlon[jnoms[j]]) * ROAD_FACTOR
            dist[si, j] = km
            cout[si, j] = (2.0 * km / V_KMH) * TARIF_H / VOL_CAMION

    utilises = w.groupby("NomSecteur")["NomDepot"].agg(
        lambda x: {jnorm[norm(n)] for n in x.unique() if norm(n) in jnorm}).to_dict()
    candidats = {}
    for si, s in enumerate(secteurs):
        ordre = sorted(J, key=lambda j: dist[si, j])
        for ci, cls in enumerate(["A", "T"]):
            ok = [j for j in ordre if not (cls == "T" and jtype[jnoms[j]] == "Chute_Egout")]
            cand = ok[:K_PLUS_PROCHES]
            for jj in utilises.get(s, set()):
                if not (cls == "T" and jtype[jnoms[jj]] == "Chute_Egout") and jj not in cand:
                    cand.append(jj)
            candidats[(si, ci)] = cand

    # colonnes par transaction pour la baseline "observe reel"
    w = w.copy()
    w["si"] = w["NomSecteur"].map(s_idx)
    w["ci"] = w["classe"].map(cls_idx)
    w["jd"] = w["NomDepot"].map(lambda n: jnorm.get(norm(n), -1))
    w = w[w["si"].notna() & (w["jd"] >= 0)]
    return dict(jnoms=jnoms, jtype=jtype, J=J, Q=Q, secteurs=secteurs, s_idx=s_idx, nS=nS,
                d=d, dist=dist, cout=cout, candidats=candidats, w=w)


def solve_milp(inst, f_scale=1.0, cap_scale=1.0, h=H_UNIFORM):
    jnoms, jtype, J, Q, nS = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"], inst["nS"]
    d, cout, candidats = inst["d"], inst["cout"], inst["candidats"]
    nJ = len(J)

    f = {j: COUT_FIXE_QUART[jtype[jnoms[j]]] * f_scale for j in J}
    cap = {j: DEBIT_M3H[jtype[jnoms[j]]] * HEURES_QUART * cap_scale for j in J}

    idx_y = {(j, q): j * Q + q for j in J for q in range(Q)}
    n_y = nJ * Q
    x_vars = [(si, ci, j, q)
              for si in range(nS) for ci in range(2)
              for j in candidats[(si, ci)] for q in range(Q)]
    idx_x = {v: n_y + k for k, v in enumerate(x_vars)}
    n_var = n_y + len(x_vars)

    c = np.zeros(n_var)
    for j in J:
        for q in range(Q):
            c[idx_y[(j, q)]] = f[j]
    for (si, ci, j, q) in x_vars:
        c[idx_x[(si, ci, j, q)]] = (cout[si, j] + h) * d[si, ci, q]

    rows, lbs, ubs = [], [], []
    for si in range(nS):
        for ci in range(2):
            for q in range(Q):
                if d[si, ci, q] <= 0:
                    continue
                rows.append({idx_x[(si, ci, j, q)]: 1.0 for j in candidats[(si, ci)]})
                lbs.append(1.0); ubs.append(1.0)
    for (si, ci, j, q) in x_vars:
        rows.append({idx_x[(si, ci, j, q)]: 1.0, idx_y[(j, q)]: -1.0})
        lbs.append(-np.inf); ubs.append(0.0)
    for j in J:
        for q in range(Q):
            row = {idx_y[(j, q)]: -cap[j]}
            for (si, ci, jj, qq) in x_vars:
                if jj == j and qq == q and d[si, ci, q] > 0:
                    row[idx_x[(si, ci, jj, qq)]] = d[si, ci, q]
            if len(row) > 1:
                rows.append(row); lbs.append(-np.inf); ubs.append(0.0)

    indptr = [0]; indices = []; data = []
    for row in rows:
        for k, v in row.items():
            indices.append(k); data.append(v)
        indptr.append(len(indices))
    A = sparse.csr_matrix((data, indices, indptr), shape=(len(rows), n_var))

    res = milp(c, integrality=np.ones(n_var), bounds=Bounds(np.zeros(n_var), np.ones(n_var)),
               constraints=LinearConstraint(A, np.array(lbs), np.array(ubs)),
               options={"time_limit": TIME_LIMIT_S, "mip_rel_gap": MIP_GAP, "disp": False})
    if res.x is None:
        return None
    y_sol = {(j, q): res.x[idx_y[(j, q)]] for j in J for q in range(Q)}
    x_sol = {v: res.x[idx_x[v]] for v in x_vars}
    return res, y_sol, x_sol, f, cap


def baselines(inst):
    """Renvoie (obs_reel, obs_mode, statique) : chacun = dict cost, loads[nJ,Q], ouverts."""
    jnoms, jtype, J, Q, nS = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"], inst["nS"]
    d, cout, dist, candidats, w = inst["d"], inst["cout"], inst["dist"], inst["candidats"], inst["w"]
    nJ = len(J)

    # --- observe reel, par transaction ---
    si = w["si"].to_numpy().astype(int)
    ci = w["ci"].to_numpy().astype(int)
    q = w["quart"].to_numpy().astype(int)
    jd = w["jd"].to_numpy().astype(int)
    vol = w["volume"].to_numpy()
    transp = float(np.sum(cout[si, jd] * vol))
    loads = np.zeros((nJ, Q))
    np.add.at(loads, (jd, q), vol)
    ouverts = {(j, qq) for j, qq in zip(jd, q)}
    f_tot = sum(COUT_FIXE_QUART[jtype[jnoms[j]]] for (j, qq) in ouverts)
    obs_reel = dict(cost=transp + H_UNIFORM * vol.sum() + f_tot, loads=loads,
                    ouverts=ouverts, transp=transp, n=len(w))

    # --- observe mode par (secteur, classe, quart) ---
    obs = {}
    for (sii, cii, qq), grp in w.groupby(["si", "ci", "quart"]):
        sii, cii, qq = int(sii), int(cii), int(qq)
        if d[sii, cii, qq] <= 0:
            continue
        top = grp.groupby("jd")["volume"].sum().idxmax()
        obs[(sii, cii, qq)] = int(top)
    cost, loads = 0.0, np.zeros((nJ, Q))
    for (sii, cii, qq), j in obs.items():
        cost += (cout[sii, j] + H_UNIFORM) * d[sii, cii, qq]
        loads[j, qq] += d[sii, cii, qq]
    ouverts = {(j, qq) for (sii, cii, qq), j in obs.items()}
    for (j, qq) in ouverts:
        cost += COUT_FIXE_QUART[jtype[jnoms[j]]]
    obs_mode = dict(cost=cost, loads=loads, ouverts=ouverts, transp=cost - sum(
        COUT_FIXE_QUART[jtype[jnoms[j]]] for (j, qq) in ouverts))

    # --- statique : plus proche compatible ---
    stat = {}
    for si in range(nS):
        for ci in range(2):
            if d[si, ci].sum() <= 0:
                continue
            j = min(candidats[(si, ci)], key=lambda jj: dist[si, jj])
            for qq in range(Q):
                if d[si, ci, qq] > 0:
                    stat[(si, ci, qq)] = j
    cost, loads = 0.0, np.zeros((nJ, Q))
    for (sii, cii, qq), j in stat.items():
        cost += (cout[sii, j] + H_UNIFORM) * d[sii, cii, qq]
        loads[j, qq] += d[sii, cii, qq]
    ouverts = {(j, qq) for (sii, cii, qq), j in stat.items()}
    for (j, qq) in ouverts:
        cost += COUT_FIXE_QUART[jtype[jnoms[j]]]
    statique = dict(cost=cost, loads=loads, ouverts=ouverts)
    return obs_reel, obs_mode, statique


def faisabilite(nom, bl, inst, cap_scale=1.0):
    jnoms, jtype, J, Q = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"]
    loads = bl["loads"]
    viol = []
    for j in J:
        cap = DEBIT_M3H[jtype[jnoms[j]]] * HEURES_QUART * cap_scale
        for q in range(Q):
            if loads[j, q] > cap + 1e-6:
                viol.append((loads[j, q] / cap, jnoms[j], q, loads[j, q], cap))
    viol.sort(reverse=True)
    print(f"  {nom:22s} : {len(viol)} (site,quart) en sur-debit"
          + (f", pire : {viol[0][1]} q{viol[0][2]} {viol[0][3]:,.0f} m3 vs cap {viol[0][4]:,.0f} ({100*viol[0][0]:.0f} %)" if viol else ""))
    return viol


def main():
    sys.stdout.reconfigure(encoding="ascii", errors="replace")
    sites, centroids, w, n_total = charger_donnees()
    inst = construire_instance(sites, centroids, w)
    jnoms, jtype, J, Q, nS = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"], inst["nS"]
    d, cout, dist = inst["d"], inst["cout"], inst["dist"]
    nJ = len(J)
    print(f"fenetre 72h : {len(w)} transactions (sur {n_total} saison), "
          f"{w['volume'].sum():,.0f} m3, {nS} secteurs, {nJ} sites, {Q} quarts")

    obs_reel, obs_mode, statique = baselines(inst)
    print(f"cout transport observe REEL (par transaction) : {obs_reel['transp']:,.0f} $ "
          f"+ fixes {obs_reel['cost'] - obs_reel['transp']:,.0f} $ = {obs_reel['cost']:,.0f} $")
    print(f"cout observe mode / statique                  : {obs_mode['cost']:,.0f} $ / {statique['cost']:,.0f} $")

    # ---------------------------------------------------------------- R1+R4 : headline
    print()
    print(f"=== R1 : manutention h IDENTIQUE partout (h=0), f x1, cap x{BASE_CAP:g} (CAS DE BASE) ===")
    out = solve_milp(inst, f_scale=1.0, cap_scale=BASE_CAP)
    res, y_sol, x_sol, f, cap = out
    print(f"statut HiGHS: {res.status} {res.message}")
    print(f"optimal (h uniforme) : {res.fun:,.0f} $")
    for nom, bl in [("observe reel", obs_reel), ("observe mode", obs_mode), ("statique", statique)]:
        g = bl["cost"] - res.fun
        print(f"  gain vs {nom:14s}: {g:,.0f} $ ({100*g/bl['cost']:.1f} %)")
    g = obs_reel["cost"] - res.fun
    h_oneway = g / TARIF_H / 2.0
    print(f"  gain transport seul : {h_oneway:,.0f} h one-way = {h_oneway*60/len(w):.2f} min/visite "
          f"(rejeu v3 saison entiere : 1,89 min/visite, 5 784 h, 0,72 M$/hiver)")
    # faisabilite R4
    print(f"  R4 faisabilite debit (cap x{BASE_CAP:g}) :")
    faisabilite("observe reel", obs_reel, inst, BASE_CAP)
    faisabilite("observe mode", obs_mode, inst, BASE_CAP)
    faisabilite("statique", statique, inst, BASE_CAP)
    loads_opt = np.zeros((nJ, Q))
    for (si, ci, j, q), v in x_sol.items():
        if v > 0.5:
            loads_opt[j, q] += d[si, ci, q]
    faisabilite("optimal", dict(loads=loads_opt), inst, BASE_CAP)

    # detail par quart (headline)
    print()
    print(f"sites ouverts par quart (h uniforme, f x1, cap x{BASE_CAP:g}) :")
    for q in range(Q):
        ouverts = [j for j in J if y_sol[(j, q)] > 0.5]
        print(f"  q{q} : demande {d[:,:,q].sum():9,.0f} m3, {len(ouverts)} sites ouverts")
        for j in sorted(ouverts, key=lambda jj: -loads_opt[jj, q]):
            print(f"    {jnoms[j]:32s} {jtype[jnoms[j]]:12s} {loads_opt[j,q]:9,.0f} m3 "
                  f"({100*loads_opt[j,q]/cap[j]:5.1f} % cap)")

    # ---------------------------------------------------------------- R2 : sensibilite f
    print()
    print(f"=== R2 : sensibilite aux couts fixes d'ouverture (h uniforme, cap x{BASE_CAP:g}) ===")
    print(f"{'f x':>5s} {'optimal $':>14s} {'gain vs obs reel $':>18s} {'%':>6s} {'sites ouverts q0..q5':>22s} {'part fixe':>9s}")
    for fs in SENS_F:
        out = solve_milp(inst, f_scale=fs, cap_scale=BASE_CAP)
        res2, y2, x2, f2, cap2 = out
        n_ouv = [sum(1 for j in J if y2[(j, q)] > 0.5) for q in range(Q)]
        part_fixe = sum(f2[j] * y2[(j, q)] for j in J for q in range(Q)) / res2.fun
        g = obs_reel["cost"] - res2.fun if fs == 1 else None
        # baseline obs reel a aussi ses fixes x fs pour etre equitable
        base = obs_reel["transp"] + fs * (obs_reel["cost"] - obs_reel["transp"])
        g = base - res2.fun
        print(f"{fs:5d} {res2.fun:14,.0f} {g:18,.0f} {100*g/base:6.1f} {'/'.join(map(str, n_ouv)):>22s} {100*part_fixe:8.1f}%")

    # ---------------------------------------------------------------- R4 : sensibilite cap
    print()
    print(f"=== R4 : sensibilite aux capacites de debit (h uniforme, f x1, base x{BASE_CAP:g}) ===")
    for cs in SENS_CAP:
        out = solve_milp(inst, f_scale=1.0, cap_scale=cs)
        res3 = out[0]
        g = obs_reel["cost"] - res3.fun
        print(f"cap x{cs} : optimal {res3.fun:,.0f} $, gain vs observe reel {g:,.0f} $ "
              f"({100*g/obs_reel['cost']:.1f} %)")
        if cs == 1:
            pass
    for cs2 in [4, 8]:
        print(f"  faisabilite des baselines si cap x{cs2} :")
        faisabilite("observe reel", obs_reel, inst, cs2)
        faisabilite("statique", statique, inst, cs2)


if __name__ == "__main__":
    main()
