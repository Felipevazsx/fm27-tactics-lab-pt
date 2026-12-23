"""PT 3.2: elenco ideal. Escala o melhor jogador das cinco grandes ligas do save para cada
posição e função da tática, e cria variações simétricas, assimétricas e não convencionais.

Nota de um jogador num posto: 60% função com bola + 40% posição sem bola, pelos atributos
que o próprio FM27 destaca em cada função (principais com peso 2), menos o custo de jogar
fora de posição. É a mesma conta das escalações testadas em taticas-testadas/real/aptidao.py.
"""
import copy
import json
import math
from pathlib import Path
import random
import threading

import desktop_league_testing
import desktop_static_plans

NEEDS = json.loads(Path(__file__).with_name('funcoes-atributos.json').read_text(encoding='utf-8'))
LINE = {'GK': -1, 'D': 0, 'WB': 1, 'DM': 1, 'M': 2, 'AM': 3, 'ST': 4}
LOCK = threading.Lock()
CACHE = {}

# Deveres sem exemplo real no mapa: supostos pela função mais parecida.
DEFEND, SUPPORT, ATTACK = '2097152', '4194304', '8388608'
ASSUMED = {**dict.fromkeys(('HalfBack', 'InsideFullBack', 'WideCentreBack', 'NoNonsenseCentreBack', 'NoNonsenseGoalkeeper',
                            'OPCoveringCentreBack', 'OPWingBack'), DEFEND),
           **dict.fromkeys(('CentralMidfielder', 'OPCentralMidfielder', 'MidfieldPlaymaker', 'WideCentralMidfielder',
                            'AdvancedPlaymaker', 'WideMidfielder', 'PlaymakingWinger', 'FalseNine', 'DeepLyingForward',
                            'InsideWingBack', 'PlaymakingWingBack', 'AdvancedCentreBack'), SUPPORT),
           **dict.fromkeys(('OverlappingCentreBack', 'SecondStriker', 'AdvancedWingBack', 'WideForward', 'TargetForward'), ATTACK)}


def area(position):
    """'DCR' -> 'DC'; 'STL' -> 'ST'; 'AMR' fica 'AMR'."""
    for name in ('AMC', 'DC', 'DM', 'MC', 'ST'):
        if position.startswith(name):
            return name
    return position


def line(position):
    for name in ('GK', 'WB', 'DM', 'AM', 'ST', 'D', 'M'):
        if position.startswith(name):
            return LINE[name]


def column(position):
    if position in ('DL', 'WBL', 'ML', 'AML'):
        return -2
    if position in ('DR', 'WBR', 'MR', 'AMR'):
        return 2
    return -1 if position.endswith('L') else 1 if position.endswith('R') else 0


def mirror(position):
    if position.endswith('L'):
        return position[:-1] + 'R'
    if position.endswith('R'):
        return position[:-1] + 'L'
    return position


# ---------------------------------------------------------------- jogadores
def players(lib, key):
    """Todos os jogadores das cinco grandes ligas e do time treinado, um registro por jogador."""
    clubs = [club['uid'] for club in desktop_league_testing.catalog(lib, key)['clubs']]
    folder = lib.folder(key)
    problem = None
    try:
        lib.ensure_rosters(folder, clubs)
    except (ValueError, OSError) as error:      # sem o arquivo do save, usa os times já lidos
        problem = str(error)
    ready = [uid for uid in clubs if (folder/'rosters'/f'{uid}.json').is_file()]
    token = (key, tuple(sorted(ready)))
    with LOCK:
        if CACHE.get('token') != token:
            people = {}
            for uid in ready:
                for person in desktop_static_plans.read(folder/'rosters'/f'{uid}.json'):
                    if person.get('unique_id') is not None and person.get('club_uid') == uid and person.get('raw_attributes'):
                        people[person['unique_id']] = person
            CACHE.clear()
            CACHE.update(token=token, people=list(people.values()), ratings={})
        return CACHE['people'], CACHE['ratings'], len(ready), len(clubs), problem


def rating(person, needs):
    raw = person['raw_attributes']
    main, second = needs
    return (2 * sum(raw[a] for a in main) + sum(raw[a] for a in second)) / (2 * len(main) + len(second)) / 5


def fit(person, with_ball, without_ball, ratings):
    """Nota de 1 a 20 do jogador num posto (posição e função com bola, posição sem bola)."""
    def cached(kind, name):
        token = (person['unique_id'], kind, name)
        if token not in ratings:
            ratings[token] = rating(person, NEEDS[kind][name])
        return ratings[token]
    first, second = area(with_ball['position']), area(without_ball['position'])
    role = with_ball['role']
    own = cached('roles', role) if role in NEEDS['roles'] else cached('positions', first)
    familiar = [person['positions']['stc' if p == 'ST' else p.lower()] for p in (first, second)]
    return .6 * own + .4 * cached('positions', second) - .35 * sum(max(0, 15 - f) for f in familiar)


def assign(scores):
    """Atribuição ótima (húngaro): scores[posto][jogador], devolve o jogador de cada posto."""
    rows, columns = len(scores), len(scores[0])
    u, v = [0.0] * (rows + 1), [0.0] * (columns + 1)
    match, way = [0] * (columns + 1), [0] * (columns + 1)
    for row in range(1, rows + 1):
        match[0] = row
        current = 0
        least, used = [math.inf] * (columns + 1), [False] * (columns + 1)
        while True:
            used[current] = True
            owner, delta, following = match[current], math.inf, 0
            for col in range(1, columns + 1):
                if used[col]:
                    continue
                cost = -scores[owner - 1][col - 1] - u[owner] - v[col]
                if cost < least[col]:
                    least[col], way[col] = cost, current
                if least[col] < delta:
                    delta, following = least[col], col
            for col in range(columns + 1):
                if used[col]:
                    u[match[col]] += delta
                    v[col] -= delta
                else:
                    least[col] -= delta
            current = following
            if not match[current]:
                break
        while current:
            match[current] = match[way[current]]
            current = way[current]
    result = [None] * rows
    for col in range(1, columns + 1):
        if match[col]:
            result[match[col] - 1] = col - 1
    return result


def choose(team, people, ratings):
    """(titulares na ordem dos postos, reservas, relatório)."""
    slots = list(zip(*team['phases']))

    def eleven(available):
        # Os 11 melhores de cada posto bastam para a solução ótima.
        table = [{p['unique_id']: fit(p, a, b, ratings) for p in available} for a, b in slots]
        short = set()
        for row in table:
            short.update(sorted(row, key=lambda uid: (-row[uid], uid))[:len(slots)])
        short = sorted(short)
        found = assign([[row[uid] for uid in short] for row in table])
        return [short[i] for i in found], table
    starters, table = eleven(people)
    rest = [p for p in people if p['unique_id'] not in starters]
    bench, _ = eleven(rest)
    names = {p['unique_id']: p for p in people}
    report = [{'position': a['position'], 'role': a['role'], 'position_without': b['position'],
               'name': names[uid]['name'], 'ability': names[uid]['ability']['current'],
               'fit': round(row[uid], 1)} for (a, b), uid, row in zip(slots, starters, table)]
    return starters, bench, report


def fill_duties(app, scenario):
    """Preenche deveres vazios (no jogo real eles não ficam zerados). Tira as instruções
    individuais que a função não permite com esse dever e diz quantas foram."""
    result = copy.deepcopy(scenario)
    team = result['teams'][0]
    empty = [(phase, cell) for phase, cells in enumerate(team['phases']) for cell in cells if str(cell['duty']) == '0']
    for _, cell in empty:
        cell['duty'] = NEEDS['duties'].get(cell['role'], ASSUMED.get(cell['role'], SUPPORT))
    if not empty:
        return scenario, 0
    team.pop('native_source_plan', None)
    dropped = 0
    for phase, cells in enumerate(team['phases']):
        for index, cell in enumerate(cells):
            policy = app.cell_policy(0, phase, index, cell)
            for group in app.PIS.values():
                value = cell['instructions'].get(str(group['id']), 0)
                if value and (group['phase'] != phase or policy[value] != '0'):
                    cell['instructions'][str(group['id'])] = 0
                    dropped += 1
    try:
        return app.validate_scenario(result), dropped
    except ValueError:                          # o plano original tem algo que só ele permite: fica como estava
        return scenario, 0


def dress(lib, key, club, scenario, people, ratings, label):
    """Devolve a mesma tática vestida com o elenco ideal."""
    app = lib.app
    scenario = app.validate_scenario(scenario)
    scenario, dropped = fill_duties(app, scenario)
    team = scenario['teams'][0]
    starters, bench, report = choose(team, people, ratings)
    by_uid = {p['unique_id']: p for p in people}
    team['squad'] = []
    for uid in starters + bench:
        values, profile = lib.player_values(by_uid[uid])
        team['squad'].append({'name': by_uid[uid]['name'], 'source_uid': uid, 'attributes': values,
                              'initial_attributes': values[:], 'native_profile': profile})
    team['name'] = label
    desktop_static_plans.bind_source(team, key, club)
    scenario.pop('save_player_state', None)
    scenario.pop('save_morale_fallback', None)
    result = lib.select_squad(scenario, 0, starters, bench[:12], initial=True)
    return result, {'tactic': team.get('tactic_name'), 'players': report, 'dropped': dropped,
                    'fit': round(sum(r['fit'] for r in report) / 11, 2),
                    'ability': round(sum(r['ability'] for r in report) / 11)}


# ---------------------------------------------------------------- variações
CB, BP, FB, WB = 'CentreBack', 'BallPlayingCentreBack', 'FullBack', 'WingBack'
# Lado direito (espelhado para o esquerdo) e centro: posição com bola, função, posição sem bola.
SHAPES = {
    'conventional': [
        ([('DR', FB, 'DR'), ('DCR', BP, 'DCR'), ('MCR', 'CentralMidfielder', 'MCR'), ('AMR', 'Winger', 'MR')],
         [('DMC', 'DefensiveMidfielder', 'DMC'), ('ST', 'CentreForward', 'ST')]),
        ([('DR', WB, 'DR'), ('DCR', BP, 'DCR'), ('DMR', 'BoxToBoxMidfielder', 'DMR'), ('AMR', 'InsideForward', 'MR')],
         [('AMC', 'AttackingMidfielder', 'AMC'), ('ST', 'CentreForward', 'ST')]),
        ([('DR', FB, 'DR'), ('DCR', CB, 'DCR'), ('MCR', 'BoxToBoxMidfielder', 'MCR'), ('MR', 'Winger', 'MR'),
          ('STR', 'CentreForward', 'STR')], []),
        ([('DCR', CB, 'DCR'), ('MR', 'Winger', 'DR'), ('DMR', 'BoxToBoxMidfielder', 'DMR'), ('AMR', 'InsideForward', 'AMR')],
         [('DC', BP, 'DC'), ('ST', 'CentreForward', 'ST')]),
        ([('DCR', CB, 'DCR'), ('WBR', WB, 'DR'), ('MCR', 'CentralMidfielder', 'MCR'), ('STR', 'CentreForward', 'STR')],
         [('DC', BP, 'DC'), ('DMC', 'DefensiveMidfielder', 'DMC')]),
        ([('DCR', CB, 'DCR'), ('MR', 'Winger', 'DR'), ('DMR', 'BoxToBoxMidfielder', 'MCR'), ('AMCR', 'AttackingMidfielder', 'MR')],
         [('DC', BP, 'DC'), ('ST', 'CentreForward', 'ST')]),
        ([('DR', WB, 'DR'), ('DCR', BP, 'DCR'), ('MCR', 'CentralMidfielder', 'MCR'), ('STR', 'CentreForward', 'STR')],
         [('DMC', 'DefensiveMidfielder', 'DMC'), ('AMC', 'AttackingMidfielder', 'AMC')]),
    ],
    'unconventional': [
        # 2-3-5: laterais viram volantes com a bola
        ([('DCR', BP, 'DCR'), ('DMR', 'BoxToBoxMidfielder', 'DR'), ('AMR', 'Winger', 'MR'), ('AMCR', 'AttackingMidfielder', 'MCR')],
         [('DMC', 'HalfBack', 'DMC'), ('ST', 'FalseNine', 'ST')]),
        # sem atacante
        ([('DR', FB, 'DR'), ('DCR', BP, 'DCR'), ('DMR', 'BoxToBoxMidfielder', 'DMR'), ('AMR', 'InsideForward', 'MR')],
         [('MC', 'CentralMidfielder', 'MC'), ('AMC', 'AttackingMidfielder', 'AMC')]),
        # 3-1-6
        ([('DCR', CB, 'DCR'), ('MR', 'Winger', 'DR'), ('AMCR', 'AttackingMidfielder', 'MCR'), ('STR', 'ChannelForward', 'STR')],
         [('DC', BP, 'DC'), ('DMC', 'DefensiveMidfielder', 'DMC')]),
        # 3-3-4
        ([('DCR', CB, 'DCR'), ('WBR', WB, 'DR'), ('AMR', 'InsideForward', 'MR'), ('STR', 'CentreForward', 'STR')],
         [('DC', BP, 'DC'), ('DMC', 'DefensiveMidfielder', 'DMC')]),
        # volante que vira zagueiro sem a bola, quatro na frente
        ([('DCR', BP, 'DCR'), ('WBR', WB, 'DR'), ('MCR', 'BoxToBoxMidfielder', 'DMR'), ('STR', 'CentreForward', 'STR')],
         [('DMC', 'HalfBack', 'DC'), ('AMC', 'AttackingMidfielder', 'AMC')]),
        # 3-2-5 com pontas que fecham como laterais
        ([('DCR', 'OverlappingCentreBack', 'DCR'), ('AMR', 'Winger', 'DR'), ('DMR', 'BoxToBoxMidfielder', 'DMR'),
          ('STR', 'ChannelForward', 'STR')], [('DC', BP, 'DC'), ('ST', 'CentreForward', 'AMC')]),
    ]}
DEFENSIVE = {'GK': 'OPSweeperKeeper', 'DC': 'OPCentreBack', 'DL': 'OPFullBack', 'DR': 'OPFullBack', 'WBL': 'OPWingBack',
             'WBR': 'OPWingBack', 'DM': 'OPDefensiveMidfielder', 'MC': 'OPCentralMidfielder', 'ML': 'OPWideMidfielder',
             'MR': 'OPWideMidfielder', 'AMC': 'OPAttackingMidfielder', 'AML': 'OPWinger', 'AMR': 'OPWinger', 'ST': 'OPCentreForward'}


def shape(side, centre):
    rows = [['GK', 'BallPlayingGoalkeeper', 'GK']]
    for a, role, b in side:
        rows += [[a, role, b], [mirror(a), role, mirror(b)]]
    return rows + [list(row) for row in centre]


def symmetric(rows):
    return {tuple(r) for r in rows} == {(mirror(a), role, mirror(b)) for a, role, b in rows}


def eligible(app, rows, phase, position):
    return app.role_options([{'position': r[0 if phase == 0 else 2]} for r in rows], phase, position)


def sound(rows):
    first, second = [r[0] for r in rows], [r[2] for r in rows]
    return (len(set(first)) == 11 and len(set(second)) == 11
            and sum(area(p) == 'DC' for p in first) >= 2 and sum(area(p) == 'DC' for p in second) >= 2
            and sum(line(p) == 0 or p.startswith('WB') for p in second) >= 4
            and sum(line(p) >= 3 for p in first) >= 2 and sum(line(p) >= 3 for p in second) >= 1
            and all(abs(line(a) - line(b)) <= 3 and abs(column(a) - column(b)) <= 2 for a, _, b in rows[1:]))


def step(app, rows, dice, both_sides, reach):
    """Uma mudança: outra função ou outra posição. both_sides repete a mudança no espelho."""
    index = dice.randrange(1, 11)
    old = list(rows[index])
    new = list(old)
    kind = dice.random()
    if kind < .45 or reach == 1 and area(old[0]) == 'DC':   # zagueiro só sai da zaga nas não convencionais
        roles = [r for r in eligible(app, rows, 0, old[0]) if r in NEEDS['roles'] and r != old[1]]
        if not roles:
            return
        new[1] = dice.choice(roles)
    else:
        place = 0 if kind < .8 else 2
        near = [p for p in app.POSITIONS if p != 'GK' and p != old[place]
                and abs(line(p) - line(old[place])) <= reach and abs(column(p) - column(old[place])) <= reach]
        new[place] = dice.choice(near)
    twin = next((i for i, r in enumerate(rows) if i != index and r[0] == mirror(old[0])), None)
    if both_sides and twin is None and (mirror(new[0]) != new[0] or mirror(new[2]) != new[2]):
        return
    rows[index] = new
    if both_sides and twin is not None:
        rows[twin] = [mirror(new[0]), new[1], mirror(new[2])]


def formation(positions):
    count = {}
    for position in positions[1:]:
        count[line(position)] = count.get(line(position), 0) + 1
    return '-'.join(str(count[k]) for k in sorted(count))


def create(app, board, count, symmetry, style, seed):
    """count cenários novos, com a mentalidade e as instruções de equipe do quadro."""
    dice = random.Random(seed)
    board = app.validate_scenario(board)
    empty = {group: 0 for group in board['teams'][0]['phases'][0][0]['instructions']}
    order = {name: dice.sample(range(len(rows)), len(rows)) for name, rows in SHAPES.items()}
    result, seen = [], set()
    for _ in range(4000):
        if len(result) == count:
            break
        number = len(result)
        # "both" alterna para cobrir as quatro combinações.
        balanced = symmetry == 'symmetric' or symmetry == 'both' and number % 2 == 0
        kind = style if style != 'both' else ('conventional', 'unconventional')[number // 2 % 2]
        rows = shape(*SHAPES[kind][order[kind][number % len(order[kind])]])
        for _ in range(dice.randint(0, 2) if balanced else dice.randint(2, 4)):
            step(app, rows, dice, balanced, 1 if kind == 'conventional' else 2)
        if not sound(rows) or symmetric(rows) != balanced:
            continue
        for row in rows:                        # a mudança de posição pode tirar a função do cardápio
            roles = [r for r in eligible(app, rows, 0, row[0]) if r in NEEDS['roles']]
            if row[1] not in roles:
                row[1] = roles[0] if balanced else dice.choice(roles)
        token = tuple(sorted(map(tuple, rows)))
        if token in seen or symmetric(rows) != balanced:
            continue
        scenario = copy.deepcopy(board)
        team = scenario['teams'][0]
        team.pop('native_source_plan', None)

        def cell(position, role):
            return {'duty': NEEDS['duties'].get(role, ASSUMED.get(role, SUPPORT)), 'instructions': dict(empty),
                    'position': position, 'role': role, 'target_player': 255, 'target_position': 0}
        defenders = []
        for row in rows:
            roles = eligible(app, rows, 1, row[2])
            wanted = DEFENSIVE[area(row[2])]
            defenders.append(cell(row[2], wanted if wanted in roles else roles[0]))
        team['phases'] = [[cell(row[0], row[1]) for row in rows], defenders]
        team['tactic_name'] = (f"{formation([r[0] for r in rows])} / {formation([r[2] for r in rows])} "
                               f"{'simétrica' if balanced else 'assimétrica'}"
                               f"{'' if kind == 'conventional' else ', não convencional'}")
        try:
            result.append(app.validate_scenario(scenario))
        except ValueError:
            continue
        seen.add(token)
    if len(result) < count:
        raise ValueError(f'Só consegui criar {len(result)} variações válidas. Tente outra combinação')
    return result


def build(lib, data):
    app = lib.app
    key = data['save_id']
    club = app.integer(data.get('club_uid'), 0, 0xffffffff, 'Time')
    boards = data.get('scenarios')
    if not isinstance(boards, list) or not 1 <= len(boards) <= 8:
        raise ValueError('Envie de 1 a 8 táticas')
    limit = app.integer(data.get('max_ability', 200), 80, 200, 'Habilidade máxima')
    count = app.integer(data.get('variations', 0), 0, 6, 'Variações')
    symmetry, style = data.get('symmetry', 'both'), data.get('style', 'both')
    if symmetry not in ('symmetric', 'asymmetric', 'both') or style not in ('conventional', 'unconventional', 'both'):
        raise ValueError('Tipo de variação inválido')
    seed = app.integer(data.get('seed', 1), 0, 2**31, 'Semente')
    away = {app.integer(uid, 0, 0xffffffff, 'Adversário') for uid in data.get('exclude_clubs') or []}
    people, ratings, ready, total, problem = players(lib, key)
    usable = [p for p in people if p['club_uid'] not in away and (p['ability']['current'] or 0) <= limit]
    if len(usable) < 60:
        raise ValueError(f'Só há {len(usable)} jogadores com esse limite. Aumente a habilidade máxima')
    info = next((c for c in desktop_league_testing.catalog(lib, key)['clubs'] if c['uid'] == club), None)
    if info is None:
        raise ValueError('Time fora das ligas lidas neste save')
    label = f"{info['name']} · ideal{'' if limit == 200 else ' ' + str(limit)}"[-40:]
    created = create(app, boards[0], count, symmetry, style, seed) if count else []
    dressed = [dress(lib, key, club, board, usable, ratings, label) for board in boards + created]
    return {'scenarios': [d[0] for d in dressed[:len(boards)]], 'variations': [d[0] for d in dressed[len(boards):]],
            'lineups': [d[1] for d in dressed], 'pool': {'players': len(usable), 'clubs': ready, 'clubs_total': total,
                                                         'problem': problem}}
