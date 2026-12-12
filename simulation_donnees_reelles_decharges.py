# simulation_donnees_reelles_decharges.py
# Simulation d'une mega-tempete a Montreal sur DONNEES REELLES:
#  - 25 vrais sites d'elimination de la neige (positions, types, capacites, volumes)
#    -> decharges_montreal_2025-2026.json (donnees ouvertes Ville de Montreal, CC-BY Quebec)
#  - profil de tempete calibre sur le 2026-01-28 (jour record: 14 407 dechargements,
#    pic ~853 dechargements/h) via le dataset transactions (183 510 transactions 2025-26)
#  - 118 secteurs de deneigement -> points de chargement repartis sur l'ile
#  - volume par camion: 30-58 m3 (distribution observee dans les transactions)
# Politiques comparees:
#  - 'reelle'  : chaque secteur va a sa decharge la plus proche (pratique observee:
#                les gros sites centraux servent des dizaines de secteurs)
#  - 'dyn'     : argmin_j [trajet + attente file M/M/c + deversement] parmi sites ouverts
# Prints en ASCII (console Windows cp1252).

import heapq
import json
import math
import random

random.seed(11)

DATA = 'decharges_montreal_2025-2026.json'

DUREE = 36.0          # h de tempete simulee
ARRIVALS_1 = 600.0    # chargements/h pendant les 24 premieres heures (jour record reel: ~600/h en moyenne)
ARRIVALS_2 = 250.0    # puis 12 h de descente
N_CAMIONS = 1300      # flotte deploiement tempete (ordre de grandeur reel)
CHARGE_MOY = 0.25     # h de chargement
VITESSE = 25.0        # km/h en tempete
FACTEUR_ROUTE = 1.35  # detour routier vs a vol d'oiseau
BAYS_TOTAL = 90       # postes de deversement totaux (~900/h, >= pic reel 853/h)
MU = 10.0             # deversements/h par poste
SERVICE_MOY = 1.0 / MU


def load_sites():
    with open(DATA, encoding='utf-8') as f:
        d = json.load(f)
    lat0 = sum(s['lat'] for s in d['sites']) / len(d['sites'])
    lon0 = sum(s['lon'] for s in d['sites']) / len(d['sites'])
    sites = []
    vol_tot = sum(max(s['vol_m3'], 1.0) for s in d['sites'])
    for s in d['sites']:
        x = (s['lon'] - lon0) * 111.32 * math.cos(math.radians(lat0))
        y = (s['lat'] - lat0) * 110.57
        share = max(s['vol_m3'], 1.0) / vol_tot
        c = max(1, round(BAYS_TOTAL * share))
        if s['type'] == 'Chute_Egout':
            vmax, rho = 1e9, max(1000.0, s['vol_m3'] / 24.0)
        else:
            vmax = max(s['cap_m3'], 100000.0)
            rho = 0.0
        sites.append({
            'nom': s['nom'], 'typ': s['type'], 'x': x, 'y': y, 'c': c,
            'vmax': vmax, 'rho': rho, 'v': 0.5 * s['vol_m3'] if rho == 0 else 0.0,
            'file': [], 'occupe': 0, 'n': 0, 'att_tot': 0.0, 'att_max': 0.0,
            'refus': 0, 'fermee': False
        })
    return sites, (lat0, lon0)


def load_secteurs(lat0, lon0):
    # 118 points de chargement sur une grille legerement perturbee couvrant l'ile
    pts = []
    lats = [s for s in json.load(open(DATA, encoding='utf-8'))['sites']]
    lat_min = min(s['lat'] for s in lats) - 0.01
    lat_max = max(s['lat'] for s in lats) + 0.01
    lon_min = min(s['lon'] for s in lats) - 0.02
    lon_max = max(s['lon'] for s in lats) + 0.02
    n = 118
    cols = 12
    for i in range(n):
        r, c = divmod(i, cols)
        rows = math.ceil(n / cols)
        lat = lat_min + (lat_max - lat_min) * (r + random.uniform(0.15, 0.85)) / rows
        lon = lon_min + (lon_max - lon_min) * (c + random.uniform(0.15, 0.85)) / cols
        x = (lon - lon0) * 111.32 * math.cos(math.radians(lat0))
        y = (lat - lat0) * 110.57
        pts.append((x, y))
    return pts


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def run(policy):
    random.seed(11)
    sites, (lat0, lon0) = load_sites()
    secteurs = load_secteurs(lat0, lon0)
    for s in sites:
        s['pos'] = (s['x'], s['y'])
    pref = {p: sorted(sites, key=lambda s: dist(p, s['pos'])) for p in secteurs}

    def pleine(s):
        return s['v'] + 40.0 > s['vmax']  # 40 m3 ~ chargement moyen

    def attente(s, n=None):
        if n is None:
            n = s['occupe'] + len(s['file'])
        return 0.0 if n < s['c'] else (n - s['c'] + 1) / (s['c'] * MU)

    def choisir(pos, t):
        if policy == 'dyn':
            best, bc = None, float('inf')
            for s in sites:
                if pleine(s):
                    continue
                cout = dist(pos, s['pos']) * FACTEUR_ROUTE / VITESSE + attente(s) + SERVICE_MOY
                if cout < bc:
                    best, bc = s, cout
            return best
        else:
            for s in pref[pos]:
                if not pleine(s):
                    return s
            return None

    ev = []
    seq = 0

    def push(t, kind, p):
        nonlocal seq
        seq += 1
        heapq.heappush(ev, (t, seq, kind, p))

    # generer les arrivees de neige (chargements) selon le profil de tempete
    t = 0.0
    jobs = 0
    while t < DUREE:
        rate = ARRIVALS_1 if t < 24.0 else ARRIVALS_2
        dt = random.expovariate(rate)
        t += dt
        if t < DUREE:
            push(t, 'job', {'secteur': random.choice(secteurs), 'vol': random.uniform(30, 58),
                            't_job': t, 'camion': None})
            jobs += 1
    for s in sites:
        if s['rho'] > 0:
            push(0.1, 'fonte', s)
    push(DUREE + 5, 'fin', None)

    libres = list(range(N_CAMIONS))
    heapq.heapify(libres)
    en_attente = []
    stats = {'cycles': 0, 'leg_tot': 0.0, 'att_decharge': 0.0, 'reroutes': 0,
             'bloque_origine': 0, 'attente_origine': 0.0}

    while ev:
        t, _, kind, p = heapq.heappop(ev)
        if kind == 'fin':
            break
        if kind == 'job':
            if libres:
                p['camion'] = heapq.heappop(libres)
                push(t + random.expovariate(1 / CHARGE_MOY), 'fin_charge', p)
            else:
                en_attente.append(p)
        elif kind == 'fonte':
            p['v'] = max(0.0, p['v'] - p['rho'] * 0.1)
            push(t + 0.1, 'fonte', p)
        elif kind == 'fin_charge':
            j = p
            s = choisir(j['secteur'], t)
            if s is None:
                stats['reroutes'] += 1
                push(t + 0.2, 'fin_charge', j)
                continue
            j['depot'] = s
            j['t_charge'] = t
            push(t + dist(j['secteur'], s['pos']) * FACTEUR_ROUTE / VITESSE, 'arrivee', j)
        elif kind == 'arrivee':
            j, s = p, p['depot']
            if pleine(s):
                s['refus'] += 1
                stats['reroutes'] += 1
                s = choisir(j['secteur'], t)
                if s is None:
                    push(t + 0.2, 'fin_charge', j)
                    continue
                j['depot'] = s
                push(t + dist(j['secteur'], s['pos']) * FACTEUR_ROUTE / VITESSE, 'arrivee', j)
                continue
            s['n'] += 1
            if s['occupe'] < s['c']:
                s['occupe'] += 1
                w = t - j.get('t_arrivee', t)
                push(t + random.expovariate(MU), 'fin_deversement', j)
            else:
                s['file'].append(j)
            j['t_arrivee'] = t
        elif kind == 'fin_deversement':
            j = p
            s = j['depot']
            s['v'] += j['vol']
            s['occupe'] -= 1
            stats['cycles'] += 1
            stats['leg_tot'] += t - j['t_charge']
            if s['file']:
                j2 = s['file'].pop(0)
                s['occupe'] += 1
                w = t - j2['t_arrivee']
                s['att_tot'] += w
                s['att_max'] = max(s['att_max'], w)
                stats['att_decharge'] += w
                j2['depot'] = s
                push(t + random.expovariate(MU), 'fin_deversement', j2)
            if pleine(s) and not s['fermee']:
                s['fermee'] = True
            push(t + dist(j['secteur'], s['pos']) * FACTEUR_ROUTE / VITESSE, 'retour', j['camion'])
        elif kind == 'retour':
            heapq.heappush(libres, p)
            if en_attente:
                j = en_attente.pop(0)
                stats['bloque_origine'] += 1
                stats['attente_origine'] += t - j['t_job']
                j['camion'] = heapq.heappop(libres)
                push(t + random.expovariate(1 / CHARGE_MOY), 'fin_charge', j)

    return sites, stats, jobs


def rapport(policy, sites, stats, jobs):
    print('=== Politique %s | %d chargements simules ===' % ('DYNAMIQUE' if policy == 'dyn' else 'STATIQUE (plus proche, pratique observee)', jobs))
    print('%-32s %-12s %5s %6s %8s %8s %9s %6s' % ('site', 'type', 'bays', 'visites', 'attente', 'att_max', 'remplissage', 'refus'))
    for s in sorted(sites, key=lambda s: -s['n'])[:15]:
        am = 60 * s['att_tot'] / max(1, s['n'] - s['occupe'] - len(s['file']))
        fill = 100.0 * s['v'] / s['vmax'] if s['vmax'] < 1e8 else 0.0
        print('%-32s %-12s %5d %6d %7.1fmn %7.1fmn %8.0f%% %6d%s'
              % (s['nom'][:32], s['typ'], s['c'], s['n'], am, 60 * s['att_max'], fill, s['refus'], ' FERME' if s['fermee'] else ''))
    leg = 60 * stats['leg_tot'] / max(1, stats['cycles'])
    att = 60 * stats['att_decharge'] / max(1, stats['cycles'])
    print('cycles: %d | leg chargement->deversement: %.1f mn | attente a la decharge: %.1f mn | reroutes: %d | camions bloques a l origine: %d (attente %.1f h cumul)'
          % (stats['cycles'], leg, att, stats['reroutes'], stats['bloque_origine'], stats['attente_origine']))
    print()
    return leg, att


print('Donnees reelles: 25 sites (donnees ouvertes Ville de Montreal 2025-26), 118 secteurs,')
print('jour record 2026-01-28: 14 407 dechargements, pic ~853/h, volume/camion 30-58 m3 (transactions).')
print('Tempete simulee: 36 h, 600 chargements/h (24 h) puis 250/h (12 h), flotte 1300 camions.')
print('Capacite de deversement totale ~%d/h (>= pic reel 853/h; le scenario statique reste un homme de paille, voir md section 6).' % (BAYS_TOTAL * MU))
print()

s1, st1, j1 = run('sta')
s2, st2, j2 = run('dyn')
l1, a1 = rapport('sta', s1, st1, j1)
l2, a2 = rapport('dyn', s2, st2, j2)

print('=== Comparaison sur la mega-tempete ===')
print('leg chargement->deversement: statique %.1f mn -> dynamique %.1f mn (%.0f%%)' % (l1, l2, 100 * (l1 - l2) / l1))
print('attente a la decharge       : statique %.1f mn -> dynamique %.1f mn (%.0f%%)' % (a1, a2, 100 * (a1 - a2) / a1))
