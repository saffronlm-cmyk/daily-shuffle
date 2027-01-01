#!/usr/bin/env python3
"""
Check the output of sort_ingredients.py. Exits non-zero if any check fails.

  python3 scripts/check_sorted_ingredients.py recipes_dump.json sorted_ingredients.json

With no arguments it runs only the worked examples in ingredient_cases.json, which need no
recipe data. These checks share no maths with the sorter where it matters: conversions
and number reading are done again here from scratch.
"""
import csv, functools, json, os, re, sys, unicodedata
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sort_ingredients as S

HERE = os.path.dirname(os.path.abspath(__file__)); fails = 0; rules = S.Rules()
def report(name, bad, total=None, show=15):
    global fails
    print(f"{'PASS' if not bad else 'FAIL'}  {name}" + (f' ({total} checked)' if total is not None else '') + (f': {len(bad)} wrong' if bad else ''))
    for b in bad[:show]: print('        ', b)
    fails += bool(bad)

# ---- reading the original again, without the sorter's own code or its mapping table
MEAN = json.load(open(os.path.join(HERE, 'ingredient_meanings.json'), encoding='utf-8'))
@functools.lru_cache(None)
def nw(s):
    """Plain words: no accents, no capitals, singular."""
    s = unicodedata.normalize('NFKD', re.sub('[¼½¾⅓⅔⅛⅜⅝⅞]', ' ', s.lower())).encode('ascii', 'ignore').decode().replace("'", '')
    s = re.sub(r'(?<=\d)(?=[a-z])', ' ', s); out = []
    for w in re.findall(r'[a-z]+|\d+', s):
        for a, b in ((r'(?<=..)ies$', 'y'), (r'(?<=..)oes$', 'o'), (r'(ch|sh)es$', r'\1'), (r'(lea|loa|hal)ves$', r'\1f'), (r'(?<=[a-z]{2}[a-rt-z])s$', '')):
            n = re.sub(a, b, w)
            if n != w: w = n; break
        out.append(w)
    return tuple(out)
SAME = {nw(k)[0]: {w for v in vs for w in nw(v)} for k, vs in MEAN['same_word'].items()}
CALLED = {k: [' '.join(nw(v)) for v in vs] for k, vs in MEAN['also_called'].items()}
ASSUMED = {k: set(nw(v)) for k, v in MEAN['assumed'].items()}
def unjustified(ing, original):
    """Words in the ingredient's name that nothing in the recipe's own line supports."""
    o = nw(original); have = set(o); joined = ' ' + ' '.join(o) + ' '
    if any(f' {p} ' in joined for p in CALLED.get(ing, [])): return []
    return [w for w in nw(ing) if w not in have and not SAME.get(w, set()) & have and w not in ASSUMED.get(ing, ())]
def explained(ing, original):
    """Words of the original that the ingredient's name accounts for."""
    o = nw(original); joined = ' ' + ' '.join(o) + ' '; out = set(nw(ing))
    for w in nw(ing): out |= SAME.get(w, set())
    for p in CALLED.get(ing, []):
        if f' {p} ' in joined: out |= set(p.split())
    return out

# ---- worked examples
def shown(rec):
    if rec['status'] == 'not_an_ingredient': return None
    if 'ingredient' not in rec: return f"? not known: {rec['phrase']}"
    return ('? ' if rec['status'] == 'question' else '') + rec['display_text']
cases = json.load(open(os.path.join(HERE, 'ingredient_cases.json'), encoding='utf-8')); bad = []
for label, line, want in cases:
    got = [x for x in map(shown, S.sort_line(line, rules)) if x]
    if got != want: bad.append(f'[{label}] {line!r}: got {got}, wanted {want}')
report('Worked examples give the known right answer', bad, len(cases), 60)

bad = []; weights = json.load(open(os.path.join(HERE, 'ingredient_weight_cases.json'), encoding='utf-8'))
for line, want in weights:
    g = S.sort_line(line, rules)[0].get('grams')
    if g is None or abs(g - want) > .02 * want + .05: bad.append(f'{line!r}: weighed {g}, wanted {want}')
report('Worked weights give the known right answer', bad, len(weights))

# ---- mapping table
names = rules.names; bad = [a for a, m in rules.mapping.items() if m['ingredient'] not in names]
report('Every wording points to one ingredient that exists', bad, len(rules.mapping))
forms = defaultdict(set)
for n in names.values():
    for f in (n['singular'], n['plural'], n['measured']): forms[re.sub(r'[^a-z]', '', re.sub(r'(ies|es|s)\b', '', f.lower()))].add(n['ingredient'])
report('No ingredient appears under two names', [sorted(v) for v in forms.values() if len(v) > 1], len(names))
bad = [n['ingredient'] for n in names.values() if n['ingredient'][:1].isupper() and n['ingredient'].split()[0].lower() in {'red', 'fresh', 'dried', 'large', 'garlic', 'onion'}]
CAPITALS = set("Himalayan Sichuan Aleppo Urfa Thai Chinese Italian MSG Shin Ramyun Persian Asian Tenderstem Cheddar Parmesan Grana Padano Stilton Mexican Greek Worcestershire Tabasco Frank's RedHot Nando's Perinaise BBQ Dijon American Kewpie Miracle Whip Shaoxing Parma Argentine Kaizen Biscoff Milkybar Milkybars Tennis Fairlife".split())
for n in names.values():
    for f in ('singular', 'plural', 'measured'):
        bad += [n[f] for w in n[f].split() if w != w.lower() and w not in CAPITALS]
report('Names are lower case apart from the agreed list', sorted(set(bad)), len(names))

if len(sys.argv) > 2:
    dump = json.load(open(sys.argv[1], encoding='utf-8')); out = json.load(open(sys.argv[2], encoding='utf-8'))
    recs = [r for r in out if 'ingredient' in r]
    src = {(a, b, c): S.item_text(i) for a, b, c, _, i in dump}; got = defaultdict(list)
    for r in out: got[r['recipe_id'], r['section_no'], r['line_no']].append(r)
    report('Every original line is accounted for, none extra', [k for k in src if k not in got] + [k for k in got if k not in src] + [k for k in src if any(r['original_text'] != src[k] for r in got[k])], len(src))
    report('No repeated rows', [k for k, v in got.items() if len({r['part'] for r in v}) != len(v)], len(out))
    report('Every line is settled or marked as a question', [r['original_text'] for r in out if r['status'] not in ('settled', 'question', 'not_an_ingredient') or (r['status'] == 'question' and not r['question'])], len(out))
    report('Every wording is recognised', [(r['original_text'], r['question']) for r in out if r['status'] == 'question' and 'ingredient' not in r], len(out))
    same = defaultdict(set)
    for k, v in got.items(): same[src[k]].add(json.dumps([r.get('display_text') for r in sorted(v, key=lambda r: r['part'])]))
    report('The same wording always gives the same answer', [k for k, v in same.items() if len(v) > 1], len(same))

    # ---- every number and every meaningful word survives
    UF = {'¼': 1/4, '½': 1/2, '¾': 3/4, '⅓': 1/3, '⅔': 2/3, '⅛': 1/8, '⅜': 3/8, '⅝': 5/8, '⅞': 7/8, '⅙': 1/6, '⅚': 5/6}
    def numbers(s):
        s = S.clean(s).replace('×', ' x '); vals = []
        s = re.sub(r'(\d+) and (?=[¼½¾])', r'\1 ', s)
        for m in re.finditer(r'(\d+)\s*([¼½¾⅓⅔⅛⅜⅝⅞⅙⅚])|(\d+)\s+(\d+)\s*/\s*(\d+)|(\d+)\s*/\s*(\d+)|([¼½¾⅓⅔⅛⅜⅝⅞⅙⅚])|(\d*\.?\d+)', s):
            g = m.groups()
            vals.append(int(g[0]) + UF[g[1]] if g[0] else int(g[2]) + int(g[3]) / int(g[4]) if g[2] else int(g[5]) / int(g[6]) if g[5] and int(g[6]) else UF[g[7]] if g[7] else float(g[8] or 0))
        return vals
    def held(r):
        v = [r['qty'], r['qty_min'], r['qty_max'], r['pack_qty']] + [x for a in r['alt_measures'] for x in (a['qty'], a['min'], a['max'])] + [a['qty'] for a in r['alternatives']]
        v += [q for q, _ in r['compound'] or []]
        words = ' '.join(r['state'] + r['kind'] + r['prep'] + [a['text'] + ' ' + ' '.join(a['notes']) + ' ' + (a['why'] or '') for a in r['alternatives']] + [r['ingredient']])
        return [x for x in v if x is not None] + numbers(words), words
    bad = []; n = 0
    for k, v in got.items():
        rs = [r for r in v if 'ingredient' in r]
        if not rs: continue
        have = [x for r in rs for x in held(r)[0]]; n += 1
        lost = [x for x in numbers(src[k]) if not any(abs(x - h) <= .011 * max(1, abs(x)) for h in have)]
        if any(r.get('question') for r in rs): lost = [x for x in lost if x not in numbers(' '.join(r['question'] or '' for r in rs))]
        text = ' '.join(r['display_text'] for r in rs)
        if 'fat-free' in text: lost = [x for x in lost if x != 0]          # 0% fat = fat-free
        if 'five spice' in text: lost = [x for x in lost if x != 5]
        if lost: bad.append((src[k], lost, [r['display_text'] for r in rs]))
    seen = set(); bad = [b for b in bad if not (b[0] in seen or seen.add(b[0]))]
    report('Every number in the original survives', bad, n, 80)

    STOP = set('''a an and or of the to for with in from into your you my i if as at on it its is are be this that each plus extra about approx approximately
      around roughly some few little bit more use used using sub choice other any optional optionally serve serving serves servings taste garnish garnishing topping toppings top
      season seasoning needed desired half couple one two three four x so ish worth when such eg e g etc total whole piece pieces only size sized but'''.split())
    # The result's own fields are the only evidence. (The sorter's note of the original wording, `phrase`, does not count:
    # it repeats the line, so a wrong ingredient used to pass.)
    DROPPED = {w for x in MEAN['may_be_dropped'] for w in nw(x)} | {w for x in STOP for w in nw(x)}
    UNITLIKE = {w for u in list(S.UNITS) + list(S.LOOSE_OF) for w in nw(u)}
    MEANS = {'juice': 'juiced', 'zest': 'zested', 'big': 'large', 'med': 'medium', 'flat': 'level', 'pittec': 'pitted', 'alt': 'sweetener', 'veg': 'vegetable',
             'df': 'dairy', 'drizzling': 'drizzle', 'per': 'portion', 'than': 'less', 'minced': 'mince', 'precooked': 'cooked', 'cook': 'cooking', 'mix': 'mixed', 'coating': 'coat', 'dusting': 'dust', 'substitute': 'free', 'lowcarb': 'carb', 'tresh': 'fresh', 'canned': 'tinned', 'weight': 'dry', 'heaping': 'heaped', 'ish': 'about'}
    bad = []; wrong = []
    for k, v in got.items():
        rs = [r for r in v if 'ingredient' in r]
        if not rs: continue
        o = src[k]; have = set()
        for r in rs:
            have |= set(nw(r['display_text'] + ' ' + held(r)[1]))
            for i in [r['ingredient']] + [a['ingredient'] for a in r['alternatives'] if a['ingredient']]:
                have |= explained(i, o) | {w for x in MEAN['may_be_dropped_with'].get(i, []) for w in nw(x)}
                u = unjustified(i, o)
                if u: wrong.append((o, i, 'not in the original: ' + ' '.join(u)))
        lost = [w for w in nw(o) if not w.isdigit() and len(w) > 1 and w not in have and w not in DROPPED and w not in UNITLIKE and not (w in MEANS and MEANS[w] in have)
                and not any(len(w) > 4 and h[:len(w) - 2] == w[:-2] and len(h) > 4 for h in have)]
        if lost: bad.append((o, lost, [r['display_text'] for r in rs]))
    once = lambda b: sorted({json.dumps(x, ensure_ascii=False): x for x in b}.values(), key=str)
    report('Every ingredient is justified by the words of its own line', once(wrong), len(recs), 60)
    report('Every meaningful word survives', once(bad), len(got), 200)

    # ---- amounts stay with their units, read again here
    UNIT = {'g': 'g', 'gram': 'g', 'grams': 'g', 'kg': 'kg', 'ml': 'ml', 'l': 'l', 'litre': 'l', 'litres': 'l', 'liter': 'l', 'oz': 'oz', 'ounce': 'oz', 'ounces': 'oz', 'lb': 'lb', 'lbs': 'lb', 'pound': 'lb', 'pounds': 'lb',
            'tsp': 'tsp', 'tsps': 'tsp', 'teaspoon': 'tsp', 'teaspoons': 'tsp', 'tbsp': 'tbsp', 'tbsps': 'tbsp', 'tb': 'tbsp', 'tosp': 'tbsp', 'tbs': 'tbsp', 'tablespoon': 'tbsp', 'tablespoons': 'tbsp',
            'cup': 'cup', 'cups': 'cup', 'clove': 'clove', 'cloves': 'clove', 'tin': 'tin', 'tins': 'tin', 'can': 'tin', 'cans': 'tin'}
    NUM = r'(?:\d+\s*[¼½¾⅓⅔⅛⅜⅝⅞]|\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|[¼½¾⅓⅔⅛⅜⅝⅞]|\d*\.?\d+)'
    def pairs(s):
        out = []
        for m in re.finditer(rf'({NUM})(?:\s*(?:-|–|to)\s*({NUM}))?\s*(?:x\s*)?(?:(?:very\s+)?(?:heaped|heaping|level|flat|rounded|scant)\s+)?([a-z]+)\b', re.sub(r'(\d+) and (?=[¼½¾])', r'\1 ', S.clean(s).lower())):
            if m[3] in UNIT: out += [(numbers(x)[0], UNIT[m[3]]) for x in m.groups()[:2] if x]
        return out
    VAGUE = {'handful': 'handful', 'pinch': 'pinch', 'dash': 'dash', 'splash': 'splash', 'drizzle': 'drizzle', 'dollop': 'dollop', 'squeeze': 'squeeze', 'bunch': 'bunch'}
    bad = []; n = 0
    for k, v in got.items():
        rs = [r for r in v if 'ingredient' in r]
        if not rs: continue
        have = set()
        for r in rs:
            have |= {(q, r['unit']) for q in (r['qty'], r['qty_min'], r['qty_max'])} | {(q, u) for q, u in r['compound'] or []} | {(r['pack_qty'], r['pack_unit'])}
            have |= {(a[f], a['unit']) for a in r['alt_measures'] for f in ('qty', 'min', 'max')} | {(a['qty'], a['unit']) for a in r['alternatives']}
            have |= set(pairs(held(r)[1]))
        words = ' '.join(r['display_text'] for r in rs).lower()
        for q, u in pairs(src[k]):
            n += 1
            if u == 'clove' and any(r['ingredient'] == 'cloves' for r in rs): continue      # the spice
            if not any(h is not None and hu == u and abs(h - q) <= .011 * max(1, q) for h, hu in have): bad.append((src[k], f'{q:g} {u}', [r['display_text'] for r in rs]))
        bad += [(src[k], w, [r['display_text'] for r in rs]) for w in VAGUE if re.search(rf'\b{w}', src[k], re.I) and w not in words]
    report('Every amount keeps its own unit', once(bad), n, 60)
    bad = [(r['original_text'], r['qty']) for r in recs if r['qty_min'] is not None and abs(r['qty'] - (r['qty_min'] + r['qty_max']) / 2) > .6 * (r['unit'] == 'g') + .001]
    report('Every range is counted at its midpoint', bad, sum(r['qty_min'] is not None for r in recs))

    # ---- alternatives and states are in the right place
    listed = set(MEAN['or_is_not_an_ingredient_choice'])
    bad = [(src[k], [r['display_text'] for r in v if 'ingredient' in r]) for k, v in got.items() if re.search(r'\bor\b|\bsub\b|[a-z]\s*/\s*[a-z]', src[k], re.I)
           and not any(r.get('alternatives') for r in v) and src[k] not in listed]
    report('Every "or", "sub" or "/" is an alternative, or has been read and listed', once(bad), len(got), 100)
    STATE = r'(?:pre-?)?(cooked|uncooked|dried|dry|raw|frozen)'
    bad = [(r['original_text'], p) for r in recs for p in r['prep'] if re.fullmatch(STATE + r'(?: (?:and|weight)\b.*)?', p, re.I)]
    report('Cooked, dried, raw and frozen are never filed as instructions', once(bad), len(recs))

    # Words that change what you would buy must never vanish into the ingredient unseen.
    KEY = 'ground smoked dried frozen tinned canned light dark low fat sodium sugar gluten vegan cooked raw toasted lean unsweetened unsalted'.split(); bad = []
    for k, v in got.items():
        rs = [r for r in v if 'ingredient' in r]; text = ' '.join(r['display_text'] for r in rs).lower()
        for w in KEY:
            if re.search(rf'\b{w}\b', src[k].lower()) and w not in text and not any(t in text for t in {'ground': ['mince', 'cinnamon', 'cumin', 'turmeric'], 'canned': ['tin', 'jalapeño'], 'gluten': ['gluten-free'], 'low': ['light'], 'fat': ['light']}.get(w, [])): bad.append((w, src[k], text))
    report('Words that change what you buy are kept', bad, len(got), 40)

    # Meaning, not just wording: "optional", ranges and "or" must land in their own field.
    bad = [src[k] for k, v in got.items() if re.search(r'\boptional', src[k], re.I) and any('ingredient' in r and not r['optional'] for r in v)]
    report('Everything marked optional is recorded as optional', sorted(set(bad)), len(got))
    N = r'(?:\d+\s*)?[¼½¾⅓⅔⅛]|\d+\s*/\s*\d+|\d+(?:\.\d+)?'
    bad = [src[k] for k, v in got.items() if re.match(rf'\s*~?(?:{N})\s*[-–]\s*(?:{N})', src[k]) and not any(r.get('qty_min') for r in v)]
    report('Every range keeps both ends', sorted(set(bad)), len(got))

    # ---- display
    bad = []
    for r in recs:
        d = r['display_text']; head = d.split(';')[0].split(',')[0]
        if r['unit'] not in S.METRIC and re.match(r'(?:about )?\d*\.\d', head): bad.append(('decimal', d))
        if 'None' in d or '  ' in d or not d.strip(): bad.append(('broken', d))
        if d[0].isupper() and d.split()[0].strip(',;') not in CAPITALS: bad.append(('capital', d))
        if r['qty'] is not None and r['unit'] is None and not r['compound']:
            nm = names[r['ingredient']]; w = nm['singular'] if r['qty'] <= 1 else nm['plural']
            if w not in head: bad.append(('plural', d))
        if r['unit'] in ('cup', 'clove', 'tin') and r['qty'] and (r['unit'] + 's' in re.split(r'[(,;]', d)[0]) != (r['qty'] > 1) and not r['compound'] and r['ingredient'] != 'cloves': bad.append(('unit plural', d))
    report('Written form: lower case, plurals, small fractions', sorted(set(bad)), len(recs))
    units = set(S.UNITS.values()) | set(S.LOOSE) | {None}
    report('Only agreed units and purposes are used', [r['original_text'] for r in recs if r['unit'] not in units or r['purpose'] not in {None, *(l for _, l in S.PURPOSE)}], len(recs))

    # ---- conversions, worked out again
    bad = []; near = set(); n = 0
    for r in recs:
        for a in r['alt_measures']:
            if a['unit'] in ('lb', 'oz') and r['unit'] in ('g', 'ml', 'kg') and a is r['alt_measures'][0]:
                n += 1; want = a['qty'] * ({'lb': 16, 'oz': 1}[a['unit']]) * (29.5735 if r['unit'] == 'ml' else 28.3495)
                have = r['qty'] * (1000 if r['unit'] == 'kg' else 1)
                (bad.append if abs(have - want) > .15 * want else near.add if abs(have - want) > .05 * want else (lambda x: 0))((r['original_text'], f'recipe says {have:g}, conversion gives {want:.0f}'))
        if r['grams_source'] == 'stated' and r['unit'] in ('g', 'kg'):
            n += 1
            if abs(r['grams'] - r['qty'] * (1000 if r['unit'] == 'kg' else 1)) > .01: bad.append((r['original_text'], r['grams']))
    report("Metric figures agree with a fresh conversion", sorted(set(bad)), n)

    print(f"READ  Recipes whose own metric figure is rounded (theirs is kept): {len(near)}"); [print('        ', x) for x in sorted(near)]

    # ---- background weights, against figures from outside this project
    fam = defaultdict(set)
    for m in rules.mapping.values(): fam[m['ingredient']].add(m['family'])
    report('Every row has the family its ingredient belongs to', [(r['original_text'], r['family']) for r in recs if r['family'] not in fam[r['ingredient']]], len(recs))
    def metric(s): return [q * {'g': 1, 'kg': 1000, 'ml': 1, 'l': 1000}[u] for q, u in pairs(s) if u in ('g', 'kg', 'ml', 'l')]
    bad = []; n = 0
    for r in recs:
        if r['grams_source'] != 'stated': continue
        n += 1; m = metric(r['original_text'])
        m += [(a + b) / 2 for a, b in zip(m, m[1:])]
        if not any(.65 * x * c <= r['grams'] <= 1.5 * x * c and (r['unit'] not in ('g', 'kg') or abs(x - r['grams']) < .6) for x in m for c in {1, r['qty'] if r['unit'] not in S.METRIC and r['qty'] else 1}): bad.append((r['original_text'], r['grams']))
    report('A weight called "stated" really is stated in the recipe', bad, n)
    # Defaults Saffron approved in quantity-normalisation-plan.md, restated here so a slip in the sorter shows up.
    EACH = {'handful': 30, 'splash': 15, 'pinch': .3, 'dash': .5, 'clove': 5}; bad = []; planned = set()
    for i, r in enumerate(recs):
        if r['grams_source'] != 'estimated' or r['alt_measures']: continue
        size = {'small': .7, 'large': 1.4}.get(r['size'], 1); prep = ' '.join(r['prep']); want = None
        if r['qty'] and r['unit'] in EACH: want = r['qty'] * EACH[r['unit']] * (size if r['unit'] != 'clove' else 1)
        elif r['qty'] and r['unit'] is None and r['ingredient'] in ('lemon', 'lime') and prep in ('juiced', 'zested', 'zested and juiced'):
            want = r['qty'] * size * {'lemon': (45, 6), 'lime': (30, 4)}[r['ingredient']][prep == 'zested'] if 'and' not in prep else r['qty'] * size * {'lemon': 51, 'lime': 34}[r['ingredient']]
        elif r['qty'] is None and r['unit'] is None and r['ingredient'] in ('salt', 'black pepper'): want = {'salt': 1, 'black pepper': .5}[r['ingredient']]
        elif r['qty'] is None and r['unit'] is None and r['family'] in ('herbs', 'seeds', 'onion') and (r['purpose'] in ('to garnish', 'to serve', 'to top') or r['optional']): want = 5
        if want: planned.add(i)
        if want and abs(r['grams'] - want) > .02 * want: bad.append((r['original_text'], r['grams'], f'agreed {want:g}'))
    report('Vague amounts use the weights agreed in the plan', sorted(set(bad)), len(planned))
    REF = {(x['ingredient'], x['measure']): float(x['grams']) for x in csv.DictReader(open(os.path.join(HERE, 'weight_reference.csv'), encoding='utf-8'))}
    ML = {'tsp': 5, 'tbsp': 15, 'cup': 250}; bad = []; hit = set(); todo = 0; bounds = []; peers = defaultdict(list)
    SIZE = {'heaped': 1.5, 'very heaped': 1.5, 'rounded': 1.5, 'scant': .85, 'small': .7, 'large': 1.4, 'extra large': 1.6}
    for n, r in enumerate(recs):
        if r['grams'] is None or r['grams_source'] == 'stated': continue
        todo += 1; u = r['unit'] or 'piece'; state = ' '.join(r['state'] + r['prep'])
        if r['compound'] or r['pack_qty'] or any(a['unit'] in ('g', 'kg', 'ml', 'l', 'oz', 'lb') for a in r['alt_measures']): continue
        per = r['grams'] / (r['qty'] or 1); factor = 1 if r['ingredient'] == 'egg' else SIZE.get(r['size'], 1) if u not in ML or 'heaped' in (r['size'] or '') or r['size'] in ('rounded', 'scant') else 1
        want = REF.get((r['ingredient'], u))
        if want is None and u in ML: want = next((REF[r['ingredient'], o] * ML[u] / ML[o] for o in ('tbsp', 'tsp', 'cup') if (r['ingredient'], o) in REF), None)
        if r['qty'] and want and not ('cooked' in state and 'rice' in r['ingredient']) and not (r['family'] in ('lemon', 'lime', 'orange', 'egg') and ('juice' in state or 'zest' in state)) and not (r['ingredient'] in ('mint', 'basil', 'Thai basil') and 'chopped' not in state):
            hit.add(n)
            if not .7 <= per / factor / want <= 1.3: bad.append((r['original_text'], f'{per / factor:.3g} g each, USDA {want:.3g} g'))
        if r['qty'] and u in ML and not .03 <= per / factor / ML[u] <= 1.5: bounds.append((r['original_text'], r['grams']))
        key = (r['ingredient'], u, r['size'], 'cooked' in state, 'juice' in state, 'zest' in state, 'drained' in state, r['qty'] is None and (r['purpose'], r['optional'], len(r['alt_measures'])), r['ingredient'] in ('mint', 'basil', 'Thai basil') and 'chopped' in state)
        peers[key].append((n, per, r['original_text']))
    report('Weights agree with USDA figures to within 30%', once(bad), len(hit), 60)
    report('No spoon or cup weighs less than feathers or more than syrup', once(bounds), todo)
    bad = []; paired = set()
    for v in peers.values():
        if len(v) < 2: continue
        paired |= {n for n, _, _ in v}; mid = sorted(p for _, p, _ in v)[len(v) // 2]
        bad += [(t, f'{p:.3g} g each, others {mid:.3g} g') for _, p, t in v if abs(p - mid) > .05 * mid]
    report('The same ingredient and measure always weighs the same', once(bad), len(paired))
    if os.environ.get('SHOW_UNCOMPARED'): print(*sorted({f"{r['display_text']} [{r['grams']:g}]" for n, r in enumerate(recs) if r['grams'] is not None and r['grams_source'] != 'stated' and n not in hit | paired | planned}), sep='\n')
    print(f'READ  Converted or estimated weights: {todo}. Compared with USDA: {len(hit)}. With the plan\'s agreed weights: {len(planned - hit)}. Only with matching rows: {len(paired - hit - planned)}. With nothing: {todo - len(hit | paired | planned)}')

    # ---- plausibility
    LIMIT = {'salt': 40, 'pepper': 15, 'spice': 25, 'spice mix': 80, 'herbs': 100, 'garlic': 120, 'oil': 550, 'baking': 30, 'vanilla': 25, 'fruit': 1100}
    odd = sorted({(r['original_text'], r['grams'], r['ingredient']) for r in recs if r['grams'] is not None and (r['grams'] > LIMIT.get(r['family'], 2100) or (r['unit'] is None and r['qty'] and r['family'] in ('fruit', 'vegetables', 'fish', 'chicken') and r['grams'] / r['qty'] < 2))})
    print(f'READ  Unusual amounts to look at by eye: {len(odd)}'); [print('        ', x) for x in odd[:40]]
    print('\nTotals:', len(src), 'lines,', len(recs), 'ingredient rows,', len({r['ingredient'] for r in recs}), 'ingredients,', dict(Counter(r['status'] for r in out)), 'weights', dict(Counter(r['grams_source'] for r in recs)))
print('\nALL CHECKS PASS' if not fails else f'\n{fails} CHECK(S) FAILED'); sys.exit(1 if fails else 0)
