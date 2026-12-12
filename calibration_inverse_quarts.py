#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calibration inverse du MIP par quart (cas de base cap x2, h uniforme = 0).

Objectif : trouver l'echelle des coûts fixes d'ouverture f qui fait reproduire par le
MIP les CHOIX D'OUVERTURE observés (site j utilisé au quart q dans les transactions
reelles), et mesurer :
  - % de (site, quart) où y_model == y_observe        ("reproduit X % des ouvertures")
  - % du volume envoyé au meme depot que la réalité    (affectation)
  - comparaison avec la règle statique "plus proche compatible".

Grille sur f_scale, cap x2 fixé. Prints ASCII (cp1252).
"""

import sys

import numpy as np

from localisation_sites_quarts import (
    charger_donnees, construire_instance, solve_milp, baselines, BASE_CAP, DEBIT_M3H,
)

F_GRID = [0.3, 1, 3, 10, 30, 100]


def main():
    sys.stdout.reconfigure(encoding="ascii", errors="replace")
    sites, centroids, w, n_total = charger_donnees()
    inst = construire_instance(sites, centroids, w)
    obs_reel, obs_mode, statique = baselines(inst)
    jnoms, jtype, J, Q, nS = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"], inst["nS"]
    d, dist, candidats = inst["d"], inst["dist"], inst["candidats"]
    nJ = len(J)

    loads_obs = obs_reel["loads"]
    y_obs = loads_obs > 0
    print(f"cas de base : cap x{BASE_CAP:g}, h uniforme = 0")
    print(f"fenetre 72h : {len(inst['w'])} transactions, {inst['w']['volume'].sum():,.0f} m3")
    print(f"ouvertures OBSERVEES : {int(y_obs.sum())} (site,quart) sur {nJ*Q}, "
          f"par quart : {[int(y_obs[:, q].sum()) for q in range(Q)]}")

    # per-transaction pour la metrique d'affectation
    w2 = inst["w"]
    si = w2["si"].to_numpy().astype(int)
    ci = w2["ci"].to_numpy().astype(int)
    qq = w2["quart"].to_numpy().astype(int)
    jd = w2["jd"].to_numpy().astype(int)
    vol = w2["volume"].to_numpy()
    tot_vol = float(vol.sum())

    # règle statique "plus proche compatible" : % du volume observé qu'elle reproduit
    stat_depot = {}
    for s_ in range(nS):
        for c_ in range(2):
            if d[s_, c_].sum() <= 0:
                continue
            j = min(candidats[(s_, c_)], key=lambda jj: dist[s_, jj])
            for q_ in range(Q):
                if d[s_, c_, q_] > 0:
                    stat_depot[(s_, c_, q_)] = j
    match_stat = sum(vol[k] for k in range(len(w2))
                     if stat_depot.get((si[k], ci[k], qq[k]), -1) == jd[k]) / tot_vol
    print(f"regle statique plus-proche : {100*match_stat:.1f}% du volume observé au meme depot")

    print()
    print(f"{'f x':>6s} {'statut':>6s} {'obj $':>12s} {'% ouv (j,q)':>11s} {'% vol meme depot':>16s} {'ouverts q0..q5':>15s}")
    best = None
    for fs in F_GRID:
        out = solve_milp(inst, f_scale=fs, cap_scale=BASE_CAP)
        if out is None:
            print(f"{fs:6g} {'FAIL':>6s}")
            continue
        res, y_sol, x_sol, f, cap = out
        y_mod = np.array([[y_sol[(j, q)] > 0.5 for q in range(Q)] for j in J])
        agree = float((y_mod == y_obs).mean())
        model_depot = {}
        loads_mod = np.zeros((nJ, Q))
        for (s_, c_, j_, q_), v in x_sol.items():
            if v > 0.5:
                model_depot[(s_, c_, q_)] = j_
                loads_mod[j_, q_] += d[s_, c_, q_]
        match_vol = sum(vol[k] for k in range(len(w2))
                        if model_depot.get((si[k], ci[k], qq[k]), -1) == jd[k]) / tot_vol
        n_ouv = [int(y_mod[:, q].sum()) for q in range(Q)]
        print(f"{fs:6g} {res.status:6d} {res.fun:12,.0f} {100*agree:10.1f}% {100*match_vol:15.1f}% "
              f"{'/'.join(map(str, n_ouv)):>15s}")
        if best is None or agree > best[1]:
            best = (fs, agree, match_vol, res.fun, n_ouv, y_mod, loads_mod)

    fs, agree, match_vol, fun, n_ouv, y_mod, loads_mod = best
    print()
    print(f"MEILLEUR f x {fs:g} (cap x{BASE_CAP:g}) : le modele reproduit "
          f"{100*agree:.1f}% des {nJ*Q} choix d'ouverture (site,quart) observes, "
          f"et {100*match_vol:.1f}% du volume est envoyé au meme depot que la realite")
    print(f"objectif à ce f : {fun:,.0f} $ ; ouverts par quart : {n_ouv}")
    print("detail base f x1 cap x2 (sites ouverts, volume, % cap) :")
    out1 = solve_milp(inst, f_scale=1.0, cap_scale=BASE_CAP)
    res1, y1, x1, f1, cap1 = out1
    lm = np.zeros((nJ, Q))
    for (s_, c_, j_, q_), v in x1.items():
        if v > 0.5:
            lm[j_, q_] += d[s_, c_, q_]
    for q in range(Q):
        ouv = [j for j in J if y1[(j, q)] > 0.5]
        print(f"  q{q} : demande {d[:,:,q].sum():9,.0f} m3, {len(ouv)} sites ouverts")
        for j in sorted(ouv, key=lambda jj: -lm[jj, q]):
            print(f"    {jnoms[j]:32s} {jtype[jnoms[j]]:12s} {lm[j,q]:9,.0f} m3 "
                  f"({100*lm[j,q]/cap1[j]:5.1f} % cap)")


if __name__ == "__main__":
    main()
