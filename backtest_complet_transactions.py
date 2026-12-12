# backtest_complet_transactions.py
# Backtest COMPLET sur les 183 510 transactions reelles de transport de neige,
# Ville de Montreal, saison 2025-2026 (donnees ouvertes CC-BY Quebec).
#
# Methode:
#   leg        = DateDechargement - DateChargement (trajet + file a la decharge + deversement)
#   baseline   = leg MIN observe par paire (NomSecteur, NomDepot) sur toute la saison
#                (~ trajet + deversement, sans file, pris un jour calme)
#   file       = max(0, leg - baseline)   [minutes de file estimees par transaction]
#
# Le total d'heures de file x taux horaire (guide DTNI-11B de la Ville, camion equipe
# ~100-160 $/h) = borne superieure du cout recuperable par un dispatch dynamique.
#
# Donnees: donnees/transactions_deneigement_2025-2026.csv
# (a telecharger depuis donnees.montreal.ca, voir README)
# Prints en ASCII (console Windows cp1252).

import csv
import sys
from collections import defaultdict
from datetime import datetime

PATH = sys.argv[1] if len(sys.argv) > 1 else 'donnees/transactions_deneigement_2025-2026.csv'


def parse(t):
    return datetime.fromisoformat(t)


rows = []
with open(PATH, encoding='utf-8-sig', newline='') as f:
    for r in csv.DictReader(f):
        try:
            t0 = parse(r['DateChargement'])
            t1 = parse(r['DateDechargement'])
        except Exception:
            continue
        leg = (t1 - t0).total_seconds() / 60.0
        if leg < 0 or leg > 7 * 24 * 60:   # filtre aberrations
            continue
        rows.append((t1.strftime('%Y-%m-%d'), r['NomSecteur'] or '?', r['NomDepot'],
                     leg, float(r['volume'] or 0)))

print('transactions retenues: %d' % len(rows))

# baseline par paire secteur -> depot
bl = {}
for day, sec, dep, leg, vol in rows:
    k = (sec, dep)
    if k not in bl or leg < bl[k]:
        bl[k] = leg

# file par transaction
per_day = defaultdict(list)
per_depot = defaultdict(list)
per_pair = defaultdict(int)
queues = []
vol_sum = 0.0
for day, sec, dep, leg, vol in rows:
    q = max(0.0, leg - bl[(sec, dep)])
    per_day[day].append((leg, q))
    per_depot[dep].append(q)
    per_pair[(sec, dep)] += 1
    queues.append(q)
    vol_sum += vol

queues.sort()


def pct(a, p):
    return a[min(len(a) - 1, int(len(a) * p))]


n = len(queues)
print('volume total deverse: %.0f m3 | volume moyen/camion: %.1f m3' % (vol_sum, vol_sum / n))
print('file globale: moy %.1f min | p50 %.0f | p90 %.0f | p99 %.0f | max %.0f min'
      % (sum(queues) / n, pct(queues, .5), pct(queues, .9), pct(queues, .99), queues[-1]))
print('part des transactions avec file > 15 min: %.1f%% | > 30 min: %.1f%%'
      % (100 * sum(1 for q in queues if q > 15) / n, 100 * sum(1 for q in queues if q > 30) / n))
tot_h = sum(queues) / 60.0
print('TOTAL heures de file estimees sur la saison: %.0f h' % tot_h)
for rate in (100, 125, 160):
    print('  borne sup cout recuperable a %d $/h: %.2f M$' % (rate, tot_h * rate / 1e6))

print()
print('par jour (n, leg_moy, file_moy, file_p90, file_max, file_tot_h):')
for day in sorted(per_day):
    a = per_day[day]
    qs = sorted(q for _, q in a)
    legs = [l for l, _ in a]
    if len(a) < 50 and sum(q for _, q in a) / 60 < 20:
        continue
    print('  %s n=%5d leg=%5.1f file=%5.1f p90=%4.0f max=%5.0f tot=%6.1f h'
          % (day, len(a), sum(legs) / len(legs), sum(qs) / len(qs), pct(qs, .9), qs[-1], sum(qs) / 60))

print()
print('top 12 sites par heures de file cumulees:')
dep_h = sorted(((sum(v) / 60.0, k, len(v), sorted(v)) for k, v in per_depot.items()), reverse=True)
for h, k, cnt, qs in dep_h[:12]:
    print('  %-32s n=%5d file_tot=%7.1f h moy=%5.1f p90=%4.0f max=%5.0f'
          % (k.encode('ascii', 'replace').decode(), cnt, h, sum(qs) / len(qs), pct(qs, .9), qs[-1]))

print()
sec_per_depot = defaultdict(set)
for (sec, dep) in per_pair:
    sec_per_depot[dep].add(sec)
print('repartition observee (nb secteurs servis par site, top 8):')
for dep, s in sorted(sec_per_depot.items(), key=lambda kv: -len(kv[1]))[:8]:
    print('  %-32s %3d secteurs' % (dep, len(s)))
