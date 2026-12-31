#!/usr/bin/env python3
"""
Check the output of sort_ingredients.py. Exits non-zero if any check fails.

  python3 scripts/check_sorted_ingredients.py recipes_dump.json sorted_ingredients.json

With no arguments it runs only the worked examples in ingredient_cases.json, which need no
recipe data. These checks share no maths with the sorter where it matters: conversions
and number reading are done again here from scratch.
"""
import csv, json, os, re, sys
from collections import Counter, defaultdict
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sort_ingredients as S

HERE = os.path.dirname(os.path.abspath(__file__)); fails = 0; rules = S.Rules()
def report(name, bad, total=None, show=15):
    global fails
    print(f"{'PASS' if not bad else 'FAIL'}  {name}" + (f' ({total} checked)' if total is not None else '') + (f': {len(bad)} wrong' if bad else ''))
    for b in bad[:show]: print('        ', b)
    fails += bool(bad)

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
    unit_words = set(S.UNITS) | set(S.LOOSE_OF)
    stem = lambda w: re.sub(r'(ies|es|s|ed|d|ing|y)$', '', w)
    word = lambda s: re.findall(r"[a-zé%ñûç']+", re.sub(r'(?<=\d)(?:g|ml|kg|oz|cm|mm|l|lb)\b', ' ', S.clean(s).lower()))
    alias_words = defaultdict(set)
    for a, m in rules.mapping.items(): alias_words[m['ingredient']] |= {stem(w) for w in word(a)}
    BRAND = {stem(w) for w in word("ttd free soul alpro eleat two chicks frank's sainsbury's organic nush flora leggosau ser yai")}
    # The same meaning in the agreed wording. Anything not listed here has to appear in the result.
    MEANS = {'juice': 'juiced', 'big': 'large', 'med': 'medium', 'flat': 'level', 'tosp': 'tbsp', 'pittec': 'pitted', 'alt': 'sweetener',
             'veg': 'vegetable', 'gf': 'gluten-free', 'drizzling': 'drizzle', 'minced': 'mince', 'per': 'portion', 'than': 'less'}
    lost_by_line = {}
    for k, v in got.items():
        rs = [r for r in v if 'ingredient' in r]
        if not rs: continue
        have = set()
        for r in rs:
            have |= {stem(w) for w in word(r['display_text'] + ' ' + held(r)[1] + ' ' + (r.get('phrase') or ''))} 
            for i in [r['ingredient']] + [a['ingredient'] for a in r['alternatives'] if a['ingredient']]: have |= alias_words[i] if r['decided_by'] == 'ai' else {stem(w) for w in word(i)}
        lost = [w for w in word(src[k]) if w not in STOP and w not in unit_words and stem(w) not in have and stem(w) not in BRAND and len(w) > 1
                and not (w in MEANS and MEANS[w] in ' '.join(r['display_text'] for r in rs))]
        if lost: lost_by_line[src[k]] = (lost, [r['display_text'] for r in rs])
    report('Every meaningful word survives', [(k, *v) for k, v in lost_by_line.items()], len(got), 200)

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
    bad = [src[k] for k, v in got.items() if re.search(r'\(or |\bsub ', src[k], re.I) and not any(r.get('alternatives') for r in v)]
    print(f'READ  Lines with "or" or "sub" in brackets and no alternative recorded: {len(set(bad))}'); [print('        ', x) for x in sorted(set(bad))]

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

    # ---- plausibility
    LIMIT = {'salt': 40, 'pepper': 15, 'spice': 25, 'spice mix': 80, 'herbs': 100, 'garlic': 120, 'oil': 550, 'baking': 30, 'vanilla': 25, 'fruit': 1100}
    odd = sorted({(r['original_text'], r['grams'], r['ingredient']) for r in recs if r['grams'] is not None and (r['grams'] > LIMIT.get(r['family'], 2100) or (r['unit'] is None and r['qty'] and r['family'] in ('fruit', 'vegetables', 'fish', 'chicken') and r['grams'] / r['qty'] < 2))})
    print(f'READ  Unusual amounts to look at by eye: {len(odd)}'); [print('        ', x) for x in odd[:40]]
    print('\nTotals:', len(src), 'lines,', len(recs), 'ingredient rows,', len({r['ingredient'] for r in recs}), 'ingredients,', dict(Counter(r['status'] for r in out)), 'weights', dict(Counter(r['grams_source'] for r in recs)))
print('\nALL CHECKS PASS' if not fails else f'\n{fails} CHECK(S) FAILED'); sys.exit(1 if fails else 0)
