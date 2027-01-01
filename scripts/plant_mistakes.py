#!/usr/bin/env python3
"""
Does check_sorted_ingredients.py notice mistakes? Puts one deliberate mistake at a time into a
copy of the sorted data, runs every check, and counts how many are caught.

  python3 scripts/plant_mistakes.py recipes_dump.json sorted_ingredients.json [--each 20] [--seed 5]

Nothing is changed: the spoiled copies live in a temporary folder. Takes about a minute.
The first group spoils one line (and its exact repeats). The second spoils every row of one
ingredient and measure, which is what a wrong rule or a wrong table entry does. Use a new
--seed after changing a check, so that it is not judged on the lines it was written against.
"""
import argparse, collections, copy, json, os, random, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import sort_ingredients as E
ap = argparse.ArgumentParser(); ap.add_argument('dump'); ap.add_argument('data'); ap.add_argument('--each', type=int, default=20); ap.add_argument('--seed', type=int, default=5)
A = ap.parse_args(); base = json.load(open(A.data, encoding='utf-8')); rules = E.Rules(); TMP = tempfile.gettempdir()

def redraw(r): r['display_text'] = E.display(r, rules.names)
def rename(to, family):
    def f(r):
        if r['ingredient'] != to: r['ingredient'], r['family'] = to, family; redraw(r)
    return f
def near(r):
    """The likely kind of mix-up: another ingredient of the same family."""
    same = sorted({m['ingredient'] for m in rules.mapping.values() if m['family'] == r['family']} - {r['ingredient']})
    if same: r['ingredient'] = same[len(r['ingredient']) * 7 % len(same)]; redraw(r)
def unit(r): r['unit'] = 'tsp' if r['unit'] == 'tbsp' else 'tbsp'; redraw(r)
def put(**kw):
    def f(r): r.update({k: v(r) if callable(v) else v for k, v in kw.items()}); redraw(r)
    return f
def move_state(r): r['state'], r['prep'] = [], r['prep'] + r['state']; redraw(r)
def bury(r): r['alternatives'], r['prep'] = [], r['prep'] + ['or ' + a['text'] for a in r['alternatives']]; redraw(r)
dry = lambda r: set(r['state']) & {'cooked', 'dried', 'dry'}
guess = lambda r: r['grams'] and r['grams_source'] != 'stated'
ONE = [('Amount doubled', put(qty=lambda r: r['qty'] * 2), lambda r: r['qty'] and not r['qty_min'] and not r['compound']),
       ('tsp and tbsp swapped', unit, lambda r: r['unit'] in ('tsp', 'tbsp')),
       ('Wrong ingredient (leek)', rename('leek', 'vegetables'), lambda r: r['decided_by'] == 'rule' and r['ingredient'] != 'leek'),
       ('Wrong ingredient, on a line settled by reading', rename('leek', 'vegetables'), lambda r: r['decided_by'] == 'ai' and r['ingredient'] != 'leek'),
       ('Similar ingredient from the same family', near, lambda r: len({m['ingredient'] for m in rules.mapping.values() if m['family'] == r['family']}) > 1),
       ('"Cooked" or "dried" dropped', put(state=[]), dry),
       ('"Cooked" or "dried" filed as an instruction', move_state, dry),
       ('Alternative buried in a note', bury, lambda r: r['alternatives']),
       ('Range counted at its low end', put(qty=lambda r: r['qty_min']), lambda r: r['qty_min']),
       ('Wrong family', put(family='oil'), lambda r: r['family'] != 'oil'),
       ('Estimate labelled as stated by the recipe', put(grams_source='stated'), lambda r: r['grams_source'] == 'estimated'),
       ('Background weight three times too big', put(grams=lambda r: r['grams'] * 3), guess)]
ALL = [('Weight three times too big, for every row of an ingredient', put(grams=lambda r: r['grams'] * 3), guess),
       ('Weight half again too big, for every row of an ingredient', put(grams=lambda r: r['grams'] * 1.5), guess),
       ('Similar ingredient, for every row of an ingredient', near, ONE[4][2])]
T = [(n, f, c, 0) for n, f, c in ONE] + [(n, f, c, 1) for n, f, c in ALL]
key = lambda r: (r.get('ingredient'), r.get('unit'))

def one(job):
    k, i = job; name, fn, c, every = T[k]; d = copy.deepcopy(base)
    for j, r in enumerate(base):
        if 'ingredient' in r and (key(r) == key(base[i]) and c(r) if every else r['original_text'] == base[i]['original_text'] and r['part'] == base[i]['part']): fn(d[j])
    path = os.path.join(TMP, f'planted_{os.getpid()}.json'); json.dump(d, open(path, 'w', encoding='utf-8'), ensure_ascii=False)
    p = subprocess.run([sys.executable, os.path.join(HERE, 'check_sorted_ingredients.py'), A.dump, path], capture_output=True, text=True)
    if 'Totals' not in p.stdout and 'FAIL' not in p.stdout: raise SystemExit('the checker stopped: ' + p.stderr[-800:])
    os.remove(path)
    return k, i, [l[6:].split(' (')[0] for l in p.stdout.split('\n') if l.startswith('FAIL')]

if __name__ == '__main__':
    jobs = []
    for k, (_, _, c, _) in enumerate(T):
        random.seed(A.seed * 100 + k); ok = [i for i, r in enumerate(base) if 'ingredient' in r and c(r)]; jobs += [(k, i) for i in random.sample(ok, min(A.each, len(ok)))]
    hit = collections.Counter(); why = collections.defaultdict(collections.Counter); missed = collections.defaultdict(list); n = collections.Counter(k for k, _ in jobs)
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        for k, i, f in ex.map(one, jobs):
            hit[k] += bool(f); why[k].update(f)
            if not f: missed[k].append(base[i]['display_text'])
    for k in range(len(T)):
        print(f'{hit[k]:3d} of {n[k]:<3d} {T[k][0]}')
        if missed[k]: print('           missed:', ' | '.join(missed[k][:8]))
    print(f'\n{sum(hit.values())} of {len(jobs)} caught')
