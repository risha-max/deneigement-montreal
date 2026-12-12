# modele_markov_decharges_neige.py
# Modele markovien du choix dynamique de la decharge a neige par camion
# pendant une tempete (cas Ville de Montreal).
#
# Hypotheses:
#  - les itineraires de ramassage sont fixes et bien etudies -> hors modele
#  - chaque decharge j a c_j postes de deversement, temps de service ~ Exp(mu_j)
#  - chaque decharge a un volume tampon Vmax_j (m3 de neige non traitee sur place)
#  - type carriere/entassement : rho_j = 0 (la neige ne se vide pas en hiver)
#  - type chute_egout/fondeuse : la neige fond au taux rho_j (m3/h) -> V_j se regenere
#  - decharge "pleine" quand V_j + V_LOAD > Vmax_j : elle refuse les nouveaux camions
#  - etat de la chaine de Markov en temps continu (CTMC) :
#        X(t) = (n_1..n_K, V_1..V_K), n_j = camions a la decharge j (file + postes)
#    transitions :
#        arrivee a j        : taux lambda_j (decision de dispatch)
#        fin deversement a j: taux min(n_j, c_j) * mu_j, et V_j += V_LOAD
#        fonte a j          : derive continue de V_j au taux -rho_j
#  - politique dynamique (MDP myope) : choisir j ouvert minimisant
#        T(x,j) + attente_estimee_j(n_j) + 1/mu_j
#    avec attente M/M/c approximee par max(0, n_j - c_j + 1) / (c_j * mu_j)
#  - politique statique (reference) : chaque secteur va a sa decharge la plus
#    proche, sans tenir compte des files.
#
# Prints en ASCII (console Windows cp1252).

import heapq
import math
import random

random.seed(7)

V_LOAD = 12.0   # m3 de neige par camion
SPEED = 30.0    # km/h pendant la tempete
DUREE = 12.0    # duree simulee de la tempete (h)
N_CAMIONS = 50


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def temps_chargement(t):
    # taux de chargement selon la phase de la tempete (moyenne en h)
    moy = 0.50 if t < 2.0 else (0.25 if t < 8.0 else 0.40)
    return random.expovariate(1.0 / moy)


class Decharge:
    def __init__(self, nom, typ, pos, c, service_moy, vmax, rho=0.0):
        self.nom = nom
        self.typ = typ          # carriere | entassement | chute_egout | fondeuse
        self.pos = pos
        self.c = c              # postes de deversement
        self.service_moy = service_moy
        self.mu = 1.0 / service_moy
        self.vmax = vmax        # m3 de neige non traitee acceptes
        self.rho = rho          # m3/h de fonte (0 = entassement permanent)
        self.v = 0.0            # m3 actuellement sur le site (non fondus)
        self.file = []          # camions en attente (objets camion)
        self.occupe = 0
        self.n_visites = 0
        self.attente_totale = 0.0  # h
        self.attente_max = 0.0
        self.n_refus = 0        # arrivals refusees car pleine
        self.hist = [(0.0, 0)]  # historique (t, n_j) pour info retardee

    def pleine(self):
        return self.v + V_LOAD > self.vmax

    def n_at(self, t):
        # n_j observe a l'instant t (plus recent echantillon <= t)
        h = self.hist
        if t <= h[0][0]:
            return h[0][1]
        lo, hi = 0, len(h) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if h[mid][0] <= t:
                lo = mid
            else:
                hi = mid - 1
        return h[lo][1]

    def attente_estimee(self, n=None):
        if n is None:
            n = self.occupe + len(self.file)
        if n < self.c:
            return 0.0
        return (n - self.c + 1) / (self.c * self.mu)


def erlang_c_attente(lam, mu, c):
    # attente moyenne M/M/c (formule d'Erlang C), en heures
    if lam <= 0 or c * mu <= lam:
        return float('inf')
    a = lam / mu
    som = sum(a ** k / math.factorial(k) for k in range(c))
    p0 = 1.0 / (som + a ** c / (math.factorial(c) * (1 - lam / (c * mu))))
    pc = p0 * a ** c / (math.factorial(c) * (1 - lam / (c * mu)))
    return pc / (c * mu - lam)


SECTEURS = [(2, 3), (8, 15), (15, 5), (5, 12), (17, 17)]  # points de chargement (km)

DECHARGES = [
    Decharge('Carriere Francon', 'carriere', (16, 2), c=3, service_moy=0.10, vmax=2_000_000, rho=0.0),
    Decharge('Carriere Angrignon', 'carriere', (3, 16), c=3, service_moy=0.10, vmax=1_500_000, rho=0.0),
    Decharge('Entassement Nord', 'entassement', (10, 19), c=2, service_moy=0.12, vmax=250_000, rho=0.0),
    Decharge('Entassement Sud', 'entassement', (12, 1), c=2, service_moy=0.12, vmax=250_000, rho=0.0),
    Decharge('Fondeuse Centre', 'fondeuse', (9, 9), c=2, service_moy=0.15, vmax=30_000, rho=900.0),
    Decharge('Chute egout Ouest', 'chute_egout', (1, 8), c=1, service_moy=0.20, vmax=8_000, rho=1_500.0),
]


def choisir_dynamique(pos, decharges, t=0.0, tau=0.0, loss=0.0):
    # tau = delai de l'info (h), loss = proba de perdre le paquet (vue n=0)
    best, best_cout = None, float('inf')
    for d in decharges:
        if d.pleine():
            continue
        n_view = 0 if random.random() < loss else d.n_at(t - tau)
        cout = dist(pos, d.pos) / SPEED + d.attente_estimee(n_view) + d.service_moy
        if cout < best_cout:
            best, best_cout = d, cout
    return best


def choisir_statique(pos, decharges, pref):
    # pref: decharge preferee du secteur (la plus proche), sinon suivante
    for d in pref:
        if not d.pleine():
            return d
    return None


def run(policy, vmax_override=None, tau=0.0, loss=0.0):
    random.seed(7)
    decharges = [Decharge(d.nom, d.typ, d.pos, d.c, d.service_moy,
                          (vmax_override or {}).get(d.nom, d.vmax), d.rho)
                 for d in DECHARGES]
    pref = {s: sorted(decharges, key=lambda d: dist(s, d.pos)) for s in SECTEURS}
    ev = []
    seq = 0

    def push(t, kind, payload):
        nonlocal seq
        seq += 1
        heapq.heappush(ev, (t, seq, kind, payload))

    camions = []
    for i in range(N_CAMIONS):
        c = {'id': i, 'secteur': random.choice(SECTEURS), 'arrivee_decharge': None}
        camions.append(c)
        push(random.uniform(0, 0.5), 'fin_charge', c)

    for d in decharges:
        if d.rho > 0:
            push(0.05, 'fonte', d)

    stats = {'cycles': 0, 'cycle_total': 0.0, 'attente_globale': 0.0,
             'reroutes': 0, 'bloque': 0}
    push(DUREE, 'fin', None)

    while ev:
        t, _, kind, p = heapq.heappop(ev)
        if kind == 'fin':
            break
        if kind == 'fonte':
            d = p
            d.v = max(0.0, d.v - d.rho * 0.05)
            push(t + 0.05, 'fonte', d)
        elif kind == 'fin_charge':
            c = p
            d = choisir_dynamique(c['secteur'], decharges, t, tau, loss) if policy == 'dyn' \
                else choisir_statique(c['secteur'], decharges, pref[c['secteur']])
            if d is None:
                stats['bloque'] += 1
                push(t + 0.5, 'fin_charge', c)
                continue
            if d.pleine():
                d.n_refus += 1
                stats['reroutes'] += 1
                push(t + 0.1, 'fin_charge', c)
                continue
            c['arrivee_decharge'] = d
            push(t + dist(c['secteur'], d.pos) / SPEED, 'arrivee', c)
        elif kind == 'arrivee':
            c = p
            d = c['arrivee_decharge']
            t0 = t  # arrivee reelle a la decharge (apres trajet)
            d.n_visites += 1
            if d.pleine():
                d.n_refus += 1
                stats['reroutes'] += 1
                push(t + 0.1, 'fin_charge', c)
                continue
            if d.occupe < d.c:
                d.occupe += 1
                attente = t - t0
                d.attente_totale += attente
                d.attente_max = max(d.attente_max, attente)
                stats['attente_globale'] += attente
                push(t + random.expovariate(d.mu), 'fin_deversement', (c, d, t))
            else:
                d.file.append((c, t0))
            d.hist.append((t, d.occupe + len(d.file)))
        elif kind == 'fin_deversement':
            c, d, t_debut = p
            d.v += V_LOAD
            d.occupe -= 1
            stats['cycles'] += 1
            stats['cycle_total'] += t - c.get('t_cycle', t_debut)
            c['t_cycle'] = t
            if d.file:
                c2, t0 = d.file.pop(0)
                d.occupe += 1
                attente = t - t0
                d.attente_totale += attente
                d.attente_max = max(d.attente_max, attente)
                stats['attente_globale'] += attente
                push(t + random.expovariate(d.mu), 'fin_deversement', (c2, d, t))
            d.hist.append((t, d.occupe + len(d.file)))
            push(t + dist(c['secteur'], d.pos) / SPEED + temps_chargement(t), 'fin_charge', c)

    return decharges, stats


def rapport(policy, decharges, stats):
    print('=== Politique: %s ===' % ('DYNAMIQUE (argmin trajet+attente+service)' if policy == 'dyn' else 'STATIQUE (plus proche, sans file)'))
    print('%-22s %-12s %6s %8s %8s %10s %8s' % ('decharge', 'type', 'visites', 'attente', 'att_max', 'V_final', 'refus'))
    for d in decharges:
        am = 100.0 * d.attente_totale / d.n_visites / 60.0 if d.n_visites else 0.0
        ax = 100.0 * d.attente_max / 60.0
        print('%-22s %-12s %6d %7.1fmn %7.1fmn %10.0f %8d' % (d.nom, d.typ, d.n_visites, am, ax, d.v, d.n_refus))
    cyc = 60.0 * stats['cycle_total'] / stats['cycles'] if stats['cycles'] else 0.0
    att = 60.0 * stats['attente_globale'] / stats['cycles'] if stats['cycles'] else 0.0
    print('cycles: %d | temps de cycle moyen: %.1f mn | attente moyenne par deversement: %.1f mn | reroutes: %d | bloques: %d'
          % (stats['cycles'], cyc, att, stats['reroutes'], stats['bloque']))
    print()
    return cyc, att


print('MODELE MARKOVIEN - etat X(t) = (n_1..n_K, V_1..V_K)')
print('transitions: arrivee a j (taux lambda_j, decision) | fin deversement a j: taux min(n_j,c_j)*mu_j, V_j += %.0f m3 | fonte a j: V_j -= rho_j*h' % V_LOAD)
print('decharge pleine si V_j + %.0f > Vmax_j ; rho=0 pour carriere/entassement, rho>0 pour fondeuse/chute_egout' % V_LOAD)
print()

dyn_d, dyn_s = run('dyn')
sta_d, sta_s = run('sta')

c_d, a_d = rapport('dyn', dyn_d, dyn_s)
c_s, a_s = rapport('sta', sta_d, sta_s)

print('=== Comparaison ===')
print('cycle moyen   : statique %.1f mn -> dynamique %.1f mn (%.0f%%)' % (c_s, c_d, 100 * (c_s - c_d) / c_s))
print('attente/devers: statique %.1f mn -> dynamique %.1f mn (%.0f%%)' % (a_s, a_d, 100 * (a_s - a_d) / a_s))
print()
print('=== Scenario: petit site temporaire (Entassement Nord reduit a 600 m3) ===')
tmp_d, tmp_s = run('dyn', {'Entassement Nord': 600.0})
rapport('dyn', tmp_d, tmp_s)

print('=== Robustesse: info retardee (tau) + pertes de paquets (loss), politique dynamique ===')
for tau, loss in [(0.0, 0.0), (0.083, 0.3), (0.25, 0.5)]:
    d2, s2 = run('dyn', tau=tau, loss=loss)
    cyc = 60.0 * s2['cycle_total'] / s2['cycles'] if s2['cycles'] else 0.0
    att = 60.0 * s2['attente_globale'] / s2['cycles'] if s2['cycles'] else 0.0
    print('tau=%4.0f min, loss=%3.0f%% -> cycle moyen %5.1f mn | attente/devers %5.1f mn | reroutes %d | bloques %d'
          % (tau * 60, loss * 100, cyc, att, s2['reroutes'], s2['bloque']))
print()

print('Attente theorique M/M/c par decharge (run dynamique, taux mesures):')
for d in dyn_d:
    lam = d.n_visites / DUREE
    w = erlang_c_attente(lam, d.mu, d.c)
    print('  %-22s lambda=%.1f/h c=%d mu=%.1f/h -> attente Erlang C = %s mn'
          % (d.nom, lam, d.c, d.mu, ('%.1f' % (60 * w)) if w != float('inf') else 'instable'))
