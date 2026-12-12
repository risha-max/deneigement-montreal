# rejeu_contrefactuel.py  (v3, apres 3e revue critique interne 2026-12-04)
#
# Rejeu des arrivees REELLES (saison 2025-26, 183 426 transactions, Ville de Montreal, CC-BY).
# Trois politiques rejouees sur les memes arrivees:
#   'obs'     = affectation reelle observee
#   'nearest' = STATIQUE: dépôt autorisé le plus proche du centroïde du secteur (pas de file)
#   'dyn'     = argmin [trajet + file + service] parmi les dépôts autorisés ouverts
#
# Corrections v3 (revue 3):
#   - dépôts autorisés = dépôts utilisés >= 5 % du secteur (exclut les usages uniques/urgence)
#   - décomposition du gain: part statique (obs -> nearest) vs part temps réel (nearest -> dyn)
#   - biais centroïde: gain analysé par taille (aire) de secteur
#   - positions secteurs = centroïdes réels des polygones GeoJSON; aires = shoelace du polygone
# Prints en ASCII.

import csv
import heapq
import json
import math
import random
import unicodedata
from collections import defaultdict, Counter
from datetime import datetime

random.seed(3)

CSV = 'donnees/transactions_deneigement_2025-2026.csv'
GEO = 'donnees/secteurs_deneigement_2025-2026.geojson'
SITES = 'decharges_montreal_2025-2026.json'
KAPPA = 1.35
MU = 10.0
SERVICE = 1.0 / MU
RATE = 125.0
BAYS_TOTAL = 90
VITESSE = 20.0   # calibre v2: reproduit p50 15 / p90 30 vs reel 14 / 28


def fold(s):
    return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode()


def hav(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


# --- sites ---
data = json.load(open(SITES, encoding='utf-8'))
site_pos = {fold(s['nom']): (s['lat'], s['lon']) for s in data['sites']}
site_cap = {fold(s['nom']): (s['cap_m3'] if s['type'] != 'Chute_Egout' else 1e9) for s in data['sites']}
lat0 = sum(p[0] for p in site_pos.values()) / len(site_pos)
lon0 = sum(p[1] for p in site_pos.values()) / len(site_pos)
site_pos['Lab-01'] = (lat0, lon0)
site_cap['Lab-01'] = 200000.0

# --- secteurs: centroïde + aire du plus grand polygone ---
gj = json.load(open(GEO, encoding='utf-8'))
sec_pos = {}
sec_area = {}
for f in gj['features']:
    nom = f['properties'].get('NomSecteur')
    geom = f['geometry']
    polys = geom['coordinates'] if geom['type'] == 'MultiPolygon' else [geom['coordinates']]
    best, ba = None, -1.0
    for poly in polys:
        ring = poly[0]
        a = abs(sum(ring[i][0] * ring[i + 1][1] - ring[i + 1][0] * ring[i][1] for i in range(len(ring) - 1))) / 2
        if a > ba:
            ba, best = a, ring
    a = 0.0; cx = 0.0; cy = 0.0
    for i in range(len(best) - 1):
        x0, y0 = best[i]
        x1, y1 = best[i + 1]
        cr = x0 * y1 - x1 * y0
        a += cr; cx += (x0 + x1) * cr; cy += (y0 + y1) * cr
    a *= 0.5
    lon, lat = (cx / (6 * a), cy / (6 * a)) if abs(a) > 1e-12 else (sum(p[0] for p in best) / len(best), sum(p[1] for p in best) / len(best))
    sec_pos[nom] = (lat, lon)
    sec_area[nom] = abs(a) * 110.57 * 111.32 * math.cos(math.radians(lat))  # km2

# --- transactions ---
rows = []
hour_depot = defaultdict(Counter)
sec_depot = defaultdict(Counter)
with open(CSV, encoding='utf-8-sig', newline='') as f:
    for r in csv.DictReader(f):
        try:
            t0 = datetime.fromisoformat(r['DateChargement'])
            t1 = datetime.fromisoformat(r['DateDechargement'])
        except Exception:
            continue
        leg = (t1 - t0).total_seconds() / 60.0
        if leg < 0 or leg > 7 * 24 * 60:
            continue
        dep = fold(r['NomDepot'])
        sec = r['NomSecteur'] or '?'
        rows.append([t0, sec, dep, float(r['volume'] or 0), leg])
        hour_depot[t1.strftime('%Y-%m-%dT%H')][dep] += 1
        sec_depot[sec][dep] += 1
rows.sort(key=lambda x: x[0])
for i, r in enumerate(rows):
    r.append(i)  # index
print('transactions: %d | secteurs: %d' % (len(rows), len(sec_pos)))

for sec, dd in sec_depot.items():
    if sec not in sec_pos:
        tot = sum(dd.values())
        sec_pos[sec] = (sum(site_pos[d][0] * c for d, c in dd.items()) / tot,
                        sum(site_pos[d][1] * c for d, c in dd.items()) / tot)
        sec_area[sec] = 1.0

# dépôts autorisés = part >= 5 % du secteur (revue 3)
allowed = {}
for sec, dd in sec_depot.items():
    tot = sum(dd.values())
    allowed[sec] = {d for d, c in dd.items() if c / tot >= 0.05}

peak_hour = max(hour_depot.items(), key=lambda kv: sum(kv[1].values()))[0]
tot_peak = sum(hour_depot[peak_hour].values())
bays = {d: max(1, round(BAYS_TOTAL * hour_depot[peak_hour].get(d, 0) / tot_peak)) for d in site_pos}
print('pic global %s: %d/h | capacite sim: %.0f/h | vitesse: %.0f km/h' % (peak_hour, tot_peak, sum(bays.values()) * MU, VITESSE))


def travel(sec, dep):
    return KAPPA * hav(*sec_pos[sec], *site_pos[dep]) / VITESSE


def replay(policy, rows):
    random.seed(3)
    state = {d: {'v': 0.0, 'file': [], 'occupe': 0} for d in site_pos}
    ev = []
    seq = 0

    def push(t, kind, payload):
        nonlocal seq
        seq += 1
        heapq.heappush(ev, (t, seq, kind, payload))

    for r in rows:
        push(r[0].timestamp(), 'arr', r)

    out = {}   # idx -> (leg_sim, wait, depot_choisi)
    while ev:
        t, _, kind, r = heapq.heappop(ev)
        if kind == 'arr':
            _, sec, dep_obs, vol, _, idx = r
            cands = allowed.get(sec, {dep_obs})
            if policy == 'obs':
                d = dep_obs
                if state[d]['v'] + vol > site_cap[d]:
                    d = min((x for x in cands if state[x]['v'] + vol <= site_cap[x]),
                            key=lambda x: travel(sec, x), default=None)
                    if d is None:
                        continue
            else:
                best, bc = None, float('inf')
                for d in cands:
                    if state[d]['v'] + vol > site_cap[d]:
                        continue
                    tr = travel(sec, d)
                    if policy == 'nearest':
                        c = tr
                    else:
                        n = state[d]['occupe'] + len(state[d]['file'])
                        w = 0.0 if n < bays[d] else (n - bays[d] + 1) / (bays[d] * MU)
                        c = tr + w + SERVICE
                    if c < bc:
                        best, bc = d, c
                d = best
                if d is None:
                    continue
            push(t + travel(sec, d), 'depot', (r, d, t))
        elif kind == 'depot':
            r, d, t0 = r
            _, sec, dep_obs, vol, _, idx = r
            st = state[d]
            if st['occupe'] < bays[d]:
                st['occupe'] += 1
                push(t + random.expovariate(MU), 'fin', (d, vol, t0, t, idx, 0.0))
            else:
                st['file'].append((vol, t0, t, idx))
        elif kind == 'fin':
            d, vol, t0, t_arr, idx, w0 = r
            st = state[d]
            st['v'] += vol
            st['occupe'] -= 1
            out[idx] = ((t - t0) * 60.0, w0, d)
            if st['file']:
                vol2, t02, t_arr2, idx2 = st['file'].pop(0)
                st['occupe'] += 1
                push(t + random.expovariate(MU), 'fin', (d, vol2, t02, t_arr2, idx2, (t - t_arr2) * 60.0))
    return out


def pct(a, p):
    a = sorted(a)
    return a[min(len(a) - 1, int(len(a) * p))]


real_legs = [r[4] for r in rows]
print('reel: leg moy %.1f p50 %.0f p90 %.0f' % (sum(real_legs) / len(real_legs), pct(real_legs, .5), pct(real_legs, .9)))

print('replay obs...')
obs = replay('obs', rows)
print('replay nearest (statique)...')
nea = replay('nearest', rows)
print('replay dyn...')
dyn = replay('dyn', rows)


def summ(res):
    legs = [v[0] for v in res.values()]
    waits = [v[1] for v in res.values()]
    return sum(legs) / len(legs), pct(legs, .5), pct(legs, .9), sum(waits) / 60.0


mo, p50o, p90o, wo = summ(obs)
mn, p50n, p90n, wn = summ(nea)
md, p50d, p90d, wd = summ(dyn)
print()
print('=== VALIDATION + 3 politiques (saison entiere) ===')
print('reel      : leg moy %.1f p50 %.0f p90 %.0f' % (sum(real_legs) / len(real_legs), pct(real_legs, .5), pct(real_legs, .9)))
print('sim obs   : leg moy %.1f p50 %.0f p90 %.0f | file %.0f h' % (mo, p50o, p90o, wo))
print('sim nearest: leg moy %.1f p50 %.0f p90 %.0f | file %.0f h' % (mn, p50n, p90n, wn))
print('sim dyn   : leg moy %.1f p50 %.0f p90 %.0f | file %.0f h' % (md, p50d, p90d, wd))

n = len(rows)
g_static = (mo - mn) * n / 60.0
g_dyn = (mn - md) * n / 60.0
g_tot = (mo - md) * n / 60.0
print()
print('=== DECOMPOSITION DU GAIN ===')
print('statique (obs -> nearest, regle fixe): %.2f min/visite = %.0f h = %.3f M$/hiver' % (mo - mn, g_static, g_static * RATE / 1e6))
print('temps reel (nearest -> dyn)          : %.2f min/visite = %.0f h = %.3f M$/hiver' % (mn - md, g_dyn, g_dyn * RATE / 1e6))
print('total (obs -> dyn)                   : %.2f min/visite = %.0f h = %.3f M$/hiver' % (mo - md, g_tot, g_tot * RATE / 1e6))
print('file seule: obs %.0f h -> dyn %.0f h (%.0f h)' % (wo, wd, wo - wd))

# biais centroïde: gain dyn (vs obs) par taille de secteur
areas = sorted(sec_area[s] for s in sec_area)
t1 = areas[len(areas) // 3]
t2 = areas[2 * len(areas) // 3]
buckets = {'petit (<%.1f km2)' % t1: [], 'moyen': [], 'grand (>%.1f km2)' % t2: []}
for r in rows:
    idx = r[5]
    a = sec_area.get(r[1], 1.0)
    k = 'petit (<%.1f km2)' % t1 if a < t1 else ('grand (>%.1f km2)' % t2 if a > t2 else 'moyen')
    if idx in obs and idx in dyn:
        buckets[k].append(obs[idx][0] - dyn[idx][0])
print()
print('=== biais centroide: gain dyn vs obs par taille de secteur (min/visite) ===')
for k, v in buckets.items():
    print('  %-22s n=%6d gain=%.2f min/visite' % (k, len(v), sum(v) / len(v) if v else 0))
