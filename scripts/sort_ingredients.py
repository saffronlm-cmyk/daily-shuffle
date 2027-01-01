#!/usr/bin/env python3
"""
Sort recipe ingredient lines into structured fields (Part A of the Supabase move).

  python3 scripts/sort_ingredients.py recipes_dump.json --out sorted_ingredients.json

Input : JSON list of [recipe_id, section_no, line_no, section_title, item], where item
        is a raw `ingredient_sections` entry (string, or {qty,unit,name,note}).
Output: one record per INGREDIENT (a line naming two ingredients gives two records).

How it works, in order:
  1. ingredient-line-decisions.json - whole lines settled by reading them.
  2. Rules in this file             - amounts, units, sizes, notes.
  3. ingredient-mapping.csv         - whatever name is left -> one ingredient.
Anything that reaches the end unmatched gets status "question"; it is never guessed.

Offline, stdlib only. Gram weights reuse scripts/normalise_quantities.py, so the locked
rules (UK 250 ml cup, 5 g garnish, range midpoint) live in one place.
"""
import argparse, csv, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import normalise_quantities as nq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MAPPING = os.path.join(ROOT, 'ingredient-mapping.csv')
NAMES = os.path.join(ROOT, 'ingredient-names.csv')
DECISIONS = os.path.join(ROOT, 'ingredient-line-decisions.json')

UF = '¼½¾⅓⅔⅛⅜⅝⅞⅕⅖⅗⅘⅙⅚'
NUM = rf'(?:\d+\s*[{UF}]|\d+\s+\d+\s*/\s*\d+|\d+\s*/\s*\d+|[{UF}]|\d+(?:\.\d+)?|\.\d+)'
UNITS = {  # spelling -> agreed unit
    'g': 'g', 'gram': 'g', 'grams': 'g', 'gr': 'g', 'kg': 'kg', 'ml': 'ml', 'l': 'l', 'litre': 'l',
    'litres': 'l', 'liter': 'l', 'liters': 'l', 'tsp': 'tsp', 'tsps': 'tsp', 'teaspoon': 'tsp',
    'teaspoons': 'tsp', 'tbsp': 'tbsp', 'tbsps': 'tbsp', 'tbs': 'tbsp', 'tb': 'tbsp',
    'tablespoon': 'tbsp', 'tablespoons': 'tbsp', 'cup': 'cup', 'cups': 'cup', 'oz': 'oz',
    'ounce': 'oz', 'ounces': 'oz', 'lb': 'lb', 'lbs': 'lb', 'pound': 'lb', 'pounds': 'lb',
    'cm': 'cm', 'inch': 'inch', 'inches': 'inch',
}
# Loose measures: singular -> accepted spellings. Kept as units, singular/plural on display.
LOOSE = {
    'pinch': 'pinch|pinches|pinche', 'dash': 'dash|dashes', 'handful': 'handful|handfuls',
    'splash': 'splash|splashes', 'drizzle': 'drizzle|drizzles', 'sprinkle': 'sprinkle|sprinkles|sprinkling',
    'knob': 'knob|knobs', 'bunch': 'bunch|bunches', 'sprig': 'sprig|sprigs', 'scoop': 'scoop|scoops',
    'slice': 'slice|slices', 'sheet': 'sheet|sheets', 'stalk': 'stalk|stalks', 'stem': 'stem|stems',
    'stick': 'stick|sticks', 'tin': 'tin|tins|can|cans', 'pack': 'pack|packs|packet|packets|package|packages|pkg',
    'jar': 'jar|jars', 'block': 'block|blocks', 'head': 'head|heads', 'bag': 'bag|bags', 'bulb': 'bulb|bulbs',
    'piece': 'piece|pieces', 'serving': 'serving|servings|serve|serves', 'batch': 'batch|batches',
    'drop': 'drop|drops', 'square': 'square|squares', 'punnet': 'punnet|punnets', 'squeeze': 'squeeze|squeezes',
    'dollop': 'dollop|dollops', 'cube': 'cube|cubes', 'bottle': 'bottle|bottles', 'fillet': 'fillet|fillets',
    'ball': 'ball|balls', 'shot': 'shot|shots', 'strip': 'strip|strips', 'rasher': 'rasher|rashers',
    'wedge': 'wedge|wedges', 'sachet': 'sachet|sachets', 'spray': 'spray|sprays', 'stack': 'stack|stacks',
    'clove': 'clove|cloves', 'spear': 'spear|spears', 'leaf': 'leaf|leaves', 'box': 'box|boxes', 'pot': 'pot|pots',
    'tub': 'tub|tubs', 'pouch': 'pouch|pouches', 'pint': 'pint|pints', 'crack': 'crack|cracks', 'second': 'second|seconds', 'nest': 'nest|nests', 'bowl': 'bowl|bowls',
}
LOOSE_OF = {w: k for k, v in LOOSE.items() for w in v.split('|')}
VAGUE = {'pinch', 'dash', 'handful', 'splash', 'drizzle', 'sprinkle', 'knob', 'squeeze', 'dollop', 'drop', 'crack'}
MASS = {'g': 1, 'kg': 1000, 'oz': 28.35, 'lb': 453.6}
VOL = {'ml': 1, 'l': 1000}
SIZE_WORDS = ('extra large', 'very large', 'medium-large', 'small-medium', 'large', 'medium', 'small', 'big',
              'tiny', 'heaped', 'heaping', 'very heaped', 'generous', 'rounded', 'level', 'scant', 'packed',
              'thumb-sized', 'bite-sized', 'bite-size', 'jumbo', 'thick', 'thin', 'med', 'huge', 'loosely packed')
SIZE = r'(?:' + '|'.join(sorted(map(re.escape, SIZE_WORDS), key=len, reverse=True)) + r')'
SIZE_FIX = {'med': 'medium', 'big': 'large', 'heaping': 'heaped', 'bite-size': 'bite-sized', 'huge': 'extra large'}
WORDNUM = {'a': 1, 'an': 1, 'one': 1, 'two': 2, 'three': 3, 'four': 4, 'half': .5, 'half a': .5, 'half an': .5,
           'a couple': 2, 'a couple of': 2, 'couple of': 2}
APPROX = r'(?:approximately|approx\.?|about|around|roughly|~|≈|circa)'
ADV = r'(?:(?:very |quite )?(?:finely|roughly|thinly|thickly|coarsely|freshly|lightly|well|super|gently|loosely|pre-?)[ -]?)'
PREP = (r'(?:chopped|sliced|diced|minced|grated|crushed|peeled|cubed|halved|quartered|shredded|mashed|beaten|'
        r'softened|melted|toasted|torn|julienned|squeezed|cracked|crumbled|drained|rinsed|deseeded|trimmed|'
        r'steamed|pitted|pressed|zested|juiced|deveined|destalked|washed|whisked|warmed|chilled|cooled|'
        r'pureed|puréed|flaked|blended|soaked|sieved|sifted|shaved|spiralised|smashed|bashed|bruised|sautéed|sauteed|'
        r'boiled|hard-boiled|soft-boiled|poached|fried|roasted)')
STATE_LEAD = r'(?:cooked|uncooked|raw|cold|warm|hot|boiling|leftover|room temperature|ripe|overripe|fresh)'
PURPOSE = [
    (r'(?:,? ?(?:adjust )?(?:or )?to (?:your )?taste|(?:adjusted )?to preference|to season(?: to taste)?|for seasoning|as needed|as desired|if needed)', 'to taste'),
    (r'(?:to|for) (?:garnish|garnishing|decorate)|as garnish|garnish', 'to garnish'),
    (r'(?:to|for|when) (?:serve|serving)(?: with)?|on the side', 'to serve'),
    (r'(?:for|as|to)(?: a| the)? (?:topping|top|toppings)|on top', 'to top'),
    (r'(?:for|to) (?:coat|coating)', 'to coat'), (r'(?:for|to) (?:drizzle|drizzling)', 'to drizzle'),
    (r'(?:for|to) (?:dust|dusting)', 'to dust'), (r'(?:for|to) (?:sprinkle|sprinkling)', 'to sprinkle'),
    (r'(?:for|to) (?:frying|fry)', 'for frying'),
    (r'(?:for|to) (?:the )?(?:cooking|cook|greasing|grease|saut[eé]ing|the pan|pan|brushing|brush|roasting|searing)(?: with| the pan)?', 'for cooking'),
]

def frac(tok):
    tok = tok.strip()
    if tok.startswith('.'): tok = '0' + tok
    return nq._frac_token(tok)

def clean(s):
    s = s.replace('\u00a0', ' ').replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"').replace('⁄', '/')
    return re.sub(r'\s+', ' ', s).strip()

def item_text(item):
    if isinstance(item, str): return item
    q = item.get('qty'); parts = []
    if q not in (None, ''):
        parts.append(str(int(q)) if isinstance(q, (int, float)) and float(q).is_integer() else str(q))
    if item.get('unit') not in (None, '', 'each', 'x'): parts.append(str(item['unit']))
    parts.append(str(item.get('name') or ''))
    s = ' '.join(parts).strip()
    return s + (f" ({item['note']})" if item.get('note') else '')

def take_amount(s):
    """-> (qty, lo, hi, rest). Ranges give the midpoint and keep both ends."""
    m = re.match(rf'\s*({NUM})(?:\s*(?:-|–|—|to)\s*({NUM}))?\s*', s)
    if m:
        a = frac(m.group(1)); b = frac(m.group(2)) if m.group(2) else None
        if b is not None and b > a: return (a + b) / 2, a, b, s[m.end():]
        if b is not None: return a, None, None, s[m.end(1):].lstrip()
        return a, None, None, s[m.end():]
    m = re.match(r"\s*(half an?|half|a couple of|a couple|couple of|one|two|three|four|an|a)\s+(?!few|little|bit|generous few)(?=\S)", s, re.I)
    if m: return WORDNUM[m.group(1).lower()], None, None, s[m.end():]
    return None, None, None, s

def take_unit(s):
    m = re.match(r'([a-z]+)\b\.?\s*', s, re.I)
    if m and m.group(1).lower() == 'in': return ('inch', s[m.end():]) if not s[m.end():] else (None, s)
    if m and m.group(1).lower() in UNITS: return UNITS[m.group(1).lower()], s[m.end():]
    m = re.match(r'"\s*', s)
    if m: return 'inch', s[m.end():]
    return None, s

def blank():
    return dict(qty=None, qty_min=None, qty_max=None, unit=None, pack_qty=None, pack_unit=None, alt=[], size=None,
                state=[], prep=[], alternatives=[], optional=False, purpose=None, flags=[], approx=False, each=False)

def parse_measure(s):
    """A whole string that is just a measurement: '~150g', '½ cup', '10oz each'."""
    t = re.sub(rf'^{APPROX}\s*', '', s.strip(), flags=re.I); about = t != s.strip()
    t = re.sub(r'^(?:in )?total ', '', t)
    q, lo, hi, rest = take_amount(t)
    if q is None: return None
    msize = re.match(rf'({SIZE})\s+', rest, re.I)
    if msize: rest = rest[msize.end():]
    u, rest = take_unit(rest)
    if not u:
        w = rest.split(' ')[0].lower()
        if w in LOOSE_OF and w not in ('piece', 'pieces'): u, rest = LOOSE_OF[w], rest[len(w):].strip()
    each = bool(re.match(r'(?:each|per \w+)\b', rest.strip()))
    rest = re.sub(r'^\s*(?:each|in total|total|ish|per \w+)\b', '', rest).strip()
    if u and not rest: return dict(qty=q, min=lo, max=hi, unit=u, each=each, approx=about, size=msize.group(1).lower() if msize else None)
    return None

def note_piece(p, r):
    """File one comma- or bracket-separated note under the right heading."""
    p = p.strip(' ,;.-–—')
    if not p: return
    if re.fullmatch(r'\(?(?:very )?(?:optional(?:ly)?)\)?', p, re.I): r['optional'] = True; return
    m = re.match(r'(?:but )?optional(?:ly)?[ ,:;.…-]+(.*)', p, re.I) or re.match(r'(.*?)[ ,;-]+optional$', p, re.I)
    if m: r['optional'] = True; return note_piece(m.group(1), r)
    ms = [parse_measure(x) for x in re.split(r'(?<=[a-z)])\s*/\s*(?=[~\d' + UF + r'].*[a-z])', p)]
    if all(ms): r['alt'] += ms; return
    m = re.match(r'(?:or|sub(?:stitute)?(?: with| for)?|alternatively|can use|swap for)[ :]+(.*)', p, re.I)
    if m and not re.match(r'(?:to taste|more|less|until|as)\b', m.group(1), re.I): r['alternatives'].append(m.group(1)); return
    m = re.fullmatch(r'(cooked|dried|frozen) and (\w+)', p, re.I)            # "cooked and mashed" is a state and an instruction
    if m: r['state'].append(m.group(1).lower()); p = m.group(2)
    if re.fullmatch(r'dry weight', p, re.I): p = 'dry'
    if re.fullmatch(r'(juice and zest|zest and juice)', p, re.I): p = 'zested and juiced'
    if re.fullmatch(r'pre-?cooked', p, re.I): r['state'].append('pre-cooked'); return
    if re.match(r'plus (?:extra|more)\b', p, re.I): r['prep'].append(p); return   # only the extra is for garnish, not the whole amount
    for pat, lab in PURPOSE:
        if re.fullmatch(pat, p, re.I) and not r['purpose']: r['purpose'] = lab; return
    m = re.match(r'(.*\S)\s+(?:to|for) garnish$', p, re.I)
    if m and not r['purpose']: r['purpose'] = 'to garnish'; return note_piece(m.group(1), r)
    if re.fullmatch(SIZE, p, re.I) and not r['size']: r['size'] = SIZE_FIX.get(p.lower(), p.lower()); return
    if re.fullmatch(r'(?:cooked|uncooked|raw|frozen|fresh|dried|dry|drained|drained weight|leftover|cold|warm|hot|ripe|defrosted|thawed|canned|tinned)', p, re.I):
        r['state'].append(p.lower()); return
    r['prep'].append(p)

def parse_line(raw):
    """Rules only: returns (fields, leftover name phrase)."""
    r = blank(); s = clean(raw)
    # brackets first
    def br(m): note_brackets.append(m.group(1)); return ' ' if s[m.end():m.end()+1] != ',' else ''
    note_brackets = []
    s0 = s
    while True:
        s2 = re.sub(r'\(([^()]*)\)', lambda m: (note_brackets.append(m.group(1)), ' ')[1], s0)
        if s2 == s0: break
        s0 = s2
    s = re.sub(r'\s+,', ',', re.sub(r'\s+', ' ', s0)).strip()
    m = re.match(r'(optional|to serve|to garnish|to top|garnish|topping|toppings)\s*:\s*', s, re.I)
    if m:
        note_piece(m.group(1) if m.group(1).lower() not in ('topping', 'toppings') else 'to top', r); s = s[m.end():]
    m = re.match(rf'{APPROX}\s*(?=[\d{UF}])', s, re.I)
    if m: r['approx'] = True; s = s[m.end():]
    s = re.sub(r'^(?:optional)\s+', lambda m: r.update(optional=True) or '', s, flags=re.I)
    # juice / zest of N fruit
    m = re.match(rf'(?:the )?(?:(fresh|freshly squeezed|a squeeze of) )?(juice and zest|zest and juice|juice & zest|zest & juice|juice|zest)(?: and (?:juice|zest))? (?:of|from) (.*)$', s, re.I)
    if m:
        kind = m.group(2).lower().replace('&', 'and')
        s = m.group(3)
        r['prep'].append({'juice': 'juiced', 'zest': 'zested'}.get(kind, 'zested and juiced'))
    # multiplier: 4 x 5oz tins ...
    m = re.match(rf'({NUM})\s*[x×]\s*({NUM})\s*(g|kg|ml|oz|lb)\b\s*', s, re.I)
    if m:
        r['qty'] = frac(m.group(1)); r['pack_qty'] = frac(m.group(2)); r['pack_unit'] = m.group(3).lower(); s = s[m.end():]
    else:
        q, lo, hi, s = take_amount(s)
        r.update(qty=q, qty_min=lo, qty_max=hi)
        if q is not None:
            m = re.match(r'\+\s+(?!\d)', s)
            if m: r['prep'].append('or more'); s = s[m.end():]
            if q < 1: s = re.sub(r'^(?:of )?an?\s+', '', s, flags=re.I)
        s = re.sub(r'^[x×]\s+(?=\D)', '', s)
        if q is None:
            m = re.match(r'(g|ml|kg|tbsp|tsp|cup|tb)\s+(?=[a-z])', s, re.I)
            if m: r['flags'].append('stray_unit'); r['stray'] = m.group(1); s = s[m.end():]
    def size_lead(s):
        m = re.match(rf'((?:(?:a few|few)\s+)?{SIZE}(?:[ -]to[ -]{SIZE})?)\s+(?=\S)', s, re.I)
        if m:
            w = m.group(1).lower(); w = SIZE_FIX.get(w, w); s = s[m.end():]
            if r['size']: r['prep'].append(w)
            else: r['size'] = w
        return s
    s = size_lead(s)
    u, s = take_unit(s) if r['qty'] is not None and not r['pack_qty'] else (None, s)
    if u:
        r['unit'] = u
        m = re.match(r'\+\s*(?=[a-z])', s, re.I)
        if m: r['prep'].append('or more'); s = s[m.end():]
    # second amount: "1/2 cup, 1 tbsp X", "60g / 1/4 cup X", "1 cup + 2 tbsp X"
    if u:
        m = re.match(rf'(?:heaped\s+)?(?:/|=|or|\|)\s*((?:{APPROX}\s*)?{NUM}(?:\s*[-–]\s*{NUM})?)\s*([a-z]+)\b\s*', s, re.I)
        if m and m.group(2).lower() in UNITS:
            pm = parse_measure(m.group(1) + ' ' + m.group(2))
            if pm: r['alt'].append(pm); s = s[m.end():]
        m = re.match(rf'(?:\+|plus|and|,|&)?\s*({NUM})\s*(tbsps?|tsps?|tablespoons?|teaspoons?|cups?|oz|ml|g)\b\s*(?=\S)', s, re.I)
        if m:
            u2 = UNITS[m.group(2).lower()]; q2 = frac(m.group(1)); ml = {'tsp': 5, 'tbsp': 15, 'cup': 250, 'ml': 1}
            if u in ml and u2 in ml:
                r['compound'] = [[r['qty'], u], [q2, u2]]; r['qty'] = r['qty'] + q2 * ml[u2] / ml[u]; s = s[m.end():]
            elif u == 'lb' and u2 == 'oz':
                r['compound'] = [[r['qty'], u], [q2, u2]]; r['qty'] += q2 / 16; s = s[m.end():]
        m = re.match(r'each\b(?: of)?[: ]*', s, re.I)
        if m: r['each'] = True; s = s[m.end():]
    elif re.match(r'each\b[: ]*', s, re.I) and r['qty'] is not None: s = re.sub(r'^each\b[: ]*', '', s, flags=re.I)
    s = re.sub(r'^of\s+(?:the\s+)?', '', s, flags=re.I); s = size_lead(s)
    # loose measures: "pinch of", "cloves", "tins", also "400g tin tomatoes", "a few sprigs of"
    m = re.match(r'(?:(a few|few|some|a little|a bit of)\s+)', s, re.I)
    if m: r['size'] = {'few': 'a few'}.get(m.group(1).lower(), m.group(1).lower().replace(' of', '')); s = s[m.end():]
    if m and re.match(r'generous (?=pinch|dash|splash)', s, re.I): r['size'] += ' generous'; s = s[9:]
    m = re.match(r'(light|good|little|nice)\s+(?=(?:drizzle|crack|splash|pinch|handful|squeeze|dash|knob)\b)', s, re.I)
    if m: r['size'] = m.group(1).lower(); s = s[m.end():]
    m = re.match(r'([a-z]+)\b\s*(?:/pinch)?(?:of\s+)?(?=\S)', s, re.I)
    if m and m.group(1).lower() in LOOSE_OF and not re.match(r'(?:stem broccoli|block chocolate)', s, re.I):
        lu = LOOSE_OF[m.group(1).lower()]
        if not r['unit']: r['unit'] = lu
        elif lu == 'piece' and r['unit'] in ('cm', 'inch'): pass
        else: r['pack_qty'], r['pack_unit'], r['qty'], r['unit'] = r['qty'], r['unit'], 1, lu
        if r['qty'] is None:
            r['qty'] = 1; r['flags'].append('implied_one')
            if lu in VAGUE and m.group(1).lower().endswith('es') and not r['size'] and lu != m.group(1).lower(): r['size'] = 'a few'
        s = s[m.end():]; s = size_lead(s)
        m = re.match(r'each\b(?: of)?[: ]*', s, re.I)
        if m: r['each'] = True; s = s[m.end():]
    s = re.sub(r'^(?:worth )?of\s+', '', s, flags=re.I)
    # after the name: split on commas / dashes / semicolons
    parts = re.split(r'\s*(?:,|;| - | – | — |—)\s*', s)
    name, tail = parts[0], parts[1:]
    # a leading adjective with a comma after it ("boneless, skinless chicken")
    while tail and re.fullmatch(rf'(?:{ADV})?(?:{PREP}|boneless|skinless|lean|fresh|ripe|raw|cooked|firm)', name.strip(), re.I):
        r['prep'].append(name.strip()); name, tail = tail[0], tail[1:]
    for b in note_brackets:
        pcs = [b] if re.match(r'(?:or|sub)\b', b, re.I) else re.split(r'\s*[,;]\s*', b)
        for p in pcs: note_piece(p, r)
    k = 0
    while k < len(tail):
        if re.match(r'(?:or|sub)\b', tail[k], re.I): note_piece(', '.join(tail[k:]), r); break
        note_piece(tail[k], r); k += 1
    # trailing purpose without a comma
    changed = True
    while changed:
        changed = False
        if re.search(r'\s+optional(?:ly)?$', name, re.I): name = re.sub(r'\s+optional(?:ly)?$', '', name, flags=re.I); r['optional'] = True; changed = True
        for pat, lab in PURPOSE:
            m = re.search(rf'\s+(?:{pat})$', name, re.I)
            if m: r['purpose'] = r['purpose'] or lab; name = name[:m.start()]; changed = True
    m = re.match(r'(.*?)\s+or\s+(.*)$', name, re.I)
    if m: r['alternatives'].insert(0, m.group(2)); name = m.group(1)
    elif '/' in name and not re.search(r'\d/\d|half/half', name):
        a, b = name.split('/', 1); r['alternatives'].insert(0, b.strip()); name = a.strip(); r['flags'].append('slash')
    # leading prep and state words
    while True:
        m = re.match(rf'((?:{ADV})?{PREP})\s+(?:and |& )?(?=\S)', name, re.I)
        if m and not re.match(r'(?:roasted red pepper|crushed tomato|chopped tomato|fried onion|fried shallot|toasted sesame oil|roasted peanut|shredded wheat|crushed chilli|fried garlic|roasted seaweed|crumbled seaweed|roasted garlic granules)', name, re.I):
            r['prep'].append(m.group(1).strip()); name = name[m.end():]; continue
        m = re.match(rf'({STATE_LEAD})\s+(?:and |& )?(?=\S)', name, re.I)
        if m and not re.match(r'(?:hot sauce|hot honey|hot chocolate|hot chilli|hot paprika|hot.smoked|cold brew|cold.pressed|fresh start|hot pepper|raw cacao|hot dog)', name, re.I):
            r['state'].append(m.group(1).lower()); name = name[m.end():]; continue
        n2 = size_lead(name)
        if n2 != name: name = n2; continue
        break
    m = re.search(rf'\s+((?:{ADV})?{PREP})$', name, re.I)
    if m: r['prep'].append(m.group(1)); name = name[:m.start()]
    m = re.match(r'(.*\S)\s+of (?:your )?choice$', name, re.I)
    if m: name = m.group(1); r['flags'].append('any_kind')
    r['prep'] = [p for p in r['prep'] if p]
    return r, re.sub(r'\s+', ' ', name).strip(' .,;:-').lower()

def load_mapping(path=MAPPING):
    out = {}
    if os.path.exists(path):
        for x in csv.DictReader(open(path, encoding='utf-8')):
            k = x['alias'].lower()
            if k in out: raise SystemExit(f'mapping: "{k}" appears twice')
            out[k] = x
    return out

# ------------------------------------------------------------------ names
def load_names(path=NAMES):
    return {x['ingredient']: x for x in csv.DictReader(open(path, encoding='utf-8'))}

class Rules:
    def __init__(self):
        self.mapping, self.names = load_mapping(), load_names()
        self.decisions = json.load(open(DECISIONS, encoding='utf-8')) if os.path.exists(DECISIONS) else {}

PART_NOTE = {'leaf': 'leaves', 'stalk': 'stalks', 'stem': 'stems', 'sprig': 'sprigs', 'wedge': 'wedges', 'slice': 'sliced', 'clove': 'cloves'}
SPOONS = {'tsp', 'tbsp', 'cup'}
# These units read best after the ingredient: "3 garlic cloves", not "3 cloves garlic".
AFTER = {'clove', 'stalk', 'stem', 'leaf', 'wedge', 'rasher', 'spear'}

def resolve(r, name, rules):
    """Leftover name phrase -> ingredient, applying anything the mapping says the wording implies."""
    if name == 'pepper' and r['qty'] is not None and not r['unit']: name = 'bell pepper'
    if name in ('peppers',): name = 'bell pepper'
    m = rules.mapping.get(name)
    if not m: return None
    for ann in filter(None, (m.get('adds') or '').split(' | ')):
        k, v = ann.split(':', 1)
        if k == 'unit':
            if r['qty'] is not None and not r['unit']: r['unit'] = v
            elif r['unit'] != v: r['prep'].append(PART_NOTE.get(v, v))
        elif k == 'state': r['state'].append(v)
        elif k == 'part': r['prep'].append(v)
        elif k == 'prep': r['prep'].append(v)
        elif k == 'note': r.setdefault('kind', []).extend(x.strip() for x in v.split(';'))
    return m['ingredient']

ALT_REASON = r'[ ,]+(?:((?:to (?:keep|make|serve)|for (?:gf|a )|if |with \d|depending) ?.*))$'
def split_alternatives(texts, rules, main):
    """'yoghurt or soya yoghurt to keep DF' -> structured options; the same thing under another name is dropped."""
    out, seen = [], {main}
    for text in texts:
        text = text.strip(); why = None
        m = re.search(ALT_REASON, text, re.I)
        if m: why = m.group(1); text = text[:m.start()]
        bits = re.split(r'\s+or\s+|\s*/\s*(?!\d)|\s*,\s*(?:or\s+)?', text)
        parsed = []
        for b in bits:
            b = re.sub(r'^(?:use|with|sub)\s+', '', b.strip(), flags=re.I)
            if not b: continue
            r, n = parse_line(b); ing = resolve(r, n, rules)
            if ing: parsed.append((ing, r, b))
            elif parsed: parsed[-1][1]['prep'].append(b)       # a comma note on the option before it
            else: parsed.append((None, r, b))
        for ing, r, b in parsed:
            if ing and ing in seen and r['qty'] is None: continue
            seen.add(ing)
            out.append(dict(ingredient=ing, text=b, qty=r['qty'], unit=r['unit'], notes=r.get('kind', []) + r['state'] + r['prep'], why=why))
    return out

# ------------------------------------------------------------------ grams
# Corrections to the broad density classes in normalise_quantities.py (g per tsp, tbsp, cup).
DENSE = {
    'protein powder': (2.5, 7.5, 120), 'peanut butter powder': (2, 6, 100), 'cottage cheese': (5, 15, 240),
    'ricotta': (5, 15, 246), 'breadcrumbs': (2.5, 7, 110), 'panko breadcrumbs': (1.5, 4, 60),
    'desiccated coconut': (2, 5.5, 90), 'coconut flakes': (1, 4, 60), 'bean sprouts': (2, 6, 100),
    'garlic': (5, 15, 140), 'garlic paste': (5, 15, 250), 'ginger paste': (5, 15, 250), 'garlic and ginger paste': (5, 15, 250),
    'ginger': (2, 6, 100), 'vegetables': (3, 9, 150), 'collagen': (2.5, 7, 110), 'icing sugar': (2.6, 8, 135),
    'sugar-free ketchup': (5, 16, 260), 'cream cheese': (5, 15, 240), 'light cream cheese': (5, 15, 240), 'vegan cream cheese': (5, 15, 240),
    'butter': (5, 14, 240), 'unsalted butter': (5, 14, 240), 'vegan butter': (5, 14, 240), 'quinoa': (4, 12, 180),
    'chives': (1, 3, 45), 'spring onion': (2, 6, 100), 'granola': (2.5, 7.5, 120),
    'coriander': (.4, 1, 20), 'basil': (.4, 1.5, 25), 'mint': (.4, 1.5, 25), 'parsley': (.5, 3, 50), 'dill': (.3, 1, 15),
    'Thai basil': (.4, 1.5, 25), 'baking powder': (4.5, 14, 230), 'bicarbonate of soda': (5, 15, 240),
}
HERB, POWDER, LIQUID = (1, 3, 45), (2.5, 7.5, 120), (5, 15, 250)
DENSE.update({k: HERB for k in ('dried dill', 'dried rosemary', 'dried basil', 'dried parsley', 'dried mixed herbs', 'dried thyme', 'dried oregano')})
DENSE.update({k: (2, 6, 90) for k in ('coriander seeds', 'ground coriander', 'fennel seeds', 'cumin seeds', 'ground cloves', 'cloves')})
DENSE.update({k: POWDER for k in ('chicken stock powder', 'vegetable stock powder', 'stock powder', 'nutritional yeast', 'pumpkin spice granola', 'chickpea protein crunch')})
DENSE.update({k: LIQUID for k in ('egg white', 'liquid egg whites', 'chocolate protein shake', 'lemon extract', 'liquid smoke', 'jalapeño brine', 'apple sauce', 'ginger dressing')})
DENSE.update({'butternut squash': (3, 9, 150), 'sugar snap peas': (2, 6, 100), 'gelatine': (3, 9, 150), 'ground coffee': (2, 5, 85), 'instant coffee': (1, 3, 50),
              'salted spread': (5, 14, 240), 'lemon zest': (2, 6, 100), 'orange zest': (2, 6, 100), 'pico de gallo': (5, 15, 240), 'fresh turmeric': (2, 6, 100)})
# Corrected 2027-01-01 against USDA household weights (scripts/weight_reference.csv), cups scaled to 250 ml.
DENSE.update({
    'garlic': (2.8, 8.4, 144), 'garlic powder': (3.1, 9.7, 155), 'chilli flakes': (1.8, 5.3, 85), 'cayenne pepper': (1.8, 5.3, 85),
    'ground ginger': (1.8, 5.2, 85), 'turmeric': (3, 9.4, 150), 'dried basil': (.7, 2.1, 35), 'dried parsley': (.5, 1.6, 27),
    'dill': (.2, .6, 9.4), 'mint': (1.9, 5.7, 95), 'basil': (.9, 2.65, 44), 'Thai basil': (.9, 2.65, 44), 'jalapeño': (1.9, 5.7, 95),
    'chilli': (3, 9, 158), 'cucumber': (2.2, 6.5, 110), 'Persian cucumber': (2.2, 6.5, 110), 'celery': (2.1, 6.4, 107),
    'cabbage': (2, 6, 94), 'red cabbage': (2, 6, 94), 'coleslaw mix': (2, 6, 94), 'lettuce': (1, 3, 50), 'iceberg lettuce': (1.5, 4.5, 76),
    'broccoli': (2, 6, 96), 'sweet potato': (2.8, 8.4, 140), 'cherry tomato': (3, 9, 157), 'apple': (2.6, 8, 132), 'carrot': (2.7, 8, 135),
    'onion': (3.3, 10, 169), 'red onion': (3.3, 10, 169), 'medjool date': (3, 9, 155), 'feta': (3, 9.5, 158), 'gelatine': (2.4, 7, 112),
    'chickpea flour': (1.9, 5.8, 97), 'sweetcorn': (2.9, 8.6, 144), 'peas': (2.8, 8.5, 142), 'frozen peas': (2.8, 8.5, 142),
    'edamame': (3.3, 9.8, 164), 'black beans': (3.6, 11, 182), 'kimchi': (3.2, 9.5, 158),
    'chocolate chips': (3.6, 10.8, 180), 'dark chocolate chips': (3.6, 10.8, 180), 'dairy-free chocolate chips': (3.6, 10.8, 180),
    'lemongrass': (1.6, 4.8, 71), 'nutritional yeast': (1.7, 5, 80), 'chocolate peanut butter powder': (2, 6, 100), 'pancake and waffle mix': (2.6, 7.8, 130),
    'coconut flour': (2.4, 7, 118), 'tapioca flour': (2.5, 7.6, 127), 'Asian greens': (1.5, 4.5, 74), 'Chinese broccoli': (1.9, 5.6, 93), 'firm tofu': (5.3, 16, 266), 'adobo sauce': (5, 15, 250), 'clear rice wine': (5, 15, 250), 'crispy fried shallots': (1.3, 4, 60), 'dried dill': (1, 3.1, 50)})
COOKED_CUP = {'brown rice': 213, 'rice': 167, 'white rice': 167, 'jasmine rice': 167, 'sushi rice': 167}   # dry rice is 185
LEAF_CUP = {'mint': 25, 'basil': 25, 'Thai basil': 25}                   # whole leaves; chopped herbs pack down to about twice that or more
# Where the ingredient itself has no figure, its family usually does.
FAMILY_DENSE = {'sauces': (5.5, 16, 275), 'chilli oil': (4.5, 14, 227), 'curry paste': (5, 16, 263), 'nut butter': (5, 16, 263),
                'nuts': (2.5, 8, 130), 'sweetener': (4, 12, 200), 'herbs': (.5, 2, 30)}

PIECE = {'garlic': 50, 'cloves': .1, 'ginger': 15, 'broccoli': 350, 'cauliflower': 600, 'lettuce': 300, 'cabbage': 900,
         'white cabbage': 900, 'green cabbage': 900, 'red cabbage': 900, 'butternut squash': 1000, 'pumpkin': 2000,
         'Persian cucumber': 100, 'whole chicken': 1500, 'peach': 150, 'nectarine': 140, 'mango': 200, 'pitta': 60,
         'wholemeal pitta': 60, 'gluten-free pitta': 60, 'cardamom pod': .2, 'cinnamon stick': 3, 'white radish': 400,
         'almond': 1.2, 'cashew': 1.5, 'pecan': 2.5, 'walnut': 4, 'hazelnut': 1.4, 'macadamia': 2.5, 'pistachio': .7,
         'peanut': .8, 'medjool date': 18, 'beetroot': 80, 'celery': 40, 'radish': 8, 'olive': 4, 'egg yolk': 17,
         'chicken leg': 200, 'chicken drumstick': 100, 'bone-in chicken thigh': 130, 'king prawn': 12, 'prawn': 8,
         'Argentine red prawn': 15, 'orange': 130, 'chestnut mushroom': 15, 'shiitake mushroom': 15, 'oyster mushroom': 15,
         'digestive biscuit': 15, 'mini Tennis biscuit': 4, 'spring roll wrapper': 12, 'anchovy': 4, 'jalapeño': 15,
         'red chilli': 15, "bird's eye chilli": 2, 'pickled chilli': 5, 'pickled jalapeño': 3, 'Milkybar': 25,
         'corn cake': 7, 'corn thin': 6, 'peanut butter cup': 17, 'little gem lettuce': 90, 'sea bass fillet': 100, 'white fish fillet': 130,
         'mini chicken breast fillet': 45, 'soft roll': 60, 'bread roll': 60, 'flatbread': 80, 'chicken stock cube': 10, 'beef stock cube': 10,
         'stock cube': 10, 'fresh turmeric': 15, 'bok choy': 150, 'sun-dried tomato': 4, 'pickled onion': 15, 'flank steak': 700, 'tuna steak': 150,
         'chipotle pepper in adobo sauce': 12, 'raspberry': 5, 'flaxseed egg': 50, 'hot-smoked chilli salmon fillet': 100}
LOOSE_G = {'clove': 5, 'leaf': .5, 'stalk': 40, 'stem': 15, 'slice': 25, 'wedge': 10, 'rasher': 20, 'sheet': 3, 'scoop': 30,
           'shot': 30, 'square': 10, 'sprig': 2, 'squeeze': 5, 'dollop': 15, 'sprinkle': 2, 'drop': .05, 'crack': .1,
           'second': 1, 'spray': 1, 'spear': 20, 'nest': 60}
UNIT_ITEM = {('leaf', 'lettuce'): 10, ('leaf', 'little gem lettuce'): 5, ('leaf', 'romaine lettuce'): 15, ('stalk', 'spring onion'): 15,
             ('stem', 'spring onion'): 15, ('stalk', 'lemongrass'): 15, ('stalk', 'coriander'): 1, ('stem', 'coriander'): 1,
             ('stem', 'Chinese broccoli'): 40, ('slice', 'sourdough'): 50, ('slice', 'bread'): 40, ('slice', 'tomato'): 20,
             ('slice', 'cucumber'): 7, ('slice', 'ginger'): 3, ('bunch', 'spring onion'): 75, ('head', 'garlic'): 50, ('bulb', 'garlic'): 50,
             ('stick', 'cinnamon stick'): 3, ('leaf', 'kaffir lime leaf'): .2, ('sheet', 'nori'): 3, ('sheet', 'rice paper'): 8,
             ('stalk', 'leek'): 90, ('slice', 'lime'): 5, ('slice', 'lemon'): 7, ('slice', 'peach'): 15, ('fillet', 'salmon'): 130,
             ('pint', 'cherry tomato'): 300, ('stick', 'butter'): 113, ('stick', 'unsalted butter'): 113}
UNIT_ITEM.update({('bunch', 'Tenderstem broccoli'): 200, ('bunch', 'Chinese broccoli'): 200, ('bunch', 'lettuce'): 300})
PIECE.update({'Shin Ramyun noodles': 120, 'lemon zest': 6, 'lime zest': 4, 'orange zest': 10, 'crispy onions': 10, 'crispy fried shallots': 10, 'sun-dried tomato': 3})
EGG = {'small': 42, 'medium': 50, 'large': 60, 'extra large': 68}    # UK sizes, without the shell
# No amount given, and a real portion of food rather than a garnish: one person's helping, not the 5 g garnish default.
PORTION = [(r'\brice$', 180), (r'noodles$', 180), (r'quinoa|couscous', 180), (r'tortilla|wrap$', 45), (r'bread$', 50), (r'flatbread|naan', 80),
           (r'guacamole|houmous|hummus', 40), (r'^avocado$', 75), (r'^banana$', 59), (r'ice cream', 60), (r'broccoli', 80),
           (r'chips$(?<!chocolate chips)', 30), (r'crackers', 20), (r'^feta$', 30), (r'^cucumber$', 50), (r'^edamame$', 80), (r'^kimchi$', 30),
           (r'^bean sprouts$', 30), (r'berries$', 80), (r'chicken skin', 15), (r'mixed nuts|roasted peanuts', 15), (r'spread$', 15)]
TIN = {'tinned salmon': 170, 'water chestnuts': 140, 'bamboo shoots': 140}   # a usual UK tin, drained
NO_WEIGHT = {'chicken jus'}                                              # quantity-normalisation-plan.md 3.6.4
# What is left of a tin's printed weight once drained. Tuna, beans and chickpeas are always used drained.
DRAINED = [(r'chickpea|bean', .6, True), (r'tuna', .7, True), (r'salmon', .8, False), (r'palm', .55, False), (r'sweetcorn', .8, True)]
FLUID = {'milk', 'stock'}   # US recipes give these in fluid ounces
JUICE = {'lemon': 45, 'lime': 30, 'orange': 80}; ZEST = {'lemon': 6, 'lime': 4, 'orange': 10}

def density(ing, unit, family='', state=()):
    if unit == 'cup' and 'cooked' in ' '.join(state).split() and ing in COOKED_CUP: return COOKED_CUP[ing]
    if unit == 'cup' and ing in LEAF_CUP and not re.search('chopped|minced|packed', ' '.join(state)): return LEAF_CUP[ing]
    i = {'tsp': 0, 'tbsp': 1, 'cup': 2}[unit]
    for k in (ing, 'protein powder' if ing.endswith('protein powder') else None):
        if k in DENSE: return DENSE[k][i]
    if family in FAMILY_DENSE: return FAMILY_DENSE[family][i]
    cls = nq.classify(ing); v = nq.DENSITY[cls][unit] if cls else None
    return v if v is not None else nq.DENSITY['liquidfb' if nq._is_liquid(ing) else 'solidfb'][unit]

def to_grams(q, unit, ing, family='', state=()):
    if unit in MASS: return q * MASS[unit]
    if unit in VOL:
        cls = nq.classify(ing); return q * VOL[unit] * ((nq.DENSITY[cls]['mlden'] if cls else None) or 1)
    if unit in SPOONS: return q * density(ing, unit, family, state)
    return None

FAMILY_SERVING = {'sauces': 15, 'soy sauce': 15, 'vinegar': 15, 'chilli oil': 5, 'mayonnaise': 15, 'mustard': 5, 'cheese': 40, 'stock': 250, 'flour': 10}

def grams(r, ing, family=''):
    """Weight, with two corrections for tins: half of a 400 g tin is 200 g, and drained food weighs less than the tin."""
    if r['unit'] == 'tin' and r['qty'] and r['qty'] < 1:
        whole = [a for a in r['alt'] if a['unit'] in MASS and not a.get('approx') and not a.get('each')]
        if whole:                                                         # "1/2 tin (400g)": the bracket is the size of the tin
            a = whole[0]; r['alt'].remove(a); r['pack_qty'], r['pack_unit'] = a['qty'], a['unit']
    g, src = plain_grams(r, ing, family)
    if r['unit'] == 'tin' and g and not any(a.get('approx') for a in r['alt']) and (r['pack_qty'] or any(a['unit'] in MASS for a in r['alt'])):
        drained = any('drained' in x for x in r['state'] + r['prep'])
        for pat, left, always in DRAINED:
            if re.search(pat, ing) and (drained or always): return g * left, 'estimated'
    return g, src

def plain_grams(r, ing, family=''):
    """-> (grams, source). Order: stated weight, pack x size, converted measure, typical piece; else unresolved."""
    q, u = r['qty'], r['unit']
    if q is not None and u == 'oz' and family in FLUID: return q * 29.57 * to_grams(1, 'ml', ing), 'converted'
    if q is not None and u in ('g', 'kg'): return q * MASS[u], 'stated'
    if q is not None and u in VOL: return to_grams(q, u, ing), 'stated'
    if r['pack_qty'] and r['pack_unit'] in {**MASS, **VOL}:
        return (q or 1) * to_grams(r['pack_qty'], r['pack_unit'], ing), 'stated' if r['pack_unit'] in ('g', 'kg', 'ml', 'l') else 'converted'
    for a in sorted(r['alt'], key=lambda a: a['unit'] not in ('g', 'kg')):
        if a['unit'] in ('g', 'kg', 'ml', 'l'):
            return a['qty'] * (to_grams(1, a['unit'], ing)) * ((q or 1) if a.get('each') else 1), 'stated'
    if q is not None and u not in {**MASS, **VOL} and u not in SPOONS:
        for a in r['alt']:
            if a['unit'] in MASS: return a['qty'] * MASS[a['unit']] * ((q or 1) if a.get('each') else 1), 'converted'
    if q is None:
        if ing in NO_WEIGHT: return None, 'unresolved'
        if ing == 'garlic': return 10, 'estimated'
        if ing == 'Shin Ramyun noodles': return PIECE[ing], 'estimated'
        if u in ('dash', 'pinch'): return 3 * nq.VAGUE[u], 'estimated'    # "a few dashes"
        for a in r['alt']:                                                # "Sugar (a pinch)"
            if a['unit'] in nq.VAGUE: return a['qty'] * nq.VAGUE[a['unit']], 'estimated'
        if family in ('salt', 'pepper', 'spice', 'spice mix', 'seasoning', 'cinnamon', 'nutmeg', 'paprika', 'cumin', 'turmeric', 'chilli flakes', 'chilli powder') or ing.startswith('dried mixed') or ing in ('dried oregano', 'dried thyme'):
            return (1 if 'salt' in ing.lower() else .5), 'estimated'      # never the 5 g garnish default, which is for leaves and seeds
        if r['purpose'] in ('to garnish', 'to serve', 'to top') or r['optional']:
            return next((g for pat, g in PORTION if re.search(pat, ing)), 5), 'estimated'
        if ing in ('lemon zest', 'lime zest', 'orange zest', 'crispy onions', 'crispy fried shallots'): return PIECE[ing], 'estimated'
        if nq._is_seasoning(ing): return (1 if 'salt' in ing.lower() else .5), 'estimated'
        for a in r['alt']:
            if to_grams(1, a['unit'], ing): return a['qty'] * to_grams(1, a['unit'], ing), 'converted'
        g = FAMILY_SERVING.get(family) or nq.bare_serving(ing)[1] or min(PIECE.get(ing) or nq.count_grams(ing)[1] or 0, 150)
        return (g, 'estimated') if g else (None, 'unresolved')
    mult = {'heaped': 1.5, 'very heaped': 1.5, 'rounded': 1.5, 'scant': .85}.get(r['size'], 1)
    if u in MASS: return to_grams(q, u, ing), 'converted'
    if u in SPOONS:
        for a in r['alt']:
            if a['unit'] in MASS: return to_grams(a['qty'], a['unit'], ing), 'converted'
        return to_grams(q, u, ing, family, [x for x in r['state'] + r['prep'] if isinstance(x, str)]) * mult, 'converted'
    big = {'small': .7, 'large': 1.4, 'extra large': 1.6}.get(r['size'], 1)
    if u in ('cm', 'inch'): return q * (6 if u == 'cm' else 15), 'estimated'
    if u in ('tin',):
        if ing in TIN: return q * TIN[ing], 'estimated'
        w = 400 if re.search('coconut|tomato|passata', ing) else 240 if re.search('bean|chickpea|sweetcorn', ing) else 100 if re.search('tuna|salmon', ing) else 400
        return q * w, 'estimated'
    if u == 'serving' and ing.endswith('protein powder'): return q * 30, 'estimated'
    if (u, ing) in UNIT_ITEM: return q * UNIT_ITEM[u, ing] * big, 'estimated'
    if u in nq.VAGUE and u not in ('bunch',): return q * nq.VAGUE[u] * big, 'estimated'
    if u == 'bunch': return q * 30, 'estimated'
    if u in LOOSE_G: return q * LOOSE_G[u], 'estimated'
    if ing == 'egg' and u is None: return q * EGG.get(r['size'], 50), 'estimated'
    if u in (None, 'head', 'fillet', 'piece'):
        g = PIECE.get(ing) or nq.count_grams(ing)[1]
        if ing in JUICE and any('juiced' in p for p in r['prep']): g = JUICE[ing] + (ZEST[ing] if any('zested' in p for p in r['prep']) else 0)
        elif ing in ZEST and any('zested' in p for p in r['prep']): g = ZEST[ing]
        if g: return q * g * big, 'estimated'
    return None, 'unresolved'

# ------------------------------------------------------------------ display
GLYPH = [(1/8, '⅛'), (1/6, '⅙'), (1/4, '¼'), (1/3, '⅓'), (3/8, '⅜'), (1/2, '½'), (5/8, '⅝'), (2/3, '⅔'), (3/4, '¾'), (5/6, '⅚'), (7/8, '⅞')]
METRIC = {'g', 'kg', 'ml', 'l', 'cm'}
INVARIANT = {'g', 'kg', 'ml', 'l', 'cm', 'tsp', 'tbsp', 'oz', 'lb'}
PLURAL = {'leaf': 'leaves', 'bunch': 'bunches', 'pinch': 'pinches', 'dash': 'dashes', 'splash': 'splashes', 'batch': 'batches', 'inch': 'inches', 'box': 'boxes', 'pouch': 'pouches'}

def num(q, unit=None):
    """Metric as ordinary numbers; everything else as small fractions. None if no close fraction exists."""
    if unit in METRIC: 
        v = round(q, 2) if unit in ('kg', 'l') else round(q, 1) if q < 100 else round(q)
        return f'{v:g}'
    whole = int(q + 1e-9); f = q - whole
    if f < .02: return str(whole)
    if f > .98: return str(whole + 1)
    v, g = min(GLYPH, key=lambda x: abs(x[0] - f))
    return (str(whole) if whole else '') + g if abs(v - f) <= .02 else None

def unit_word(u, q):
    if u == 'l': return 'litre' if q is None or q <= 1 else 'litres'
    return u if u in INVARIANT or q is None or q <= 1 else PLURAL.get(u, u + 's')

def amount_text(q, lo, hi, unit):
    t = num(q, unit)
    span = f'{num(lo, unit)}-{num(hi, unit)}' if lo is not None else None
    if t is None: return (span if span and 'None' not in span else f'{q:.3g}'), None
    return t, span

def measure_text(a):
    t, span = amount_text(a['qty'], a.get('min'), a.get('max'), a['unit'])
    return ('about ' if a.get('approx') else '') + f"{span or t} " + (a['size'] + ' ' if a.get('size') else '') + unit_word(a['unit'], a['max'] or a['qty']) + (' each' if a.get('each') else '')

FEW = {'a few', 'some', 'a little', 'few', 'a few generous'}
def display(rec, names):
    n = names[rec['ingredient']]; q, u = rec['qty'], rec['unit']; bits = []; paren = []
    size = rec['size']; measure_size = size and u and u not in METRIC and u not in AFTER
    if rec['approx']: bits.append('about')
    if q is not None:
        if rec.get('compound'): t = ' + '.join(f'{num(a, b)} {unit_word(b, a)}' for a, b in rec['compound']); span = None
        else: t, span = amount_text(q, rec['qty_min'], rec['qty_max'], u)
        if span and span != t: paren.append(span)
        bits.append(t)
        if measure_size: bits.append(size)
        if u and u not in AFTER and not rec.get('compound'): bits.append(unit_word(u, q))
    elif size in FEW:
        bits.append(size)
        if u and u not in AFTER: bits.append(unit_word(u, 2))
    if size and not measure_size and size not in FEW: bits.append(size)
    if u in AFTER and (q is not None or size in FEW):
        w = n['singular'] if n['singular'].endswith(u) is False else n['singular'][:-len(u)].strip()
        bits += [w, unit_word(u, q if q is not None else 2)]
    elif q is None and u: bits.append(n['measured'])
    elif q is None: bits.append(n['plural'] if rec['plural_wording'] or size in ('a few', 'some') else n['singular'])
    elif u: bits.append(re.sub('^tinned ', '', n['measured']) if u == 'tin' else n['measured'])
    else: bits.append(n['singular'] if q <= 1 else n['plural'])
    s = ' '.join(bits)
    if rec['pack_qty']: paren.append(f"{num(rec['pack_qty'], rec['pack_unit'])} {rec['pack_unit']}" + (' each' if (q or 1) > 1 else ''))
    paren += [measure_text(a) for a in rec['alt_measures']]
    if paren: s += f" ({'; '.join(paren)})"
    notes = rec['state'] + rec['kind'] + rec['prep']
    if notes: s += ', ' + ', '.join(notes)
    if rec['any_kind']: s += ', any kind'
    if rec['purpose']: s += ', ' + rec['purpose']
    for i, a in enumerate(rec['alternatives']):
        t = a['ingredient'] or a['text']
        if a['ingredient']:
            nn = names[t]; t = nn['measured'] if a['unit'] or a['qty'] is None else nn['singular'] if a['qty'] <= 1 else nn['plural']
            if a['qty'] is not None:
                if a['unit'] in AFTER: t = f"{num(a['qty'])} {nn['singular']} {unit_word(a['unit'], a['qty'])}"
                else: t = f"{num(a['qty'], a['unit']) or round(a['qty'], 2)} " + (unit_word(a['unit'], a['qty']) + ' ' if a['unit'] else '') + t
        s += f"; or {t}" + (f" ({', '.join(a['notes'])})" if a['notes'] else '') + (f" {a['why']}" if a['why'] else '')
    if rec['optional']: s += ' (optional)'
    return s

# ------------------------------------------------------------------ one line -> records
def hidden_ingredients(r, ing, rules):
    """A note that is itself the name of a different ingredient: 'diced tomato, onion, and pickles'."""
    out = []
    for p in r['prep']:
        for b in re.split(r'\s+(?:and|&|\+|plus)\s+|\s*/\s*|^(?:and|&|\+|plus)\s+', p):
            if not b: continue
            f, nm = parse_line(b); other = rules.mapping.get(nm, {}).get('ingredient')
            if other and other != ing: out.append(other)
    return out

def tidy(xs, drop=()):
    out = []
    for x in xs:
        x = re.sub(r'\s+', ' ', x).strip(' .,;')
        x = re.sub(r'\bcm\b', 'cm', x, flags=re.I)
        if re.fullmatch(rf'(?:{ADV})?{PREP}', x, re.I): x = x.lower()
        if x and x.lower() not in [o.lower() for o in out] and x.lower() not in drop: out.append(x)
    return out

def sort_line(raw, rules, title=''):
    """One original line -> list of records (more than one if it names several ingredients)."""
    d = rules.decisions.get(clean(raw)); how = 'ai' if d else 'rule'
    if d and d.get('drop'): return [dict(original_text=raw, status='not_an_ingredient', why=d['why'])]
    reads = d['read_as'] if d else [raw]; qs = (d or {}).get('questions') or [''] * len(reads)
    return [sort_one(raw, t, q, how, rules, title, (d or {}).get('why')) for t, q in zip(reads, qs)]

def sort_one(raw, text, question, how, rules, title, why):
    r, name = parse_line(text)
    ing = resolve(r, name, rules)
    hidden = hidden_ingredients(r, ing, rules) if ing and how == 'rule' else []
    if hidden: question = question or f"Is this also an ingredient: {', '.join(hidden)}?"
    if r['each'] and how == 'rule' and r['prep']: question = question or 'Says "each": is this more than one ingredient?'
    if ing is None:
        return dict(original_text=raw, read_as=text, status='question', question=f'Not seen before: "{name}"', phrase=name)
    alts = split_alternatives(r['alternatives'], rules, ing)
    if r['size'] in FEW and 'implied_one' in r['flags']: r['qty'] = None
    if r['size'] in ('a little', 'some') and r['qty'] is None and not r['unit']: pass
    alt = r['alt']; q, u = r['qty'], r['unit']; n = rules.names[ing]
    g, src = grams(r, ing, rules.names[ing]['family'])
    approx = r['approx']
    # Metric is the main amount. The recipe's own metric figure wins; imperial is converted.
    if u in SPOONS | {'oz', 'lb'}:
        i = next((i for i, a in enumerate(alt) if a['unit'] in ('g', 'kg', 'ml', 'l') and not a['each']), None)
        old = dict(qty=q, min=r['qty_min'], max=r['qty_max'], unit=u, each=False)
        if i is not None:
            m = alt.pop(i); alt.insert(0, old); r.update(qty=m['qty'], qty_min=m['min'], qty_max=m['max'], unit=m['unit'])
            approx = approx or m['approx']
            if r['size']: r['prep'].insert(0, f"{r['size']} {unit_word(u, q)}"); r['size'] = None
            r.pop('compound', None)
        elif u in MASS:
            fluid = u == 'oz' and n['family'] in FLUID; f = 29.57 if fluid else MASS[u]; alt.insert(0, old)
            r.update(qty=round(q * f), qty_min=None if r['qty_min'] is None else round(r['qty_min'] * f), qty_max=None if r['qty_max'] is None else round(r['qty_max'] * f), unit='ml' if fluid else 'g')
            r.pop('compound', None)
    elif u == 'inch':
        alt.insert(0, dict(qty=q, min=r['qty_min'], max=r['qty_max'], unit=u, each=False)); r.update(qty=round(q * 2.5, 1), qty_min=None, qty_max=None, unit='cm')
    if r['pack_unit'] in ('oz', 'lb'):
        alt.append(dict(qty=r['pack_qty'], min=None, max=None, unit=r['pack_unit'], each=(q or 1) > 1)); r['pack_qty'] = round(r['pack_qty'] * MASS[r['pack_unit']]); r['pack_unit'] = 'g'
    if r['unit'] not in {**MASS, **VOL}:                      # a weight given only in oz or lb gets its metric twin
        for i, a in enumerate(list(alt)):
            if a['unit'] in ('oz', 'lb') and not r['pack_qty'] and not any(x['unit'] in ('g', 'kg', 'ml', 'l') for x in alt):
                f = MASS[a['unit']]; alt.insert(i, {**a, 'qty': round(a['qty'] * f), 'min': a['min'] and round(a['min'] * f), 'max': a['max'] and round(a['max'] * f), 'unit': 'g'}); a['approx'] = False; break
    flags = list(r['flags'])
    if 'stray_unit' in flags and not question: question = f"\"{r['stray']}\" has no number: how much?"
    rec = dict(original_text=raw, read_as=text if how == 'ai' else None, ingredient=ing, family=n['family'], qty=r['qty'], qty_min=r['qty_min'], qty_max=r['qty_max'],
               unit=r['unit'], compound=r.get('compound'), pack_qty=r['pack_qty'], pack_unit=r['pack_unit'], alt_measures=alt, approx=approx, size=r['size'],
               state=tidy(r['state']), kind=tidy(r.get('kind', [])), prep=tidy(r['prep']), alternatives=alts, any_kind='any_kind' in flags, optional=r['optional'],
               purpose=r['purpose'], grams=None if g is None else round(g, 2), grams_source=src,
               grams_per='person' if r['qty'] is None and g and any(w >= 30 and g == w and re.search(pat, ing) for pat, w in PORTION) else 'recipe', flags=flags,
               plural_wording=name.endswith('s') and name != n['singular'].lower() or bool(re.search(r'(?:ies|oes|ves)$', name)),
               decided_by=how, why=why, status='question' if question else 'settled', question=question or None, phrase=name)
    # State the recipe already says in the name is not repeated.
    rec['state'] = [x for x in rec['state'] if x.lower() not in ing.lower().split()]
    for k in ('kind', 'prep'):
        rec[k] = [x for x in rec[k] if not (rules.mapping.get(x.lower(), {}).get('ingredient') == ing or x.lower() in ing.lower().split())]
    rec['display_text'] = display(rec, rules.names)
    return rec

def main():
    ap = argparse.ArgumentParser(description='Sort recipe ingredient lines into structured fields.')
    ap.add_argument('dump'); ap.add_argument('--out', default='sorted_ingredients.json')
    a = ap.parse_args(); rules = Rules(); out = []
    for rid, sec, ln, title, item in json.load(open(a.dump, encoding='utf-8')):
        for part, rec in enumerate(sort_line(item_text(item), rules, title or '')):
            out.append(dict(recipe_id=rid, section_no=sec, line_no=ln, part=part, section_title=title, **rec))
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=0)
    from collections import Counter
    print(len(out), 'rows', dict(Counter(x['status'] for x in out)), 'grams', dict(Counter(x.get('grams_source') for x in out)))

if __name__ == '__main__': main()
