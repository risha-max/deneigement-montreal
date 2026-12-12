#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Calibration inverse sur fenetre CALME (petite neige) + comparaison aux regles simples.

Pourquoi : la tempete record (27-29 jan) ouvre presque tous les sites -> elle ne peut
pas reveler les coûts fixes. La logique "fermer un site peu utilise" se voit les jours
de petite neige. Fenetre calme retenue : 2026-02-13 -> 2026-02-16 (72 h, ~20 900 m3,
55x moins que la tempete).

Metriques, par fenetre (storm + calme) :
  - % (site,quart) reproduit (accord global)
  - % de FERMETURES observees que le modele detecte (closure recall) <- la metrique
    interessante : trouver les sites fermes
  - % d'ouvertures reproduites
  - % du volume au meme depot
  - regles simples de reference : "tout ouvrir" et "tout ouvrir sauf q0"

Grille f x [0.3..100], cas de base cap x2, h uniforme = 0. Prints ASCII (cp1252).
"""

import sys

import numpy as np

import localisation_sites_quarts as L

STORM = ("2026-01-27 00:00:00", "2026-01-30 00:00:00")
CALM = ("2026-03-03 00:00:00", "2026-03-06 00:00:00")
F_GRID = [0.3, 1, 3, 10, 30, 100]
BASE_CAP = 2.0


def regles_simples(y_obs, Q):
    nJ = y_obs.shape[0]
    tout_ouvrir = np.ones_like(y_obs)
    sauf_q0 = np.ones_like(y_obs)
    sauf_q0[:, 0] = False
    tout_fermer = np.zeros_like(y_obs)
    out = {}
    for nom, y in [("tout ouvrir", tout_ouvrir), ("tout ouvrir sauf q0", sauf_q0),
                   ("tout fermer", tout_fermer)]:
        acc = (y == y_obs).mean()
        rec_f = ((~y) & (~y_obs)).sum() / max((~y_obs).sum(), 1)
        rec_o = (y & y_obs).sum() / max(y_obs.sum(), 1)
        out[nom] = (100 * acc, 100 * rec_f, 100 * rec_o, 50 * (rec_f + rec_o))
    return out


def metriques(y_obs, y_mod):
    acc = (y_mod == y_obs).mean()
    rec_f = ((~y_mod) & (~y_obs)).sum() / max((~y_obs).sum(), 1)
    rec_o = (y_mod & y_obs).sum() / max(y_obs.sum(), 1)
    return 100 * acc, 100 * rec_f, 100 * rec_o


def run_fenetre(nom, debut, fin, grid):
    L.FENETRE_DEBUT = debut
    L.FENETRE_FIN = fin
    sites, centroids, w, n_total = L.charger_donnees()
    inst = L.construire_instance(sites, centroids, w)
    obs_reel, obs_mode, statique = L.baselines(inst)
    jnoms, jtype, J, Q, nS = inst["jnoms"], inst["jtype"], inst["J"], inst["Q"], inst["nS"]
    d, dist, candidats = inst["d"], inst["dist"], inst["candidats"]
    nJ = len(J)
    y_obs = obs_reel["loads"] > 0
    print(f"=== fenetre {nom} : {debut} -> {fin} ===")
    print(f"  {len(w)} transactions, {w['volume'].sum():,.0f} m3, {nS} secteurs")
    print(f"  ouvertures observees : {int(y_obs.sum())}/{nJ*Q} (site,quart), "
          f"fermetures : {int((~y_obs).sum())}, par quart ouverts : {[int(y_obs[:, q].sum()) for q in range(Q)]}")
    for rn, (acc, rf, ro, bal) in regles_simples(y_obs, Q).items():
        print(f"  regle simple '{rn:20s}' : accord {acc:5.1f} %, fermetures {rf:5.1f} %, "
              f"ouvertures {ro:5.1f} %, score balance {(rf+ro)/2:5.1f} %")

    w2 = inst["w"]
    si = w2["si"].to_numpy().astype(int)
    ci = w2["ci"].to_numpy().astype(int)
    qq = w2["quart"].to_numpy().astype(int)
    jd = w2["jd"].to_numpy().astype(int)
    vol = w2["volume"].to_numpy()
    tot_vol = float(vol.sum())

    print(f"  {'f x':>5s} {'obj $':>11s} {'accord %':>8s} {'fermet. %':>9s} {'ouv. %':>7s} {'balance %':>9s} {'vol meme depot %':>16s} {'ouverts q0..':>12s}")
    best = None
    for fs in grid:
        out = L.solve_milp(inst, f_scale=fs, cap_scale=BASE_CAP)
        if out is None:
            print(f"  {fs:5g} FAIL")
            continue
        res, y_sol, x_sol, f, cap = out
        y_mod = np.array([[y_sol[(j, q)] > 0.5 for q in range(Q)] for j in J])
        acc, rf, ro = metriques(y_obs, y_mod)
        model_depot = {}
        for (s_, c_, j_, q_), v in x_sol.items():
            if v > 0.5:
                model_depot[(s_, c_, q_)] = j_
        mv = (100 * sum(vol[k] for k in range(len(w2))
                       if model_depot.get((si[k], ci[k], qq[k]), -1) == jd[k]) / tot_vol) if tot_vol > 0 else 0.0
        n_ouv = [int(y_mod[:, q].sum()) for q in range(Q)]
        print(f"  {fs:5g} {res.fun:11,.0f} {acc:8.1f} {rf:9.1f} {ro:7.1f} {(rf+ro)/2:9.1f} {mv:16.1f} {'/'.join(map(str, n_ouv)):>12s}")
        if best is None or rf > best[1]:
            best = (fs, rf, acc, ro, mv, res.fun, n_ouv)
    if best:
        print(f"  MEILLEUR (fermetures) f x {best[0]:g} : {best[1]:.1f} % des fermetures observees "
              f"detectees, accord global {best[2]:.1f} %, ouvertures {best[3]:.1f} %, "
              f"volume meme depot {best[4]:.1f} %, obj {best[5]:,.0f} $, ouverts {best[6]}")
    print()


def main():
    sys.stdout.reconfigure(encoding="ascii", errors="replace")
    run_fenetre("CALME (3-5 mars 2026)", *CALM, grid=F_GRID)


if __name__ == "__main__":
    main()
