"""PT 3.2: temporada da liga com cansaço, lesões e suspensões, com ou sem plano B.

Cada temporada é um processo próprio de simulate_season.py. Com plano B, as mesmas
sementes rodam também só com a tática A, para medir o ganho da troca.
"""
import json
import math
import os
from pathlib import Path
import secrets
import subprocess
import threading
import time

LOCK = threading.RLock()
RULES = {'away': 'fora de casa', 'stronger': 'contra times mais fortes',
         'away_stronger': 'fora de casa contra times mais fortes'}
STATE = {}          # temporada em andamento ou a última desta sessão
PROCESSES = {}      # nome da simulação -> Popen


def active():
    return STATE.get('status') == 'running'


def _read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _save():
    folder = Path(STATE['folder'])
    temp = folder/'estado.tmp'
    temp.write_text(json.dumps(STATE, ensure_ascii=False), encoding='utf8')
    temp.replace(folder/'estado.json')


def _whole(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f'{label}: use um número inteiro de {low} a {high}')
    return value


def start(app, data):
    app.desktop_engine.require_available(app.ENGINE_COMPATIBILITY)
    if active():
        raise ValueError('Já existe uma simulação de temporada rodando')
    seasons = _whole(data.get('seasons'), 1, 20, 'Temporadas')
    parallel = _whole(data.get('parallel'), 1, 8, 'Temporadas ao mesmo tempo')
    seed = _whole(data.get('seed'), 0, 2**31, 'Semente')
    club = _whole(data.get('club_uid'), 0, 0xffffffff, 'Time')
    rule = data.get('rule', 'away')
    if rule not in RULES:
        raise ValueError('Regra do plano B inválida')
    save_id = data['save_id']
    dataset = _read(app.SAVE_LIBRARY.folder(save_id)/'dataset.json')
    if club not in {team['club_uid'] for team in dataset['managed']}:
        raise ValueError('A temporada só pode ser simulada com o time que você treina neste save')
    boards = {'a': app.validate_scenario(data['scenario'])}
    if data.get('plan_b'):
        boards['b'] = app.validate_scenario(data['plan_b'])
    for board in boards.values():
        if board['teams'][0].get('roster_source') != {'id': save_id, 'club_uid': club}:
            raise ValueError('As táticas precisam ser deste save e deste time. Carregue o time no quadro de novo')
        team = board['teams'][0]
        roster = {p.get('unique_id') for p in _read(app.SAVE_LIBRARY.folder(save_id)/'rosters'/f'{club}.json')}
        if any(p.get('source_uid') not in roster for p in team['players'][:team['roster_size']]):
            raise ValueError('A temporada usa o elenco do save. Carregue o seu time no quadro de novo para sair do elenco ideal')
    key = secrets.token_hex(6)
    folder = app.RUNS.parent/'seasons'/key
    folder.mkdir(parents=True)
    for name, board in boards.items():
        (folder/f'tatica_{name}.json').write_text(json.dumps(board, ensure_ascii=False), encoding='utf8')
    groups = ['A', 'AB'] if 'b' in boards else ['A']
    simulations = [{'name': f'{group}_{number + 1:02}', 'group': group, 'number': number + 1, 'seed': seed + 1000 * number,
                    'status': 'queued', 'line': ''} for number in range(seasons) for group in groups]
    STATE.clear()
    STATE.update(id=key, status='running', folder=str(folder), created=time.time(), seasons=seasons, rule=rule,
                 parallel=min(parallel, len(simulations)), remaining=data.get('remaining') is True, simulations=simulations,
                 tactics={k.upper(): b['teams'][0].get('tactic_name') or 'Tática do quadro' for k, b in boards.items()},
                 club=boards['a']['teams'][0]['name'], cancelled=False)
    runtime = Path(app.ROOT).parent
    command = [str(runtime/'python/python.exe'), str(Path(__file__).with_name('simulate_season.py')),
               '--runtime', str(runtime), '--game', os.environ['FM27_GAME_ROOT'], '--project', str(app.RUNS.parent),
               '--save-id', save_id, '--club', str(club), '--board', str(folder/'tatica_a.json')]
    if STATE['remaining']:
        command.append('--remaining')
    _save()
    threading.Thread(target=_run, args=(command, folder), daemon=True).start()
    return {'id': key}


def _simulate(command, folder, item, warmed):
    extra = ['--seed', str(item['seed']), '--output', str(folder/item['name'])]
    if item['group'] == 'AB':
        extra += ['--board-b', str(folder/'tatica_b.json'), '--plan-b', STATE['rule']]
    tail = []
    try:
        with LOCK:
            if STATE['cancelled']:
                item['status'] = 'cancelled'
                return
            item['status'] = 'running'
            process = subprocess.Popen(command + extra, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                       encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONUTF8': '1'},
                                       creationflags=subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            PROCESSES[item['name']] = process
        for line in process.stdout:
            line = line.strip()
            if line:
                tail = (tail + [line])[-8:]
                item['line'] = line[:300]
                if line.split('/')[0].isdigit():
                    warmed.set()
        code = process.wait()
        item['status'] = 'cancelled' if STATE['cancelled'] else 'complete' if code == 0 else 'error'
        if item['status'] == 'error':
            item['error'] = '\n'.join(tail)[-1500:]
    except OSError as error:
        item.update(status='error', error=str(error))
    finally:
        warmed.set()
        PROCESSES.pop(item['name'], None)
        with LOCK:
            _save()


def _run(command, folder):
    queue = list(STATE['simulations'])
    guard = threading.Lock()
    warmed = threading.Event()

    def lane():
        while True:
            with guard:
                if not queue or STATE['cancelled'] or any(s['status'] == 'error' for s in STATE['simulations']):
                    return
                item = queue.pop(0)
            _simulate(command, folder, item, warmed)

    lanes = [threading.Thread(target=lane, daemon=True) for _ in range(STATE['parallel'])]
    lanes[0].start()
    # A primeira prepara elencos e adversários no disco; as outras só entram depois.
    warmed.wait()
    for thread in lanes[1:]:
        thread.start()
    for thread in lanes:
        thread.join()
    with LOCK:
        states = {s['status'] for s in STATE['simulations']}
        STATE['status'] = 'error' if 'error' in states else 'cancelled' if STATE['cancelled'] else 'complete'
        STATE['finished'] = time.time()
        _save()


def cancel():
    with LOCK:
        if not active():
            return {'accepted': False}
        STATE['cancelled'] = True
        running = list(PROCESSES.values())
    for process in running:
        process.terminate()
    return {'accepted': True}


def _summary(season):
    row = {'games': 0, 'points': 0, 'wins': 0, 'draws': 0, 'losses': 0, 'gf': 0, 'ga': 0, 'xg': 0, 'xga': 0,
           'injuries': 0, 'suspended': 0, 'rotations': 0, 'plan_b_games': 0, 'plan_b_points': 0, 'fixtures': []}
    for game in season['fixtures']:
        own, other = game['score_for_against']
        points = 3 if own > other else int(own == other)
        row['games'] += 1
        row['points'] += points
        row[{3: 'wins', 1: 'draws', 0: 'losses'}[points]] += 1
        row['gf'] += own
        row['ga'] += other
        row['xg'] += game['xg_for_against'][0]
        row['xga'] += game['xg_for_against'][1]
        row['injuries'] += len(game['injuries'])
        row['suspended'] += len(game['suspended'])
        row['rotations'] += sum(change.get('reason') == 'rotation' for change in game['changes'])
        if game.get('plan') == 'B':
            row['plan_b_games'] += 1
            row['plan_b_points'] += points
        row['fixtures'].append({'date': game['date'], 'away': game['away'], 'opponent': game['opponent_name'],
                                'score': [own, other], 'plan': game.get('plan', 'A'),
                                'stronger': game.get('stronger_opponent', False)})
    return row


# t de Student 95% bicaudal para 1 a 19 graus de liberdade
T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
       2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093]


def spread(values):
    count = len(values)
    mean = sum(values) / count
    if count < 3:           # com 2 temporadas a margem não diz nada
        return {'n': count, 'mean': mean, 'margin': None}
    variance = sum((v - mean) ** 2 for v in values) / (count - 1)
    return {'n': count, 'mean': mean, 'margin': T95[count - 2] * math.sqrt(variance / count)}


def status(data_folder, key=None):
    with LOCK:
        if STATE and key in (None, STATE['id']):
            state = json.loads(json.dumps(STATE))
        else:
            root = Path(data_folder)/'seasons'
            saved = sorted(root.glob('*/estado.json'), key=lambda p: p.stat().st_mtime, reverse=True)
            saved = [p for p in saved if key in (None, p.parent.name)]
            if not saved:
                return {'status': 'none'}
            state = _read(saved[0])
            if state['status'] == 'running':
                state['status'] = 'interrupted'
    folder = Path(state.pop('folder'))
    finished = {}
    for item in state['simulations']:
        try:
            season = _read(folder/item['name']/'season.json')
        except (OSError, ValueError):
            continue
        item['planned'] = season['planned']
        item['already'] = season.get('already')
        item['summary'] = _summary(season)
        if season['complete']:
            finished.setdefault(item['group'], {})[item['number']] = item['summary']
    state['averages'] = {group: {field: spread([row[field] for row in rows.values()])
                                 for field in ('points', 'wins', 'draws', 'losses', 'gf', 'ga', 'injuries', 'suspended')}
                         for group, rows in finished.items()}
    both = sorted(set(finished.get('A', {})) & set(finished.get('AB', {})))
    if both:
        state['gain'] = spread([finished['AB'][n]['points'] - finished['A'][n]['points'] for n in both])
    state['rule_label'] = RULES[state['rule']]
    return state
