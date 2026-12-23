"""PT 3.1: parada antecipada e resumo ao vivo de comparações A/B.

As checagens usam só sementes COMPLETAS e em ordem (todas as partidas A e B,
casa e fora, de todos os adversários), para que jogos que terminam mais rápido
não distorçam a conta. O limite é o de O'Brien-Fleming: olhar várias vezes não
aumenta o risco total de alarme falso (5%, bicaudal).
"""
import math

# PT 3.2: pontos esperados (xPts). Cada jogo vale os pontos médios que aquele xG
# daria, por Poisson. Oscila menos que o ponto real, então serve para DESCARTAR
# cedo uma tática ruim. Para dizer que uma tática é melhor, só pontos reais.
def _poisson(rate, limit=12):
    rate = max(float(rate), 1e-9)
    row = [math.exp(-rate)]
    for goals in range(1, limit + 1):
        row.append(row[-1] * rate / goals)
    return row


def expected_points(xg_for, xg_against):
    own, other = _poisson(xg_for), _poisson(xg_against)
    win = draw = below = 0
    for goals, chance in enumerate(own):
        win += chance * below
        draw += chance * other[goals]
        below += other[goals]
    return 3 * win + draw


def run_xg(run, side):
    """(xG a favor, xG contra) do lado testado, ou None se o jogo não trouxe xG."""
    try:
        teams = run['statistics']['teams']
        return float(teams[side]['xg']), float(teams[1 - side]['xg'])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def run_expected(run, spec):
    value = run_xg(run, 1 if spec['tested_side'] else 0)
    return None if value is None else expected_points(*value)


CRITICAL = {1: 1.960, 2: 1.977, 3: 2.004, 4: 2.024, 5: 2.040,
            6: 2.053, 7: 2.063, 8: 2.072, 9: 2.080, 10: 2.087}
FUTILITY_POWER = .01
FUTILITY_FROM = .30


def plan(seed_count, variants, every=300):
    """Quantidades de sementes completas em que se faz cada checagem."""
    step = max(1, round(every / variants), math.ceil(seed_count / 10))
    looks = list(range(step, seed_count, step))
    if looks and seed_count - looks[-1] < step / 2:
        looks.pop()
    return looks + [seed_count]


def normal_cdf(x):
    return .5 * math.erfc(-x / math.sqrt(2))


def decide(z, fraction, looks):
    """'better', 'worse', 'futile' ou None para a checagem em `fraction`."""
    critical = CRITICAL[looks]
    if abs(z) >= critical / math.sqrt(fraction):
        return 'better' if z > 0 else 'worse'
    if FUTILITY_FROM <= fraction < 1:
        # Chance de ainda provar melhora no fim, mantida a tendência atual.
        score = z * math.sqrt(fraction)
        power = normal_cdf((score / fraction - critical) / math.sqrt(1 - fraction))
        if power < FUTILITY_POWER:
            return 'futile'
    return None


def points(run, spec):
    own, other = run['result']['score'][::-1 if spec['tested_side'] else 1]
    return 3 if own > other else int(own == other)


def differences(runs, schedule, seeds, value=points):
    """Diferença B-A (pontos reais ou esperados) por estrato (adversário, mando)."""
    allowed = set(seeds)
    pairs = {}
    for run in runs:
        if run['seed'] in allowed:
            spec = schedule[run['variant']]
            pairs.setdefault((spec['opponent_key'], spec['venue'], run['seed']), {})[spec['group']] = value(run, spec)
    strata = {}
    for (opponent, venue, _), pair in pairs.items():
        if len(pair) == 2 and None not in pair.values():
            strata.setdefault((opponent, venue), []).append(pair['B'] - pair['A'])
    return strata


def statistic(strata):
    groups = [g for g in strata.values() if len(g) > 1]
    if not groups or len(groups) != len(strata):
        return None
    mean = sum(sum(g) / len(g) for g in groups) / len(groups)
    variance = 0
    for g in groups:
        center = sum(g) / len(g)
        variance += sum((x - center) ** 2 for x in g) / (len(g) - 1) / len(g)
    error = math.sqrt(variance) / len(groups)
    if not error:
        return None
    return {'difference': mean, 'error': error, 'z': mean / error, 'pairs': sum(map(len, groups))}


def check(job, seeds, state):
    """Avalia as checagens vencidas; devolve a última linha que mandar parar."""
    counts = {}
    for run in job['runs']:
        counts[run['seed']] = counts.get(run['seed'], 0) + 1
    ready = 0
    for seed in seeds:
        if counts.get(seed, 0) < len(job['schedule']):
            break
        ready += 1
    for number, look in enumerate(state['looks'], 1):
        if number <= len(state['history']):
            continue
        if look > ready:
            break
        result = statistic(differences(job['runs'], job['schedule'], seeds[:look]))
        verdict = decide(result['z'], look / len(seeds), len(state['looks'])) if result else None
        limit = CRITICAL[len(state['looks'])] / math.sqrt(look / len(seeds))
        expected = statistic(differences(job['runs'], job['schedule'], seeds[:look], run_expected))
        if verdict is None and expected and expected['z'] <= -limit:
            verdict = 'worse_expected'
        state['history'].append({'look': number, 'games': look * len(job['schedule']), 'limit': limit,
                                 'verdict': verdict, **(result or {}),
                                 **({'x_' + key: expected[key] for key in ('difference', 'error', 'z')} if expected else {})})
        if verdict and look < len(seeds):
            return state['history'][-1]
    return None


def robust(total, opponents):
    """Nota geral: 88% dos pontos por jogo + 12% dos dois piores adversários (em xPts)."""
    result = {}
    for group, row in total.items():
        faced = sorted((item[group]['x'] / item[group]['xn'], name) for name, item in opponents.items()
                       if item.get(group, {}).get('xn'))
        if len(faced) < 4:
            continue
        worst = faced[:2]
        result[group] = {'score': round(.88 * (3 * row['w'] + row['d']) / row['n'] + .12 * sum(v for v, _ in worst) / 2, 4),
                         'worst': [name for _, name in worst]}
    return result


def live(job, runs, every=300):
    """Resumo compacto para a página ao vivo (sem os registros das partidas)."""
    schedule = job.get('schedule') or {}
    base = {key: job.get(key) for key in ('id', 'name', 'status', 'stage', 'completed', 'total', 'workers',
            'matches_per_minute', 'eta_seconds', 'elapsed_seconds', 'early_stop', 'created', 'error')}
    base['failures'] = len(job.get('failures') or [])
    base['tactics'] = {g: (v or {}).get('name') for g, v in (job.get('tactic_snapshots') or {}).items() if isinstance(v, dict)}
    if job.get('experiment_type') != 'save_opponents' or not schedule:
        return {**base, 'supported': False}
    total, opponents, series, milestones, pairs = {}, {}, [], [], {}
    versus_x, venues, venue_versus = {}, {}, {}            # PT 3.2: pontos esperados e casa/fora
    versus = {}                                            # PT 5T: cada tática contra a referência A: [n, soma, soma dos quadrados]
    step = max(12, math.ceil((job.get('total') or 1) / 150))

    def add(target, score):
        own, other = score
        for key, value in (('n', 1), ('w', own > other), ('d', own == other), ('gf', own), ('ga', other)):
            target[key] = target.get(key, 0) + int(value)

    def rate(row):
        return round((3 * row['w'] + row['d']) / row['n'], 4) if row else None

    def gap(row):
        count, delta, squares = row
        mean = delta / count
        return {'difference': round(mean, 4), 'margin': round(1.96 * math.sqrt(
            max(0, squares / count - mean * mean) * count / (count - 1) / count), 4)}

    for index, run in enumerate(sorted(runs, key=lambda r: r['sequence']), 1):
        spec = schedule[run['variant']]
        score = run['score'][::-1] if spec['tested_side'] else run['score']
        expected = None if run.get('xg') is None else expected_points(*(run['xg'][::-1] if spec['tested_side'] else run['xg']))
        def tally(target):
            add(target, score)
            if expected is not None:
                target['x'] = target.get('x', 0) + expected
                target['xn'] = target.get('xn', 0) + 1
        tally(total.setdefault(spec['group'], {}))
        tally(venues.setdefault(spec['venue'], {}).setdefault(spec['group'], {}))
        tally(opponents.setdefault(spec['opponent'], {}).setdefault(spec['group'], {}))
        pair = pairs.setdefault((spec['opponent_key'], spec['venue'], run['seed']), {})
        pair[spec['group']] = 3 if score[0] > score[1] else int(score[0] == score[1])
        pair['x' + spec['group']] = expected
        for group in ([] if 'A' not in pair else [g for g in pair if g != 'A' and g[0] != 'x'] if spec['group'] == 'A' else [spec['group']]):
            value = pair[group] - pair['A']
            rows = [(versus.setdefault(group, [0, 0, 0]), value),
                    (venue_versus.setdefault(spec['venue'], {}).setdefault(group, [0, 0, 0]), value)]
            if pair['x' + group] is not None and pair['xA'] is not None:
                rows.append((versus_x.setdefault(group, [0, 0, 0]), pair['x' + group] - pair['xA']))
            for row, change in rows:
                row[0] += 1
                row[1] += change
                row[2] += change * change
        if index % step and index % every and index != len(runs):
            continue
        point = {'games': index, 'A': None, 'B': None, **{g: rate(row) for g, row in total.items()}}
        if versus.get('B', [0])[0] > 1:
            point.update(gap(versus['B']))
        series.append(point)
        if index % every == 0:
            milestones.append(point)
    def ready(rows):
        return {g: gap(row) for g, row in rows.items() if row[0] > 1}

    return {**base, 'supported': True, 'versus_expected': ready(versus_x), 'venues': venues,
            'venue_versus': {v: ready(rows) for v, rows in venue_versus.items()}, 'robust': robust(total, opponents), 'versus': {g: gap(row) for g, row in versus.items() if row[0] > 1}, 'groups': total, 'opponents': opponents, 'series': series, 'milestones': milestones}
