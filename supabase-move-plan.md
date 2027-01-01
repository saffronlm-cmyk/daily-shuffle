# Move all of Daily Shuffle's data into Supabase

**Status, 2027-01-01:** Part A (steps 1-4) is done. Step 5 was approved on 2027-01-01: 5a (backup) is merged and every device is backed up; 5b (the online copy wins) is built. Steps 6-8 each need Saffron's yes. Figures below are from the original plan; `ingredient-profile.md` has the current ones.

## Context

**The goal:** all your data lives in one online database (Supabase, which the app already uses). The app becomes a window onto it. Nothing is typed into the app's code, and nothing exists only on your phone.

**Why:** your information is currently kept in three places that don't talk to each other.

| Where | What's there now | The problem |
|---|---|---|
| **Supabase** (online) | 347 recipes (11 of them deleted), 185 foods with macros, food log, saved meals | This is the right place |
| **Your phone or browser** | Prices, receipts, favourites, hidden recipes, current plan, grocery ticks, macro targets, and copies of your recipe edits | Lost if the browser is cleared, and not shared between devices |
| **The app's code** | Starter prices, cup-to-gram weights, "zucchini = courgette" pairs, supermarket aisle rules, drink presets, default targets | Only changeable by editing code |

Your suspicion about recipes was also right, and it's the problem you've been tackling all along. Most ingredients are stored as a sentence, such as "2 garlic cloves, finely chopped": 3,970 of 4,327 lines. The app has to guess what each one means, every time:

- Garlic is written 88 different ways across 126 lines.
- "2 avocados" can appear on the grocery list as "2g".
- Prices, macros and recipes can't reliably find each other.

The earlier work produced good spreadsheets and rules, but the results were never put into the recipes themselves. This plan does that.

## What it will look like

Think of it as a set of linked spreadsheets:

- **Ingredients** - one row per ingredient: name, aisle, price, weight of one item, link to its macros. Correct garlic once and every recipe follows.
- **Other names** - "garlic clove" and "minced garlic" both point to garlic.
- **Weights** - what each ingredient weighs by measure: a clove of garlic 5 g, a tablespoon 8.4 g, and where the figure came from.
- **Measures** - every way of writing a unit and what it means: "tb" and "tablespoon" are both tbsp, 1 lb is 454 g, a handful is 30 g unless the ingredient has its own figure.
- **Recipe lines** - one row per line of each recipe: amount, unit, which ingredient, and your original wording beside it.
- **To check** - an automatic list of anything missing or unclear, so problems find you.
- **Your settings and lists** - favourites, plan, grocery ticks, targets, receipts.

## What the profiling found so far

I ran a first pass over all 4,327 live ingredient lines, your old CSVs and the session logs.

**Most of the work is already done.** 3,418 lines (79%) match, word for word, a line you already sorted in `recipe-ingredient-normalisation.final.csv`. That leaves about 830 distinct new lines, not 4,327.

**Salt and pepper is nearly solved.** They were split in the recipes in August; one combined line is left. But that clean-up left stray units behind, such as "g Salt, to taste".

| Oddity | Lines | Example |
|---|---:|---|
| No amount given | 685 | "milk of choice" |
| Vague amounts | 355 | "Handful of spinach" |
| Alternatives ("or", "/") | 271 | "1/2 cup miracle whip (120g) or mayo" |
| Joined with "and", "&" or "+" (some are two ingredients) | 134 | "3 tablespoons water + 1 teaspoon arrowroot starch" |
| US wording | 124 | "cilantro", "yogurt" |
| Ranges | 98 | "2-3 cloves of garlic" |
| Two measurements | 91 | "115g (½ cup)" |
| Juice or zest | 76 | "Juice of 1/2 lime" |
| Multipliers, your "x2 vs x 2" | 7 | "4 x 5oz cans tuna" |
| Unit with no number | 10 | "g cinnamon" |
| "tb" for tablespoon | 10 | "2 tb olive oil" |

(A line can appear in more than one row. These are pattern matches, so treat them as close estimates.)

**The old answers are clues, not the truth.** They were made by hand over several sessions, and they disagree with each other:

- The same thing under two names: "Carrot" and "Carrots", "Spring Onion" and "Green Onion", "Sun-dried Tomatoes" and "Sundried Tomatoes".
- Lost meaning: "lean ground turkey" became "Lean Turkey".
- Fragments: "And Blended Sweet Potato", "Milk Choice".
- Ranges took the lower number, but you later chose the midpoint.

So every old answer gets rechecked against the original line. Where they conflict, I pick one and record why. So the 79% is a head start, not finished work.

## What gets normalised

| Part | What happens | Example |
|---|---|---|
| **Ingredient** | One UK name each, in lower case, singular or plural to suit the amount | "2 scallions" → 2 spring onions |
| **Quantity** | A proper number: fractions, ranges, "x2", "half a" | "2-3" → 2½, with the range kept |
| **Unit** | One spelling each | "tb", "tbsps", "tablespoon" → tbsp |
| **Metric and imperial** | Metric is the standard. If the recipe states both, its own metric figure wins | "1 lb" → 454 g |
| **Spoons and cups** | Kept as written for cooking, with a gram weight beside them and marked as converted | "1 tbsp olive oil" → 1 tbsp, 14 g |
| **Notes** | Split by type, in one format: preparation, state, size, second measurement, alternative, optional, purpose | "1 large onion, finely chopped (optional)" → size: large; preparation: finely chopped; optional: yes |

**How lines will read**

- **Lower case names:** "carrots", "spring onions". Capitals stay only where the word needs one, such as "Greek yoghurt" or "Dijon mustard".
- **Plural follows the amount:** "½ onion", "1 carrot", "1½ carrots", "2 spring onions". Weighed items read naturally: "200 g carrots", "100 g spinach". Units follow too: "1 cup", "2 cups", "3 garlic cloves"; "tbsp", "tsp" and "g" never change.
- **Small fractions, not decimals:** 2½, ¼, 1⅓. Behind the scenes the app also keeps the plain number (2.5) so it can add up and scale recipes. Metric weights stay as ordinary numbers, such as 454 g.

"Notes" here means notes on ingredient lines. Recipe titles, methods and general recipe notes are left alone.

Words that change what you'd buy stay in the ingredient name: "ground", "smoked", "tinned", "light" soy sauce. Words that only describe what you do to it become notes: "chopped", "melted".

## How each oddity is handled

| Oddity | Treatment | Example |
|---|---|---|
| **No amount** | Amount stays blank on screen, never invented. Any background weight is marked "estimated" | "milk of choice" → milk; note: any kind |
| **Vague amount** | Kept as a unit, with a small estimated weight behind it | "Handful of spinach" → 1 handful spinach |
| **Alternatives** | First option is the ingredient; the rest are saved as alternatives and not added to the grocery list | "miracle whip or mayo" → miracle whip; or: mayo |
| **Two ingredients in one line** | Split into two lines, each with its own amount | "3 tbsp water + 1 tsp arrowroot" → two lines |
| **"1 tbsp each garlic and ginger"** | Split, with the full amount given to both | 1 tbsp garlic; 1 tbsp ginger |
| **One amount shared by two, no "each"** | Split and marked as a question; I don't guess the shares | "2 tbsp chopped pecans and pumpkin seeds" |
| **"And" that isn't two things** | Left as one | "salt and vinegar crisps" |
| **Ranges** | Midpoint, with both ends kept | "2-3 cloves of garlic" → 2½ garlic cloves |
| **Two measurements** | The recipe's own metric figure is the amount; the other stays visible in the note, as a fraction | "115g (½ cup) Thai red curry paste" → 115 g Thai red curry paste (½ cup) |
| **Multipliers** | Number of packs and size of each are both kept, and multiplied for the total | "4 x 5oz cans tuna" → 4 cans tuna, 142 g each |
| **Juice or zest** | Recorded as the fruit you buy, with juice or zest as preparation | "Juice of 1/2 lime" → ½ lime, juiced |
| **Unit with no number** | Stray unit removed, amount left blank and marked to check | "g cinnamon" → cinnamon |
| **Odd spellings and typos** | Corrected, and the correction recorded | "tb" → tbsp; "pittec" → pitted |
| **US wording** | Changed to the UK name | "cilantro" → coriander |
| **Cooked, dried, drained, frozen** | Always kept, because it changes the weight and macros | "3 cups cooked white rice" → state: cooked |
| **Recipe within a recipe** | Marked as homemade, not something to buy | "1 batch quick pickled carrots and daikon" |
| **Cooking instructions in the line** | Moved to the note, not deleted | "roast at 425°F for 45 mins" |

**Oddities nobody has spotted yet** are caught in three ways:

1. **Nothing disappears quietly.** If any word or number in the original isn't accounted for in the result, that line is pulled out for me to read.
2. **Unfamiliar lines stop rather than guess.** A line that fits no rule goes to the AI step. If that can't settle it either, it becomes a question for you.
3. **The list keeps growing.** Each new oddity gets a rule and a test example, then every line is run again. The same rules sort future recipes.

## The steps

Your order is right: understand the mess, build the rules, let AI interpret the rest, then test. "A large mapping table" is right for **names**. **Amounts** need rules instead, because "2 tbsp", "2 tb" and "2 tablespoons" can appear with any ingredient.

**Every step has its own check, and the next step doesn't start until it passes.** If a check fails, I fix the cause and run it again. If I can't, I stop and tell you. You get a short pass/fail result with the numbers for each step.

### Part A - Sort the ingredients (nothing in the app or database changes)

**1. Finish the profile.** Turn the list above into a full catalogue: every oddity, how common it is, and how it's handled, starting from the table above. Past decisions from your CSVs and logs go in too, with any that contradict each other listed.

> **Check:** the line count matches the live database exactly. Every line is either tagged with an oddity or marked as plain, and I read 50 random "plain" lines to see whether the profile missed a pattern.

**2. Build the rules and the mapping table.** Rules read the amounts and units. The mapping table turns each name into one ingredient, using your earlier answers as suggestions. Lines with two ingredients become two rows.

> **Check:** every oddity in the catalogue has test examples with known right answers, written before the rules, and all of them pass. No wording points to two ingredients, and every old answer that was reused has been rechecked.

**3. AI interpretation.** I read what the rules couldn't settle and work it out from context. I also reread what they *did* settle, because a confident wrong answer is harder to spot than a blank. Each decision goes back into the mapping table, so it is only made once.

> **Check:** every line ends up either settled or marked as a question for you, never silently blank. Each AI decision has a reason and a confidence level. I then reread the low-confidence ones without looking at the first answer, and any disagreement becomes a question.

**4. Test for anything that slipped through.** This is a final check across the whole result:
- Every original line is accounted for, with none lost or duplicated.
- Every number and every meaningful word in the original appears somewhere in the result. This is what catches "ground" vanishing from the turkey.
- The same wording always gives the same answer, and no ingredient appears under two names.
- Every line is written out in its final form and checked: lower case apart from an agreed list of exceptions, singular or plural matching the amount, and no decimals on spoons, cups or counted items.
- Every unit and note uses the agreed list and format, and every metric conversion is recalculated independently.
- Implausible amounts are flagged, such as 2g of avocado or 500g of salt.
- I check 100 random lines by eye and tell you the error rate. If more than 2 are wrong, I fix the cause and test again on a fresh 100.

You don't review a CSV. I bring you only the few questions I can't settle, plus the results.

### Part B - Put it to work (I check in with you before starting)

**5. Back up, then make the online copy the real one.** You press a new "Back up everything" button on each device. At present your phone's copy of a recipe always beats the online one, which would hide all of Part A's work. Where the two differ, you choose; nothing is dropped silently.

> **Check:** a backup restores everything it should, and never contains your Anthropic key. An edit made in the app reaches Supabase, a correction made in Supabase reaches the app, and a failed save keeps your edit.

**6. Load the sorted data into Supabase.** Any recipe that changed since Part A is sorted again first. Your original wording is kept beside every line. Names, weights and measures all become tables (added 2027-01-01 at Saffron's suggestion), so a correction to any of them reaches every recipe without editing code. Only the way amounts are read, such as "2-3" or "1 ½", stays as rules, because there is no end to the numbers people can write.

> **Check:** the number of rows loaded matches Part A exactly, a sample read back from Supabase is identical, and your original recipe text is unchanged. A trial load runs first and is undone, to prove it can be reversed.

**7. New recipes sort themselves (your second idea).** You upload, you save, and that's it. Nothing stops to ask you a question. (Updated 2027-01-01: "I'd like new uploads to be seamless".)

When you save, the app:
1. **Sorts every line** with the same rules and name table as the rest of your library.
2. **Settles anything new itself.** If a wording or ingredient is unfamiliar, the AI works it out from the whole recipe: what it is, whether you already have it under another name, which family it belongs to, and a typical weight.
3. **Checks every line.** Each amount keeps its own unit, the ingredient matches the recipe's own words, ranges, alternatives and "cooked" or "dried" are in the right place, and the weight is plausible. A line that fails gets one more AI attempt.
4. **Saves, and remembers.** A new wording that passes its checks joins the name table, marked as the AI's decision, so it is only worked out once.

Typed, edited and imported recipes go the same way. Your original wording is always kept beside the result.

**What you'd see:** normally just "Saved". Anything the AI isn't sure of is saved too, and appears in a "To check" list to look at whenever you like, or never. Correct something there once and every recipe using that wording follows. The AI never overrules a correction of yours.

**With no signal, no AI key, or an AI failure,** the recipe still saves. Known ingredients are sorted straight away, and the rest finish by themselves the next time the app is open and connected.

**Weights for new ingredients** are filled in by the AI and labelled "AI estimate", separate from checked ones, so costs and macros can show when they lean on one.

> **Check:** the worked examples give the same answers in the app as in Part A. Pasted, screenshot, typed, edited and imported recipes all save without a question. Planted mistakes are caught on the app's line checks as often as in Part A, and the number is reported. An invented ingredient, no signal, no key and a failed AI reply are each tested. Then a trial: several new recipes saved and every line read by eye.

Checks that need the whole library (comparing recipes with each other, planting mistakes) stay as something Claude runs now and then, not on every save.

**8. Switch the app over and move the rest.** The grocery list and costs use the sorted data, with a "To check" list inside the app. Prices, favourites, plan and targets move online, and data typed into the code is deleted.

> **Check:** I compare the old and new grocery lists and costs for the same plans, and explain every difference. Counts match before and after each move, and nothing is deleted from the code or your phone until they do. The app opens correctly on a blank device, and with no signal.

Macros calculated from real weights, and the supermarket price scrape, become possible afterwards. They aren't part of this plan.

## What stays put, and why

- **A temporary copy on your phone,** so the app still works with no signal in a supermarket. It's only a copy.
- **Your Anthropic key,** on your device only. The database isn't private enough for it.
- **The database's address, and purely visual things** such as colours, emoji and day names.

## Two things to know

- **Privacy:** the app has no login, so anyone who found its address and public key could read or change what's in the database. That is already true of your recipes and food log. This move would add prices, plans and receipts. I'd leave receipts until last, so you can decide on a login first.
- **One thing I need:** permission for this workspace to reach your database directly, so I can load about 4,300 recipe lines. I'll send you the request when we get to step 6.

Sorting happens in the app when you save, not inside the database. That uses the Anthropic key you already have. If there's no signal or the AI fails, the recipe still saves and its unfamiliar lines are sorted later.

**Approval covered Part A only.** Part B starts when Saffron says so.

---

## Technical notes (for whoever builds it - safe to skip)

**Part A files**
- `ingredient-profile.md`: the catalogue. Pattern, count, examples, rule, and where the decision came from.
- `scripts/sort_ingredients.py` (stdlib, offline): reads a recipes dump pulled through the Supabase connector (gitignored); outputs one row per ingredient. Reuses the amount and gram logic in `scripts/normalise_quantities.py`, extended for the catalogue: multipliers, `tb`, orphan units, dual units, juice/zest, joined lines, alternatives, decimals such as `0.3333333`.
- `ingredient-mapping.csv`: `alias, ingredient, family, decided_by (previous / rule / ai / saffron), confidence, note`. Seeded from `recipe-ingredient-normalisation.final.csv`, `split-plan.csv`, `pricebook.csv` aliases, `ingredient-master.csv`, `staple_products` and `CANON_TERMS`. Existing CSVs are read, never edited.
- `scripts/check_sorted_ingredients.py`: the step 4 tests. Word check: each source token must land in a field or on an explicit ignore list.
- Prior sources only propose. Each proposal is revalidated against the original line; `decided_by = previous` means rechecked and kept. Conflicts between sources are logged with the choice and reason in `ingredient-profile.md`. Only rules signed off in a plan doc or by Saffron count as locked.
- `ingredients` holds `name_singular`, `name_plural` and `name_measured` (used with weights, volumes or no amount), written explicitly rather than guessed by adding "s" (leaves, tomatoes, rice). Quantity ≤ 1 is singular, > 1 plural.
- One `formatIngredientLine()` builds the display text. Quantities stay numeric in storage; display snaps spoons, cups and counts to common fractions (⅛ ¼ ⅓ ⅜ ½ ⅝ ⅔ ¾ ⅞) within a small tolerance, extending the existing `FRAC_OUT` / `FRAC_CHARS` handling in `index.html`. Anything with no close fraction is flagged, not rounded silently. The second measurement is stored as numbers too, so it scales with the main amount. Re-run after serving scaling, so 1 carrot doubled reads "2 carrots".
- Output fields: `original_text, display_text, ingredient, qty, qty_min, qty_max, unit, metric_qty, metric_unit, grams, grams_source (stated / converted / estimated / unresolved), size, state, prep, alt_measure_qty, alt_measure_unit, alternatives, optional, purpose, status`. Units and `state`, `size`, `purpose` use fixed lists.
- From the old CSV take the ingredient choice only; recompute amounts. Join on original line text, not `row_key`, as positions have moved.
- Keep locked rules: 250 ml cup, 5 g garnish, range midpoint, flag rather than guess, variant = price unit, family = grouping only. Folding clove, wedge or juice into a base item needs a conversion factor (`pricebook-audit.md` §2a).

**Step 5** `index.html`, `sw.js`: extend `exportLibrary()` / `importLibrary()` to every `ds_*` key **except** `ds_api_key`, `ds_supabase_url` and `ds_supabase_key`. `saveOverrides()` writes only the edited recipe; drop an override once `patchRecipeToLibrary()` returns true; keep it on failure. Clear overrides identical to the cloud and list the rest for a choice; block `syncAllOverridesToLibrary()` until then. Add `tips` and `storage` columns to `recipes`. In `_groceryAggregate()`, a count with no unit becomes `each`. Bump `CACHE`.

**Step 5 ships in two parts**, each its own PR, because an app change only reaches her phone once it is merged and deployed. (a) The backup button, with restore tested. She then presses it on every device and keeps the files. (b) Only after she confirms that: the cloud copy wins. Two empty recipes, Apple & Cinnamon Protein Porridge and Whole Roast Chicken, were deleted from the database on 2027-01-01 at her request; a device copy must not put them back.

**Step 6**: tables `ingredients`, `ingredient_aliases`, `measures`, `ingredient_weights`, `recipe_ingredients` (with the Part A output fields) and view `ingredient_issues`.
- `measures`: wording, unit, kind (mass / volume / spoon / vague / count), metric equivalent, default grams. From `UNITS`, `MASS`, `VOL` and `LOOSE_G` in `sort_ingredients.py` and `VAGUE` in `normalise_quantities.py`.
- `ingredient_weights`: ingredient **or** family, measure, optional state or size (cooked, drained, large), grams, source (`usda` / `plan` / `estimate` / `ai_estimate` / `saffron`). From `DENSE`, `FAMILY_DENSE`, `PIECE`, `UNIT_ITEM`, `TIN`, `DRAINED`, `EGG`, `COOKED_CUP`, `LEAF_CUP`, `PORTION`, `FAMILY_SERVING` and the tables they fall back to in `normalise_quantities.py`. The most specific row wins: ingredient before family, with state before without.
- **A weight the recipe states is stored on its line and never recalculated.** Every other weight is worked out from these two tables, so one correction reaches every recipe.
- Check: weights worked out from the tables match Part A's for every row. `weight_reference.csv` stays outside, as the checker's independent figures. `ingredient_sections` is not altered. Replaces the approved but unapplied `ingredient_grams` column. Saffron has waived the usual review CSV; the step 4 tests stand in for it. Re-runs never overwrite confirmed rows.

**Step 7**: one shared `structureIngredients()` for `parseWithAI()`, `addRecipe()`, `saveRecipeEdits()` and `importRecipeIngredientsCsv()`. Stop `prefillForm()` flattening the AI's split into `f-ingredients-full` for `parseQty()` to re-read.
- **Flow:** local rules and known aliases first, then line checks, then one `claudeRequest()` per recipe holding only the unknown or failing lines plus the whole ingredient list for context and the candidate names from the same families. Recheck the reply with the same line checks. Save never waits on the AI: write the recipe first, then its rows.
- **Ported from `check_sorted_ingredients.py`:** name justified by the original's words, every (number, unit) pair present, range midpoint, "or"/"sub"/"/" has an alternative, state words not in `prep`, weight within plausible bounds. Library-wide checks stay in Python.
- **Justifying a new name:** `ingredient_meanings.json` can't know a new ingredient, and the AI must not vouch for itself. A new ingredient whose name isn't in the line's own words saves as "To check" (for example a translation such as "aubergine" for "eggplant").
- **Where a new wording is remembered:** a row in the Supabase table `ingredient_aliases` (wording, the one ingredient it means, who decided, confidence), plus a row in `ingredients` if the ingredient itself is new. Step 6 fills both from `ingredient-mapping.csv` and `ingredient-names.csv`. From then on the tables are the master and the CSVs are history; the Python scripts must read an export of the tables, so the two can't drift apart.
- **Provenance:** new rows in `ingredients` / `ingredient_aliases` carry `decided_by = 'ai'` and a confidence; her corrections are `decided_by = 'saffron'` and are never overwritten. A new ingredient's weight goes into `ingredient_weights` with source `ai_estimate`, and an unfamiliar unit into `measures`, on the same terms. Only high-confidence wordings that pass the checks are reused automatically; the rest stay on that one line.
- **Status per line:** `settled`, `to_check` or `waiting` (offline, no key, failed call). `waiting` lines retry when the app next opens online, a limited number of times, then become `to_check`. A retry never overwrites a row edited since.
- `flagCanonTerms()`'s rule still holds: `ingredient_sections` keeps the typed wording, and only the sorted rows use the agreed name.
- Run the JavaScript and Python versions against the same `ingredient_cases.json` and `ingredient_weight_cases.json`, so they can't drift apart. Sorting in the database was rejected: it needs a server-side key.

**Step 8**: `app_state` table for targets, plan, favourites, hidden recipes, grocery ticks and serving overrides; `receipts` last. Move `seedPriceBook()`, `_DENSITY_G_PER_CUP`, `CANON_TERMS`, aisles and `TRK_DRINK_PRESETS` into tables, then remove them from the code. Retire the `user_library` path after checking its one row.

**How the checks run**
- Each step's check is a script where possible, committed with the work and re-runnable, exiting non-zero on failure. Results go in the PR description and session log, including anything judged by eye.
- Step 2's examples live in one shared fixture file, `scripts/ingredient_cases.json`, used by both the Python and app versions.
- Step 6's trial load runs inside a transaction that is rolled back.
- Part A: all step checks pass and `git diff` shows no change to `index.html` or `sw.js`.
- Part B, every step: JS parse check, `scripts/smoke_test.mjs`, `scripts/claude_md_drift.mjs`, and stubbed Supabase/AI tests for success, failure and offline. After loading, `ingredient_sections` checksums are unchanged. At the end, the app boots correctly from empty device storage, and offline from its copy.

Update `CLAUDE.md`, the `recipe-db` skill and the session log as each part lands. One draft PR for Part A, then one per step.
