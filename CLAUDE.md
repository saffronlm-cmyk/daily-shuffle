# Daily Shuffle

A personal meal-planning PWA (Progressive Web App) — shuffle a meal plan, manage recipes,
build a grocery list, and track food/macros. Ships as a static site with **no build step**.
Single user (Saffron), no auth, deployed as static files.

## Architecture

- **`index.html`** — the entire app. All markup, `<style>` CSS, and JS (three `<script>`
  blocks) live in this one file (~6,000+ lines, ~350 KB). No bundler/transpiler; edit it
  directly. Validate before committing (see Dev workflow).
- **`sw.js`** — service worker. **Network-first for the HTML document** (a deploy shows up
  on the next open — this fixed the old "hard-refresh twice" problem), cache-first for
  static assets, straight passthrough (never cached) for `api.anthropic.com` /
  `supabase.co` / `edamam.com`. **Bump the `CACHE` constant on every shippable app-code
  change** — one bump per PR. Doc-only, data-only, or `scripts/`-only changes do **not**
  need a bump. Always read the current version from `sw.js` itself; never trust a version
  number written in a doc.
- **`manifest.json`** — PWA manifest (icons, theme, standalone display).
- **`legacy/`** — verbatim-lifted tabs stashed during the foundations restructure
  (Track/Food Log, Pantry, Discover/Edamam, Wellness, Macro Calculator). Not loaded by the
  live app. See `legacy/README.md` for source line refs and the re-grafting checklist.
- **`scripts/`** — three standalone Python 3 pipelines (stdlib only, no `pip install`),
  plus the Node smoke test (below):
  - **Price-book**: `price_pricebook.py` (CSV → Apify scrape → filled CSV) →
    `csv_to_seed.py` (patches `seedPriceBook()` in `index.html`). Input: `pricebook.csv`.
  - **Nutrition staples**: `usda_staples.py` (`staple_candidates*.csv` → USDA FDC →
    `staple_report.csv`, reviewed then applied to Supabase `staple_products` via MCP).
  - Those two are **build-only, run locally by Saffron** — the sandbox egress gateway
    blocks `api.apify.com` and `api.nal.usda.gov` (confirmed 403 `connect_rejected`).
    Never run them from an agent session; she runs them on her Mac and pastes results back.
  - **Quantity normalisation**: `normalise_quantities.py` (recipes JSON dump →
    `quantity_review.csv` + `ingredient_grams_updates.json`) — the apply script for
    nutrition step 2. Unlike the two above it needs **no external network**, so it does
    run in an agent session, on a `recipes` dump pulled via Supabase MCP. Present but
    **not yet run against live data** — see the workstream section below.
  - **Ingredient sorting** (Supabase move, Part A): `sort_ingredients.py` turns every
    ingredient sentence into fields, `check_sorted_ingredients.py` tests the result, and
    `ingredient_cases.json` / `ingredient_weight_cases.json` hold the worked examples both must
    satisfy. `ingredient_meanings.json` (which words justify which ingredient) and
    `weight_reference.csv` (USDA household weights) belong to the checker alone: **never fill
    them in from the sorter's output**, or the check agrees with itself. `plant_mistakes.py`
    spoils copies of the data and counts what the checks catch; run it after changing a check.
    Offline, writes no database. Reads `ingredient-line-decisions.json`, `ingredient-mapping.csv` and
    `ingredient-names.csv` at the root. It imports the density tables in
    `normalise_quantities.py`, so change those with care. Run the check after any edit to
    these files.
  - See `scripts/README.md` for flags (`--dry-run`, `--probe`, `--sample`) and gotchas.
  - **`smoke_test.mjs`** — headless-browser smoke test (Playwright/Chromium, runs fine
    in the sandbox, fully offline). `node scripts/smoke_test.mjs`. See the `smoke-test`
    skill.
  - **`backup_test.mjs`** — tests "Back up everything" and restore.
    `node scripts/backup_test.mjs`, plus `--plant` after changing either. Offline.
  - **`online_copy_test.mjs`** — tests that the online recipe is the real one: edits, failed
    saves, choices, deletions, against a pretend Supabase. `node scripts/online_copy_test.mjs`,
    plus `--plant` after changing any recipe save or refresh code. Offline.
  - **`claude_md_drift.mjs`** — checks this file against the repo for mechanical
    drift (tabs, script files, root data files, canonicalise copies, sw.js hosts).
    `node scripts/claude_md_drift.mjs`. Runs in `ship-check` and in the weekly
    CLAUDE.md-audit routine.
- **`tools-apply-master.mjs`** — one-off Node tool from the ingredient-normalisation
  stream. Carries a frozen "app-verbatim" copy of `canonicalise()` — see the sync warning
  in Dev workflow.
- **Committed data CSVs (root)** — inputs/outputs of the data workstreams:
  `pricebook.csv`, `pricebook.variants.csv`, `ingredient-master.csv`,
  `recipe-ingredient-normalisation.csv` / `.final.csv`, `split-plan.csv`,
  `unmatched-ingredients.csv`, `null-lines-reentry.csv` /
  `null-lines-reentry.v2.csv` (both **closed** — see the resolved hollow-recipe section
  below; history only, no open work), `pricebook-manual-batch.csv`. These encode
  reviewed human decisions — never regenerate, reorder, or "clean up" one without
  being asked.
  - `pricebook-manual-batch.csv` is the hand-pricing worklist (2026-08-06): the
    `pricebook.csv` products that can be priced *without* waiting on the open
    price-unit decision or the produce-fold conversion factors. Columns are
    `Product | Pack qty | Measurement convention | Price per item | Price per
    measurement | Notes`. **`Product` is the verbatim `Ingredient` string and is the
    join key back into `pricebook.csv`** — corrections belong in `Notes`, never in
    that column — with one deliberate exception, below. See `pricebook-audit.md` for
    the exclusion rules. Count the rows rather than trusting a number here (this line
    said 99 while the file held 93).
    - **Saffron hand-priced 87 of the rows on 2026-08-24**, which set the value
      conventions — follow them, don't re-derive: `Pack qty` carries its unit
      inline (`340g`, `725ml`, `x2`, `loose`, `each`); `Measurement convention` is
      **`per kg` / `per litre` / `per item`** (not per g/ml); prices carry the `£`
      symbol; `Price per measurement` carries its unit suffix (`£3.06/kg`,
      `£7.57/litre`, `65p each`). These are **shelf-label figures, not the app's
      `packPrice / packSize`** — anything importing this file must divide per-kg by
      1000 to reach the app's per-g `unitPrice`.
    - Her `Notes` carry live worklist state: `ASSUMPTION:` = a product match she
      wants confirmed, `FLAGGED FOR CONSOLIDATION` = duplicate rows to merge into
      one ingredient. Row 2 is a pseudo-row with `Product = NOTE` holding a
      file-wide naming instruction (pluralise to match supermarket labelling) —
      **not a product**; skip it when reading this file as data.
    - **93 of the 94 products join** to a `pricebook.csv` `Ingredient` as of
      2026-08-24. The one that doesn't is `M&S Only 5 Ingredients Multigrain Hoops`
      — a priced SKU with no `Ingredient` row at all (0 recipe occurrences), left
      deliberately.
  - `ingredient-names.csv`, `ingredient-mapping.csv`, `ingredient-line-decisions.json`
    (2026-12-31) - the ingredient vocabulary for the Supabase move. Unlike the CSVs above,
    these are **meant to be extended** as new wording turns up. They supersede the name
    choices in `recipe-ingredient-normalisation.final.csv`; `ingredient-profile.md` says why.
- **`README.md`** — human-facing overview (what the app is, how to run/deploy it, the
  two pre-commit checks, a doc index). Deliberately shallow; this file stays the full
  reference. If you change a fact it states (tabs, run steps, conventions), update it too.
- **Planning / handoff docs** — read before touching the related area:
  - `logs/daily-shuffle_log.md` — rolling session log, newest first. **Read the top entry
    at the start of every session** — it says exactly where things stand.
  - `quantity-normalisation-plan.md` — approved ruleset for ingredient-quantity
    normalisation (nutrition step 2). Decisions are locked (UK 250 ml cup, skip the 8
    no-`serves` recipes, etc.) — apply it, don't re-litigate it. The app's own
    `_DENSITY_G_PER_CUP` / `_toBase()` in `index.html` were unified onto the same
    **250 ml** basis on 2026-08-05 (they previously used a US 240 ml cup, so displayed
    weights disagreed with the macro figures). These are still two separate tables at
    different granularity — the app keys on specific ingredient names, the script on
    ~20 broad classes — so change one and check the other. The app's `parseQty()` was
    likewise brought onto the script's parsing rules on 2026-08-23: it now reads
    units glued to the number (`200g flour`, `15ml fish sauce` — the library's
    dominant form, previously unparsed, so the whole line fell through as the
    ingredient name) and collapses ranges (`3–4 tbsp`) to their **midpoint**, per the
    plan's §3. Keep the two in step.
  - `supabase-move-plan.md` - the eight-step plan for moving all data into Supabase, with the check
    each step must pass. Read before starting any Part B step.
  - `ingredient-profile.md` - every oddity in the ingredient lines, how each is handled, and
    what is still open. Read before touching ingredient names, amounts or notes.
  - `MONETIZATION.md` — monetization + rollout roadmap (strategy, phases, tasks with
    acceptance criteria, decision gates, status tracker). Built to be executed one task
    at a time by any session — read its §0 operating rules before doing any
    monetization/rollout work, and never start multi-tenant auth before its Gate B.
  - `BRAND.md` — brand guidelines: color tokens (functional + editorial two-zone palette
    sharing one cream root), type (Inter + Fraunces + tracked caps), shape/spacing,
    component specs, and the archival-numbering signature element. Read before any visual
    / styling / theming work.
  - `handoff.md` — resume point for the Apify price-book pipeline, plus (appended) the
    salvaged cost-aware-features vision from the retired `HANDOFF.md` roadmap. (The old
    uppercase `HANDOFF.md` was removed — it collided with this file on case-insensitive
    macOS. Its ingredient-normalisation Phase-1 work is done; the cost-feature roadmap
    lives here now.)
  - `project-instructions.md` — the pasteable Instructions block for the **Claude chat**
    Project (claude.ai, not Claude Code), scoped to the non-code work around the app.
    Deliberately shallower than this file. Two copies exist by design — the repo file and
    the text pasted into the chat Project — and nothing enforces the sync, so if you edit
    it, tell Saffron to re-paste or the edit is decorative.
  - `pricebook-audit.md` — audit of `pricebook.csv` (2026-08-06). **Read before running
    the Apify scrape.** Records that both pricing scripts key on Product family, so one
    price is shared across every variant in it (62% of ingredient usage affected) —
    which contradicts the locked "variant = price unit, Product = grouping only" data
    model. That decision gates the scrape, because it sets whether it queries 208
    families or ~365 variants, and re-scraping burns the Apify quota twice.
    - **Three naming normalisations were applied to `pricebook.csv` on 2026-08-24**
      (audit §2/§6 work, done piecemeal rather than as the full pass): typo fix
      `Gras-fed`→`Grass-fed Collagen`; `Argentine Red Shrimp` moved into the `Prawn`
      family (it was the only shrimp variant not already there); `Crispy Fried
      Shallot`→`Crispy Fried Onions` as its own family, with `Fried Shallot` moved
      out of `Onion` to join it — a packaged fried topping must not share the `Onion`
      family price (§3). **Convention set here: when renaming an `Ingredient`, keep
      the old string in `Aliases`** so existing recipe text still resolves via
      `lookupPriceBook()`. Recipe text in the `recipes` table was NOT rewritten —
      the aliases make that unnecessary, and `ingredient_sections` is raw truth.
- **`.github/workflows/supabase-keepalive.yml`** — daily ping so the free-tier Supabase
  project doesn't auto-pause. Schedule triggers only fire from `main`, so it must stay
  on `main`. The inlined anon key is already public in `index.html` — not a leak.

## Tabs (current, in `index.html`)

`tab-recipes`, `tab-plan` (Shuffle), `tab-grocery`, `tab-add` (Add Recipe), `tab-tracker`
(Tracker — food/macro log). Tabs removed during the foundations restructure live in `legacy/`.

## Data & sync

- **Local persistence**: most state lives in `localStorage` under `ds_*` keys (e.g.
  `ds_pricebook`, `ds_custom_recipes`, `ds_hidden_recipes`, `ds_grocery`, `ds_favourites`,
  `ds_recipe_cache` for the offline-first recipe library cache, `ds_trk_*` for the
  tracker). Check existing key names before adding new state.
- **Backup** (Settings → Backup): `backupEverything()` copies every `ds_*` value verbatim, so new
  keys are covered automatically. Only `BACKUP_EXCLUDED` (`ds_api_key`, `ds_supabase_url`,
  `ds_supabase_key`) stays out: **add any new credential key there.** Restore replaces the
  device's data, all or nothing, and keeps those three. It replaced "Export/Import library";
  old export files still load.
- **The online copy of a recipe is the real one** (step 5b). `ds_recipe_cache*` is a spare for
  no signal. Every change to an online recipe goes through **`queueEdit(id, changes)` then
  `sendEdit(id)`**: the edit stays in `ds_recipe_edits` until the database returns the saved row,
  and only changed fields are sent. Never PATCH `recipes` any other way. Things to know:
  - Row security lets the app see only `import_status='ready'` rows, so **a save to a deleted
    recipe answers 200 and changes nothing**: check the returned rows, not just `res.ok`.
  - `buildIngredientSections()` puts unchanged ingredient lines back exactly as stored.
  - `ds_overrides` now holds device-only recipes (numeric id). Old copies of online recipes, and
    any a restored backup brings back, are moved by `compareOldCopies()` to `ds_recipe_choices`,
    where she chooses. A uuid that is missing online means deleted, never "custom": it goes to
    `ds_removed_recipes` and is never uploaded by itself.
  - **Delete goes through the database function `set_recipe_deleted(recipe_id, deleted)`**, as row
    security refuses a plain PATCH. It only switches `ready` and `deleted`, so the row is always
    kept. `ds_deleted_recipes` lists what was deleted on this device (Settings → Deleted Recipes
    puts it back); `ds_hidden_recipes` hides a recipe until its delete is confirmed online.
- **Bundled Supabase project** (`jsxcctrskkkxgdxfaduo`, hardcoded as
  `RECIPE_LIB_URL`/`RECIPE_LIB_KEY` in `index.html`): backs the recipe library **and** the
  Tracker (`recipes`, `staple_products` (~179 rows — 167 after the USDA expansion, plus
  hand-added label-verified products), `food_log`,
  `day_meta`, `saved_meals`, all PK-keyed with open `anon ALL` RLS, upserted via
  `Prefer: resolution=merge-duplicates`). The Tracker's `TRK_SB_URL`/`TRK_SB_KEY` prefer
  this bundled project and fall back to personal creds.
- **Plan → Tracker sync**: the Shuffle tab's "Send to Tracker" button
  (`syncPlanToTracker()`) writes one `food_log` entry per planned slot, on that slot's
  own date, as a normal eaten entry (it counts towards the rings immediately — the
  `planned`/`status` columns exist and are written but nothing reads them). Every entry
  it creates is tagged **`entry_type:'plan_sync'`**; a re-sync deletes only those for the
  affected dates and rewrites them, so it never duplicates and never touches
  hand-logged entries. **Don't reuse that `entry_type` for anything else** — the delete
  is keyed on it. Macros come from the Supabase recipe row (per serving), falling back
  to `RECIPE_FULL_DATA[id].nutrition` for local-only recipes.
- **Personal Supabase creds** (`ds_supabase_url`/`ds_supabase_key`, Settings → Cloud
  Sync): optional, used only by the separate `user_library` cross-device sync path.
  Most sessions can assume they are NOT set.
- **No per-user auth** — single-user app; writes use a shared anon key keyed by date/id.
  Multi-user/privacy is deferred (see log).
- **Write helpers must check `res.ok`** and surface a ⚠ toast on failure — a past bug
  silently dropped tracker writes. Don't regress this; apply the same rule to any new
  fetch-write you add.
- Supabase MCP tools are available in agent sessions for direct table work (bulk data
  application, migrations). App-facing writes still go through the REST helpers in
  `index.html`.

## Active workstream: move all data into Supabase

Full plan: `supabase-move-plan.md`. Approved by Saffron 2026-12-31. The goal: one online database holds everything, and nothing is
hard-coded or device-only (except the Anthropic key, which never leaves the device).

- **Part A, sort the ingredients** - done, and its checks were rebuilt on 2027-01-01 after planted
  mistakes showed they missed most errors. What they still can't see is under "How far to trust
  this" in `ingredient-profile.md`.
- **Part B, put it to work** - step 5 approved 2027-01-01; **steps 6-8 each need her yes**.
  Step 5 is built: **5a**, the backup button (merged), and **5b**, the cloud copy wins. Next: (6) load the sorted rows into new tables
  `ingredients`, `ingredient_aliases`, `measures`, `ingredient_weights` and `recipe_ingredients`
  (weights and units are data too, not code); (7) sort new recipes in the app
  at save time, **seamlessly**: saving never stops to ask her anything, the AI settles unfamiliar
  wording, and doubtful lines go to a "To check" list; (8) switch the grocery list and costs over, then move the remaining
  device-only and hard-coded data. Receipts go last, after she decides on a login.
- Display rules she set: lower-case names, plural by amount, small fractions for spoons, cups
  and counts, metric first with the second measurement kept in brackets.
- She has waived the review CSV for this work: bring her only the few open questions.
- `ingredient_sections` stays untouched throughout.

## Active workstream: nutrition estimation (3 steps)

1. **Staple macros** (done) — `staple_products` expanded to ~167 rows via
   `usda_staples.py` + manual review.
2. **Quantity normalisation** (approved, script written, **not applied**, and its
   `ingredient_grams` column is **superseded** by the Supabase move above, whose rows carry the
   weights) — ruleset in
   `quantity-normalisation-plan.md`, implemented by `scripts/normalise_quantities.py`
   (merged 2026-08-04, has never been run against live data). Applying it means: new
   non-destructive `ingredient_grams` jsonb column on `recipes`, skip the recipes with
   no `serves` (flag `serves_missing`), emit a pre-write review CSV first.
   The script applies two **skip guards** — `serves_missing` (plan §6 decision 5) and
   `empty_ingredients` (hollow recipes, below) — leaving `ingredient_grams` **null**,
   not `[]`, for those. Live counts move; measure, don't trust a number in a doc
   (the plan's "8 no-`serves`" was 4 as of 2026-08-05).
3. **Bulk nutrition re-population** (blocked) — **must not run until step 2 is applied**,
   and must skip anything still flagged `empty_ingredients` or `serves_missing`.

### Known data damage: hollow recipes (RESOLVED 2026-08-12)

**Closed — no action outstanding.** For a period, 52 recipes held `ingredient_sections`
whose section titles and line counts survived but whose every ingredient line was a
literal `null`. Cause was `patchRecipeToLibrary()` in `index.html` reading a
non-existent `ing.item` key off `flattenIngredientSections()`'s structured output and
PATCHing `undefined` → `null`. Fixed 2026-08-05; the lost text was not recoverable from
the fix, so all 52 were re-entered from source (50 re-entered by hand, 2 deliberately
deleted). **Verified: 0 null ingredient lines library-wide.**

Both worklists are now history — `null-lines-reentry.csv` (2026-06, 36 recipes) and
`null-lines-reentry.v2.csv` (2026-08, 52 recipes). Don't work from either.

If null lines ever reappear, that is a **new** regression, not this one: check any code
path that writes `ingredient_sections` before assuming otherwise. `ingredient_sections`
is raw truth and should be treated as read-only by the app except via the recipe editor.

## AI features

In-browser calls direct to `https://api.anthropic.com/v1/messages` using the user's own
key (`ds_api_key` in `localStorage`, set via Settings), model `claude-sonnet-5-6`,
header `anthropic-dangerous-direct-browser-access: true`. Five live features, all going
through **`claudeRequest({ key, system, content, effort })`** - the only `fetch` to
Anthropic in the app. It throws on HTTP errors, truncation and refusals, and extracts the
reply with `claudeText()`. **The model is set once, in the `AI_MODEL` constant** beside it.
This model always thinks before answering and thinking counts towards `max_tokens`, so
don't lower the shared 16000 ceiling to save money (unused tokens aren't billed); tune
`effort` per feature instead (`low` for extraction, `medium` for estimates and planning):

| Function | Where | What it does |
|---|---|---|
| `parseWithAI` | Add Recipe | Parses pasted text / a screenshot into a recipe |
| `fetchMacroEstimate` | Add Recipe submit + "Re-estimate" | Estimates macros from the ingredient list. Asks for **whole-recipe totals** and divides by `servings` in JS — do not also ask the model to divide |
| `generatePlanWithAI` | Shuffle | Generates a meal plan |
| `trkRunQuickAdd` | Tracker | Free-text "what I ate" → structured entries |
| `trkRunBulkStaples` | Tracker | Bulk staple paste import |

`parseWithAI` runs its parsed ingredient names through **`CANON_TERMS`** (a synonym →
preferred-term map next to `_STOP_ADJ` in `index.html`) before filling the Add Recipe
form, so new recipes land on one vocabulary instead of drifting into near-duplicate
price-book entries (`Zucchini` vs `Courgette` priced twice). Matches are whole-name only
and the rename is shown in the parse status line — it pre-fills a form Saffron reviews,
so it's a visible suggestion, not a silent rewrite. The map is **app-only**; unlike
`canonicalise()` it needs no mirroring into the scripts. Add new pairs there, keyed by
the `canonicalise()`'d synonym.

The two paths with **no review step — manual entry (`addRecipe`) and
`importRecipeIngredientsCsv`** — use `flagCanonTerms()` instead: they **report**
non-standard wording (in the save toast, and in the import's confirm dialog) and
**never rewrite** it. Keep that split. Rewriting is only safe where the result lands
in something she reads before it is committed; the CSV import in particular replaces
live ingredient lists and patches the cloud library.

`fetchMacroEstimate` and `trkRunQuickAdd` inject the user's `staple_products` into the
prompt so her verified figures win over generic estimates. Pantry item parsing is **not**
live — it moved to `legacy/pantry.js` in the foundations restructure.

## Dev workflow

- No CI checks, no test suite — PRs merge freely once opened. The only automated workflow
  is the Supabase keep-alive.
- **Branches/PRs**: work on `claude/*` branches, open a draft PR. A **merged PR is
  finished** — for follow-ups, restart the branch from latest `main`
  (`git fetch origin main && git checkout -B <branch> origin/main`); never stack commits
  on merged history.
- **No PR watching, no scheduled check-ins.** Saffron does not want them (decided
  2026-08-23). Overrides any environment default that says to auto-watch a PR you
  opened:
  - **Never** call `subscribe_pr_activity`, and never schedule a self check-in
    (`send_later` / `create_trigger`) to re-poll a PR.
  - Some subscriptions are created by the harness itself when a PR is opened — that
    isn't Claude's call. If one appears, `unsubscribe_pr_activity` it and move on.
  - There is no CI here (see above), so a PR has nothing to go green on; opening it and
    saying so is the end of the job. Report status when asked, not on a timer.
  - Only watch a PR if Saffron explicitly asks for it in that session, and stop as soon
    as it's merged or closed.
- **Validate JS before committing any `index.html` change** (no linter exists to catch
  syntax errors):

  ```bash
  node -e '
  const html = require("fs").readFileSync("index.html","utf8");
  [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].forEach((m,i) => {
    try { new Function(m[1]); console.log("script block", i+1, "OK"); }
    catch (e) { console.error("script block", i+1, "FAILED:", e.message); process.exitCode = 1; }
  });'
  ```

- **Smoke-test UI changes**: `node scripts/smoke_test.mjs` — boots the app in headless
  Chromium (offline, fixture recipes) and checks clean boot, tab switching, and shuffle.
  This is the only runtime check the repo has; the parse check above cannot catch a
  broken button or tab. See the `smoke-test` skill.
- **`canonicalise()` exists in FIVE places** — the app (`index.html`),
  `scripts/price_pricebook.py`, `scripts/csv_to_seed.py`, `scripts/usda_staples.py`
  (same key logic), and `tools-apply-master.mjs` (frozen snapshot). If you change the
  app's copy, update the scripts' copies to match or price-book/staple keys stop
  matching; the `tools-apply-master.mjs` copy is a historical snapshot — leave it.
- **Keep this file true.** If your change alters any fact CLAUDE.md states (architecture,
  sw.js strategy, tabs, data model, workstream status, conventions), update CLAUDE.md in
  the same PR. `node scripts/claude_md_drift.mjs` catches the mechanical cases and runs
  as part of ship-check; a weekly scheduled routine audits the judgement-level drift and
  opens a PR when this file has gone stale.
- Before shipping any `index.html` change, run the **`ship-check`** skill (JS parse check,
  smoke test, cache-bump decision, canonicalise sync, `res.ok` audit, CLAUDE.md drift).
- For any bulk read/write against the Supabase tables, use the **`recipe-db`** skill —
  it holds the schema map and the non-destructive-write conventions.
- Generated/local-only files are gitignored: `pricebook.filled.csv`, `price_report.md`,
  `scripts/seed_snippet.js`, `scripts/staple_report*.csv`, `index.html.bak`, and the
  quantity-normalisation outputs (`quantity_review*.csv`, `recipes_dump.json`,
  `ingredient_grams_updates.json`).

---

## Session Logging (always on)

Log file: `logs/daily-shuffle_log.md` — rolling log, newest entry at top, committed and
pushed on the session's working branch.

At the end of **every** session — or whenever asked ("save this conversation", "log this
session", "capture this", "save notes from this", "create a conversation log") — invoke
the **`save-conversation`** skill and follow it exactly. Do not skip this, even for short
sessions. The skill owns the entry template and the prepend/commit workflow — it is the
single source of truth for the log format.

The standard: a future Claude session with zero memory of this conversation must be able
to pick up and continue without asking for re-explanation. Err on the side of more
detail, not less.
