// Daily Shuffle — the online recipe is the real one (Supabase move, step 5b)
//
// Runs the app against a pretend Supabase that follows the real one's rules:
// only `ready` recipes can be seen, a save that matches nothing still answers
// 200, and nothing can be deleted. Checks that edits go up, corrections come
// down, failed saves are kept, old device copies become a choice, and deleted
// recipes stay deleted. Offline: nothing here touches the real database.
//
// Run:  node scripts/online_copy_test.mjs            the checks
//       node scripts/online_copy_test.mjs --plant    also breaks copies of the app
//                                                    on purpose; each must be caught
// Exit 0 = all passed (and, with --plant, every planted fault was caught).

import { createRequire } from 'module';
import { execSync } from 'child_process';
import http from 'http';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const require = createRequire(import.meta.url);
let chromium;
try { ({ chromium } = require('playwright')); }
catch { ({ chromium } = require(path.join(execSync('npm root -g').toString().trim(), 'playwright'))); }

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const APP = fs.readFileSync(path.join(ROOT, 'index.html'), 'utf8');

// ── the pretend database ────────────────────────────────────────────────────
const COLUMNS = new Set(['id', 'name', 'meal_type', 'protein_source', 'cuisine', 'serves', 'batch_friendly', 'tags', 'notes', 'ingredient_sections', 'method_steps', 'creator_handle', 'creator_name', 'calories', 'protein_g', 'carbs_g', 'fat_g', 'cost_tier', 'prep_cook_time', 'craving_tags', 'subtitle', 'import_status', 'review_flags', 'is_hidden', 'created_at', 'updated_at', 'fibre_g', 'sugar_g', 'gi_estimate', 'meal_types', 'carb_type', 'tips', 'storage']);
const uuid = n => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const clone = x => JSON.parse(JSON.stringify(x));
const LINES = [{ qty: 2, unit: 'each', name: 'eggs', note: null }, '2 avocados', '200g flour, sifted', '1 ½ cups milk of choice', 'Salt and pepper, to taste', '3–4 tbsp soy sauce (light)', { qty: 1, unit: 'tbsp', name: 'honey', note: null }];
const recipe = (n, over = {}) => ({
  id: uuid(n), name: `Recipe ${n}`, meal_type: 'dinner', meal_types: ['dinner'], protein_source: 'chicken', cuisine: 'british', serves: 2,
  tags: null, notes: null, ingredient_sections: [{ section_title: null, ingredients: clone(LINES) }, { section_title: 'For the sauce', ingredients: ['1 lime, juiced'] }],
  method_steps: ['Chop', 'Cook'], creator_handle: '@cook', calories: 500, protein_g: 40, carbs_g: 50, fat_g: 15, cost_tier: '£', prep_cook_time: '20 min',
  craving_tags: [], subtitle: 'Tasty', import_status: 'ready', carb_type: 'rice', tips: null, storage: null, updated_at: '2026-08-01T10:00:00.123456+00:00', ...over,
});
const database = (...rows) => ({ rows, writes: [], mode: 'ok', nextId: 5000, before: null });

async function answer(db, route) {
  const req = route.request(), url = new URL(req.url()), method = req.method();
  const reply = (status, json) => route.fulfill({ status, json, headers: { 'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': '*', 'Access-Control-Allow-Methods': '*' } });
  if (method === 'OPTIONS') return reply(200, {});
  if (url.pathname.endsWith('/rpc/set_recipe_deleted')) { // the database function of the same name
    if (db.mode === 'offline') return route.abort();
    if (db.mode === 'refuses-saves') return reply(500, { message: 'no' });
    const { recipe_id, deleted } = req.postDataJSON(), row = db.rows.find(r => r.id === recipe_id);
    if (row?.import_status === (deleted ? 'ready' : 'deleted')) row.import_status = deleted ? 'deleted' : 'ready';
    return reply(200, row ? row.import_status : null);
  }
  if (!url.pathname.endsWith('/rest/v1/recipes')) return reply(200, []);
  const stale = await db.before?.(method, url); // rows as they were when this request began
  if (db.mode === 'offline') return route.abort();
  if (db.mode === 'refuses-saves' && method !== 'GET') return reply(500, { message: 'no' });
  const q = [...url.searchParams].filter(([k]) => COLUMNS.has(k));
  const match = r => r.import_status === 'ready' && q.every(([k, v]) => v.startsWith('eq.') ? String(r[k]) === v.slice(3) : true);
  if (method === 'GET') return reply(200, clone((stale || db.rows).filter(match)));
  const body = req.postDataJSON?.() || {};
  const unknown = Object.keys(body).filter(k => !COLUMNS.has(k));
  if (unknown.length) return reply(400, { message: `no column ${unknown}` });
  if (method === 'PATCH') {
    if (body.import_status && body.import_status !== 'ready') return reply(401, { message: 'row-level security' });
    const hit = db.mode === 'matches-nothing' ? [] : db.rows.filter(match);
    hit.forEach(r => Object.assign(r, clone(body)));
    db.writes.push({ method, id: url.searchParams.get('id')?.slice(3), body, hit: hit.length });
    return reply(200, clone(hit));
  }
  if (method === 'POST') {
    const row = { ...recipe(0), ...clone(body), id: uuid(db.nextId++), updated_at: new Date().toISOString() };
    db.rows.push(row);
    db.writes.push({ method, id: row.id, body, hit: 1 });
    return db.mode === 'loses-reply' ? route.abort() : reply(201, [clone(row)]);
  }
  return reply(200, []);
}

// ── harness ─────────────────────────────────────────────────────────────────
const versions = [APP]; // the app, then any deliberately broken copies, at /0/, /1/, …
const server = http.createServer((req, res) => {
  const v = req.url.match(/^\/(\d+)\/index\.html$/);
  res.writeHead(v || req.url === '/blank' ? 200 : 404, { 'Content-Type': 'text/html' });
  res.end(v ? versions[v[1]] : 'blank');
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch();

// What an old app version left on the device for one recipe.
const oldCopy = (row, over = {}) => ({
  name: row.name, description: row.subtitle, mealTypes: row.meal_types, proteinSource: row.protein_source, cuisine: row.cuisine, cravings: [], carbType: row.carb_type,
  servings: row.serves, prepTime: row.prep_cook_time, costTier: row.cost_tier, source: '@cook', instagramUrl: 'https://www.instagram.com/cook', notes: '',
  // Split up the way the app did it at the time: some lines never split at all.
  ingredients: [{ qty: 2, unit: null, name: 'eggs', note: null }, { qty: 2, unit: null, name: 'avocados', note: null }, { qty: null, unit: null, name: '200g flour, sifted', note: null }, { qty: 1.5, unit: 'cups', name: 'milk of choice', note: null },
    { qty: null, unit: 'g', name: 'Salt and pepper, to taste', note: null }, { qty: 3.5, unit: 'tbsp', name: 'soy sauce', note: 'light' }, { qty: 1, unit: 'tbsp', name: 'honey', note: null },
    { group: 'For the sauce', qty: 1, unit: null, name: 'lime, juiced', note: null }],
  method: ['Chop', 'Cook'], ...over,
});

async function checksFor(version, log) {
  const results = [], pages = [];
  const check = (name, ok, detail = '') => { results.push({ name, ok: !!ok }); if (log) console.log(`${ok ? '✅' : '❌'} ${name}${detail && !ok ? ` — ${detail}` : ''}`); };

  async function device(db, stored = {}, { init } = {}) {
    const ctx = await browser.newContext({ serviceWorkers: 'block' });
    const page = await ctx.newPage();
    pages.push(page);
    page.setDefaultTimeout(6000);
    page.errors = []; page.on('pageerror', e => page.errors.push(e.message));
    page.on('dialog', d => d.accept());
    await page.route(u => u.origin !== base, r => r.request().url().includes('supabase.co') ? answer(db, r).catch(() => {}) : r.abort());
    await page.goto(`${base}/blank`);
    await page.evaluate(s => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, typeof v === 'string' ? v : JSON.stringify(v)); }, { ds_pb_seeded_v2: '1', ...stored });
    if (init) await page.addInitScript(init);
    page.reopen = async () => { await page.goto(`${base}/${version}/index.html`, { waitUntil: 'load' }); await settle(page); };
    await page.reopen();
    return page;
  }
  // Quiet for a moment: no requests on their way and nothing queued.
  const settle = async page => { await page.waitForLoadState('networkidle', { timeout: 6000 }).catch(() => {}); await page.evaluate(() => _sendChain).catch(() => {}); await page.waitForTimeout(150); };
  const refresh = async page => { await page.evaluate(() => refreshLibrary()); await settle(page); };
  const store = (page, k) => page.evaluate(k => JSON.parse(localStorage.getItem(k) || 'null'), k);
  const shown = (page, n) => page.evaluate(id => { const r = getRecipeById(id), fd = RECIPE_FULL_DATA[id] || {}; return r && { ...r, ...fd, lines: (fd.ingredients || []).map(ingredientLineText) }; }, typeof n === 'number' ? uuid(n) : n);
  const names = page => page.evaluate(() => recipes.map(r => r.name));
  const banner = page => page.evaluate(() => { const b = document.getElementById('cloudBanner'); return b.style.display === 'none' ? '' : b.textContent; });
  const openEditor = (page, n) => page.evaluate(id => { closeRecipeReview(); closeModal(); openModal(id); const ed = document.getElementById('modal-tag-editor'); if (ed.style.display === 'none') openTagEditor(id); }, uuid(n));
  const save = async page => { await page.evaluate(() => document.querySelector('.btn-edit-save').click()); await settle(page); return page.evaluate(() => document.getElementById('editSavedNotice').textContent); };
  const editName = async (page, n, name) => { await openEditor(page, n); await page.evaluate(v => { document.getElementById('edit-name').value = v; }, name); return save(page); };
  const choose = async (page, n, keep) => { await page.evaluate(([id, i]) => { openRecipeReview(); document.querySelectorAll(`.review-item[data-id="${id}"] button`)[i].click(); }, [typeof n === 'number' ? uuid(n) : n, keep === 'online' ? 0 : 1]); await settle(page); };
  const saves = db => db.writes.filter(w => w.hit);

  const sections = {
    async 'edits go up'() {
      const db = database(recipe(1)), p = await device(db), original = JSON.stringify(db.rows[0].ingredient_sections);
      const said = await editName(p, 1, 'Renamed here');
      check('an edit made in the app reaches the online recipe', db.rows[0].name === 'Renamed here' && said.includes('✓ Saved'), said);
      check('changing the name sends the name and nothing else', saves(db).length === 1 && Object.keys(saves(db)[0].body).sort().join() === 'name,updated_at', JSON.stringify(saves(db)[0]?.body));
      check('...and leaves the original ingredient text exactly as written', JSON.stringify(db.rows[0].ingredient_sections) === original);
      await p.reopen();
      check('...and is still there after closing and reopening', (await shown(p, 1)).name === 'Renamed here' && !await banner(p));

      await openEditor(p, 1);
      check('saving without changing anything sends nothing', (await save(p)).includes('Nothing to save') && saves(db).length === 1);

      await p.evaluate(() => { _editorIngredients.find(x => x.name === 'honey').qty = '2'; });
      await save(p);
      const after = db.rows[0].ingredient_sections;
      check('changing one ingredient line keeps every other line exactly as written',
        JSON.stringify([...after[0].ingredients.slice(0, 6), ...after[1].ingredients]) === JSON.stringify([...LINES.slice(0, 6), '1 lime, juiced']) && after[0].ingredients[6].qty === 2 && after[0].section_title === null, JSON.stringify(after));

      await p.evaluate(() => { document.getElementById('edit-tips').value = 'Rest it'; document.getElementById('edit-storage').value = '3 days'; });
      await save(p);
      check('tips and storage notes are saved online', db.rows[0].tips === 'Rest it' && db.rows[0].storage === '3 days');

      await p.evaluate(async id => { RECIPE_FULL_DATA[id].nutrition = { kcal: 321, protein: 1, carbs: 2, fat: 3 }; queueEdit(id, { nutrition: RECIPE_FULL_DATA[id].nutrition }); await sendEdit(id); }, uuid(1));
      check('new macros are saved online', db.rows[0].calories === 321);
      check('no errors in the app', !p.errors.length, p.errors.join(' | '));
    },

    async 'corrections come down'() {
      const db = database(recipe(1, { notes: 'old note', tips: 'old tip' })), p = await device(db);
      Object.assign(db.rows[0], { name: 'Corrected online', notes: null, tips: null, calories: 111, ingredient_sections: [{ section_title: null, ingredients: ['5 figs'] }] });
      await refresh(p);
      let r = await shown(p, 1);
      check('a correction made online reaches the app', r.name === 'Corrected online' && r.lines.join() === '5 figs' && r.nutrition.kcal === 111, JSON.stringify(r));
      check('...including text that was cleared online', !r.notes && !r.tips);
      db.mode = 'offline';
      await p.reopen();
      r = await shown(p, 1);
      check('...and is still there with no signal', r.name === 'Corrected online' && r.lines.join() === '5 figs');
    },

    async 'failed saves'() {
      for (const [mode, label] of [['refuses-saves', 'refused'], ['offline', 'no signal'], ['matches-nothing', 'answered "fine" but changed nothing']]) {
        const db = database(recipe(1), recipe(2)), p = await device(db);
        db.mode = mode;
        const said = await editName(p, 1, 'Must survive');
        check(`save ${label}: says so`, said.includes('⚠') && (await banner(p)).includes('not online yet'), said);
        await p.reopen();
        check(`save ${label}: the edit is kept after closing and reopening`, (await shown(p, 1)).name === 'Must survive' && db.rows[0].name === 'Recipe 1');
        db.mode = 'ok';
        await p.reopen();
        check(`save ${label}: sent by itself once saving works again`, db.rows[0].name === 'Must survive' && !await banner(p), db.rows[0].name);
      }
      const db = database(recipe(1)), p = await device(db);
      db.mode = 'offline';
      await editName(p, 1, 'Kept');
      db.mode = 'ok';
      await p.evaluate(() => window.dispatchEvent(new Event('online')));
      await settle(p); await settle(p);
      check('signal returns while the app is open: the edit is sent', db.rows[0].name === 'Kept');
    },

    async 'changed in both places'() {
      for (const keep of ['online', 'device']) {
        const db = database(recipe(1)), p = await device(db);
        await openEditor(p, 1);
        await p.evaluate(() => { document.getElementById('edit-name').value = 'From phone'; document.getElementById('edit-prepTime').value = '5 min'; });
        db.rows[0].name = 'From laptop'; // and the phone picks it up while the editor is open
        if (keep === 'device') await refresh(p);
        await save(p);
        const list = await p.evaluate(() => document.getElementById('reviewBody').textContent);
        check(`changed in both places (then ${keep}): nothing overwritten, both shown`, db.rows[0].name === 'From laptop' && list.includes('From phone') && list.includes('From laptop'), db.rows[0].name);
        await p.reopen();
        check(`changed in both places (then ${keep}): the choice waits`, (await banner(p)).includes('two versions'));
        await choose(p, 1, keep);
        const want = keep === 'online' ? 'From laptop' : 'From phone';
        check(`changed in both places: keeping ${keep} works, here and online`, db.rows[0].name === want && (await shown(p, 1)).name === want && !await banner(p), db.rows[0].name);
        check(`changed in both places (${keep}): the change that didn't clash is saved too`, db.rows[0].prep_cook_time === '5 min');
      }
    },

    async 'old copies on the device'() {
      const db = database(...[1, 2, 3, 4, 5, 6].map(n => recipe(n)));
      db.rows[2].ingredient_sections = [{ section_title: null, ingredients: [...LINES.filter(l => l !== '2 avocados'), '3 figs'] }];
      const before = JSON.stringify(db.rows);
      const stored = { ds_overrides: {
        [uuid(1)]: oldCopy(recipe(1)), [uuid(2)]: oldCopy(recipe(2), { name: 'My better name', notes: 'phone note' }), [uuid(3)]: oldCopy(recipe(3)),
        [uuid(4)]: oldCopy(recipe(4), { tips: 'Only ever here' }), [uuid(5)]: oldCopy(recipe(5), { name: 'Phone five' }), [uuid(6)]: oldCopy(recipe(6), { name: 'Deleted here' }),
      }, ds_recipe_cache_at: new Date().toISOString(), ds_recipe_cache: [], ds_hidden_recipes: [uuid(6)] };
      const p = await device(db, stored);
      const picks = await store(p, 'ds_recipe_choices');
      check('an identical old copy is cleared without asking, however its lines were split', !(uuid(1) in picks), JSON.stringify(picks[uuid(1)]));
      check('old copies that differ are listed, and only those', Object.keys(picks).sort().join() === [2, 3, 5, 6].map(uuid).join(), Object.keys(picks).join());
      check('only the fields that differ are listed', Object.keys(picks[uuid(2)] || {}).sort().join() === 'name,notes', JSON.stringify(picks[uuid(2)]));
      check('the online version is shown meanwhile', (await shown(p, 2)).name === 'Recipe 2' && (await shown(p, 3)).lines.includes('3 figs'));
      check('tips that only existed here go online', db.rows[3].tips === 'Only ever here');
      const untouched = clone(db.rows); untouched[3].tips = null; untouched[3].updated_at = recipe(4).updated_at;
      check('no other old copy is sent online by itself', JSON.stringify(untouched) === before);
      await p.evaluate(() => syncRecipesNow()); await settle(p);
      check('"Check recipes now" doesn’t send undecided copies either', db.rows[1].name === 'Recipe 2' && db.rows[4].name === 'Recipe 5');
      await p.reopen();
      check('undecided copies are still there after reopening', Object.keys(await store(p, 'ds_recipe_choices')).length === 4);
      const list = await p.evaluate(() => { openRecipeReview(); return document.querySelector('.review-item[data-id$="3"]').textContent; });
      check('the list shows which ingredient lines differ', list.includes('3 figs') && list.includes('avocados') && !list.includes('honey'), list);
      check('a recipe deleted here isn’t asked about', !await p.evaluate(() => recipesToChoose().some(x => x.changes.name === 'Deleted here')));
      await p.evaluate(() => deleteHiddenOnline()); await settle(p);
      await choose(p, 2, 'device');
      check('keeping this device’s copy sends just those fields', db.rows[1].name === 'My better name' && db.rows[1].notes === 'phone note' && JSON.stringify(db.rows[1].ingredient_sections) === JSON.stringify(recipe(2).ingredient_sections));
      await p.evaluate(() => keepAllOnline()); await settle(p);
      check('"Keep online for all" settles the rest and changes nothing online', !await banner(p) && db.rows[4].name === 'Recipe 5' && !Object.keys(await store(p, 'ds_recipe_choices')).length);
      await p.reopen();
      check('settled copies don’t come back', !await banner(p) && (await shown(p, 2)).name === 'My better name' && (await shown(p, 5)).name === 'Recipe 5');

      const off = database(recipe(1)); off.mode = 'offline';
      const cache = { ...clone(recipe(1)), mealTypes: ['dinner'] };
      const q = await device(off, { ds_overrides: { [uuid(1)]: oldCopy(recipe(1), { name: 'Edited long ago' }) }, ds_recipe_cache: [{ id: uuid(1), name: cache.name, mealTypes: ['dinner'], cuisine: 'british', proteinSource: 'chicken' }] });
      check('first opened with no signal: old edits still show and are kept', (await shown(q, 1)).name === 'Edited long ago' && uuid(1) in await store(q, 'ds_overrides'));
    },

    async 'deleted recipes'() {
      const porridge = { id: uuid(90), name: 'Apple & Cinnamon Protein Porridge', mealTypes: ['breakfast'], cuisine: 'british', proteinSource: 'proteinpowder' };
      const soup = { ...porridge, id: uuid(92), name: 'Deleted Soup' };
      // Three ways a copy can linger: saved as "custom", only as an old edit, or both.
      const db = database(...[1, 2, 3].map(n => recipe(n)));
      const p = await device(db, {
        ds_recipe_cache: [porridge], ds_recipe_cache_at: new Date().toISOString(), ds_custom_recipes: [porridge, soup],
        ds_overrides: { [uuid(92)]: { ...soup, ingredients: [] }, [uuid(91)]: { name: 'Whole Roast Chicken', mealTypes: ['dinner'], ingredients: [] } },
      });
      const clean = async () => { const n = await names(p); return n.length === 3 && !n.some(x => /Porridge|Roast|Soup/.test(x)); };
      check('the two deleted recipes disappear from the app', await clean(), (await names(p)).join());
      check('...and are named, not dropped silently', /3 recipes are no longer online/.test(await banner(p)) && await p.evaluate(() => { openRecipeReview(); const t = document.getElementById('reviewBody').textContent; return t.includes('Porridge') && t.includes('Whole Roast Chicken'); }));
      await p.evaluate(() => { saveCustom(); saveOverrides(); return syncRecipesNow(); }); await settle(p); await p.reopen();
      check('...and nothing puts them back online', db.rows.length === 3 && !db.writes.length, JSON.stringify(db.writes));
      await p.evaluate(() => dismissRemoved()); await p.reopen();
      check('...or back in the app, once dismissed and reopened', await clean() && !await banner(p) && !JSON.stringify(await p.evaluate(() => ({ ...localStorage }))).includes('Porridge'));

      // a recipe deleted online while this device still shows it, and is editing it
      await openEditor(p, 2);
      db.rows.splice(1, 1);
      await p.evaluate(() => { document.getElementById('edit-notes').value = 'precious'; });
      const said = await save(p);
      check('editing a recipe that has gone online: says so, keeps the edit, doesn’t recreate it', said.includes('no longer online') && db.rows.length === 2 && JSON.stringify(await store(p, 'ds_removed_recipes')).includes('precious'), said);
      await p.evaluate(id => addBackRemoved(id), uuid(2)); await settle(p);
      check('"Add back" uploads it once, with the edit', db.rows.length === 3 && db.rows[2].name === 'Recipe 2' && db.rows[2].notes === 'precious' && !await banner(p));

      // faults that must not look like deletions
      const big = database(...Array.from({ length: 10 }, (_, i) => recipe(i + 1))), b = await device(big);
      const all = big.rows; big.rows = all.slice(0, 2); await refresh(b);
      check('a list that suddenly halves removes nothing from the device', (await names(b)).length === 10);
      big.rows = []; await refresh(b); big.rows = all;
      check('an empty reply removes nothing either', (await names(b)).length === 10);

    },

    async 'deleting in the app'() {
      const db = database(...[1, 2, 3, 4].map(n => recipe(n))), p = await device(db), other = await device(db);
      const del = async (page, n) => { await page.evaluate(id => { openModal(id); return deleteRecipe(id); }, uuid(n)); await settle(page); };
      await p.evaluate(() => { generatePlan(); });
      await del(p, 1);
      check('Delete in the app deletes the online recipe, and keeps the row', db.rows[0].import_status === 'deleted' && db.rows.length === 4 && (await p.textContent('#toast')).includes('deleted ✓'));
      await p.reopen(); await refresh(p);
      check('...it stays gone here, with nothing left to sort out', !(await names(p)).includes('Recipe 1') && !await banner(p), await banner(p));
      await refresh(other);
      check('...and goes from the other device, which says so', !(await names(other)).includes('Recipe 1') && (await banner(other)).includes('no longer online'));
      await p.evaluate(() => { openSettings(); document.querySelector('#deletedList button').click(); }); await settle(p); await settle(p);
      check('"Put back" in Settings restores it, here and online', db.rows[0].import_status === 'ready' && (await names(p)).includes('Recipe 1') && JSON.stringify(db.rows[0].ingredient_sections) === JSON.stringify(recipe(1).ingredient_sections));

      await del(p, 2); await refresh(other);
      await other.evaluate(id => addBackRemoved(id), uuid(2)); await settle(other);
      check('"Add back" on the other device restores the same recipe, not a second one', db.rows.length === 4 && db.rows[1].import_status === 'ready' && (await names(other)).includes('Recipe 2') && !Object.keys(await store(other, 'ds_recipe_choices')).length);

      for (const mode of ['offline', 'refuses-saves']) {
        db.mode = mode;
        await del(p, 3);
        check(`delete with saving ${mode}: hidden here, and says it isn’t done online`, db.rows[2].import_status === 'ready' && (await p.textContent('#toast')).includes('not deleted online yet') && (await banner(p)).includes('waiting to be deleted'));
        db.mode = 'ok';
        await p.reopen();
        check(`delete with saving ${mode}: done by itself later`, db.rows[2].import_status === 'deleted' && !await banner(p));
        await p.evaluate(id => putBackRecipe(id), uuid(3)); await settle(p);
      }
      db.mode = 'offline'; await editName(p, 4, 'Edited, then deleted'); db.mode = 'ok'; await del(p, 4);
      check('an edit waiting on a deleted recipe is saved first, so putting it back includes it', db.rows[3].name === 'Edited, then deleted' && db.rows[3].import_status === 'deleted', db.rows[3].name);
      check('no errors while deleting, even for recipes in the current plan', !p.errors.length && !other.errors.length, p.errors.concat(other.errors).join(' | '));

      const old = database(recipe(1), recipe(2), recipe(3)), q = await device(old, { ds_hidden_recipes: [uuid(1), uuid(2)] });
      check('recipes an older version only hid: named, and not deleted without asking', (await banner(q)).includes('2 recipes you deleted here are still online') && old.rows.every(r => r.import_status === 'ready'));
      await q.evaluate(id => putBackRecipe(id), uuid(1)); await settle(q);
      await q.evaluate(() => deleteHiddenOnline()); await settle(q);
      check('...and each can be put back or deleted online', old.rows.map(r => r.import_status).join() === 'ready,deleted,ready' && !await banner(q));
    },

    async 'recipes only on this device'() {
      const local = (id, name) => ({ id, name, mealTypes: ['dinner'], cuisine: 'british', proteinSource: 'chicken', carbType: 'rice', servings: 2, prepTime: '20 min', costTier: '£', description: 'Tasty', cravings: [], instagramUrl: '', notes: '' });
      const db = database(recipe(1), recipe(2));
      const p = await device(db, { ds_custom_recipes: [local(111, 'Brand new'), local(222, 'Recipe 1'), local(333, 'Recipe 2')], ds_favourites: [222],
        ds_overrides: { 111: { ...oldCopy(recipe(9)), name: 'Brand new', tips: 'Mine' }, 222: oldCopy(recipe(1)), 333: { ...oldCopy(recipe(2)), notes: 'differs' } } });
      check('a recipe that never uploaded goes online, tips and all', db.rows.filter(r => r.name === 'Brand new').length === 1 && db.rows[2]?.tips === 'Mine');
      check('one already online under the same name isn’t uploaded twice', db.rows.length === 3 && await p.evaluate(id => favourites.has(id), uuid(1)), db.rows.map(r => r.name).join());
      check('same name but different contents: a choice, not a duplicate', (await banner(p)).includes('two versions'));
      await choose(p, '333', 'device');
      check('"Keep both" uploads it as a second recipe', db.rows.filter(r => r.name === 'Recipe 2').length === 2 && !await banner(p));
      const count = db.rows.length;
      await p.reopen();
      check('nothing is uploaded again on reopening', db.rows.length === count && (await names(p)).length === count);

      const lost = database(recipe(1)); lost.mode = 'loses-reply';
      const q = await device(lost, { ds_custom_recipes: [local(444, 'Lost reply')], ds_overrides: { 444: { ...oldCopy(recipe(9)), name: 'Lost reply', instagramUrl: '' } } });
      lost.mode = 'ok'; await q.reopen();
      check('an upload whose reply was lost isn’t repeated', lost.rows.filter(r => r.name === 'Lost reply').length === 1, String(lost.rows.length));
    },

    async 'awkward timing'() {
      const db = database(recipe(1)), p = await device(db);
      // a refresh that started first but lands after a save must not show the old version
      let hold, held = new Promise(r => { hold = r; }), first = true;
      db.before = async (method, url) => { if (method === 'GET' && !url.searchParams.get('id') && first) { first = false; const then = clone(db.rows); await held; return then; } };
      const slow = p.evaluate(() => refreshLibrary());
      await p.waitForTimeout(100);
      await editName(p, 1, 'Newer');
      hold();
      await slow; db.before = null;
      check('a slow refresh doesn’t undo a save that overtook it', (await shown(p, 1)).name === 'Newer', (await shown(p, 1)).name);

      // another device saves between this one's check and its save
      const d2 = database(recipe(1)), q = await device(d2);
      d2.before = async method => { if (method === 'PATCH') { d2.before = null; Object.assign(d2.rows[0], { name: 'Other device', updated_at: '2026-12-31T00:00:00+00:00' }); } };
      await editName(q, 1, 'This device');
      check('a save from another device at the same moment isn’t overwritten', d2.rows[0].name === 'Other device' && (await shown(q, 1)).name === 'This device', d2.rows[0].name);

      // device full
      const d3 = database(recipe(1));
      const f = await device(d3, { ds_overrides: { [uuid(1)]: oldCopy(recipe(1), { name: 'Old but mine' }) } }, { init: () => {
        const real = Storage.prototype.setItem;
        Storage.prototype.setItem = function (k, v) { if (k === 'ds_recipe_choices') throw new DOMException('full', 'QuotaExceededError'); return real.call(this, k, v); };
      } });
      check('device full: the old copy is kept rather than lost', (await store(f, 'ds_overrides'))[uuid(1)]?.name === 'Old but mine');
    },

    async 'two avocados'() {
      const p = await device(database(recipe(1)));
      const r = await p.evaluate(id => {
        const agg = Object.values(_groceryAggregate([{ dinner: getRecipeById(id) }])).find(x => /avocado/i.test(x.displayName));
        openModal(id); openTagEditor(id);
        return { unit: agg.unit, qty: agg.qty, editor: _editorIngredients[1].unit, select: document.querySelectorAll('#editor-ingredients-list select')[1].value };
      }, uuid(1));
      check('"2 avocados" is two avocados on the grocery list, not 2 g', r.unit === 'each' && r.qty === 2, JSON.stringify(r));
      check('opening the editor doesn’t turn it into grams', r.editor === '' && r.select === '');
    },

    async 'real ingredient lines'() {
      // Every line the library held when it was last sorted by hand: change one
      // other line of its recipe, and it must go back exactly as it was.
      const csv = fs.readFileSync(path.join(ROOT, 'recipe-ingredient-normalisation.final.csv'), 'utf8');
      const p = await device(database(recipe(1)));
      const r = await p.evaluate(text => {
        const [head, ...rows] = _parseCsv(text), at = head.indexOf('original_line');
        const lines = [...new Set(rows.map(x => x[at]).filter(x => x && x.trim()))], bad = [];
        for (let i = 0; i < lines.length; i += 12) {
          const raw = lines.slice(i, i + 12), stored = [{ section_title: 'A', ingredients: raw }];
          const opened = flattenIngredientSections(stored).map(x => ({ group: x.group, qty: x.qty == null ? null : parseFloat(x.qty), unit: x.unit || null, name: x.name.trim(), note: x.note?.trim() || null }));
          const back = buildIngredientSections([...opened, { group: 'A', qty: 1, unit: null, name: 'new line', note: null }], stored)[0].ingredients;
          raw.forEach((x, j) => { if (back[j] !== x) bad.push(x); });
        }
        return { total: lines.length, bad };
      }, csv);
      check(`real ingredient lines come back exactly as written (${r.total - r.bad.length} of ${r.total})`, r.total > 2500 && !r.bad.length, r.bad.slice(0, 5).join(' | '));
    },
  };

  await Promise.all(Object.entries(sections).map(async ([name, fn]) => {
    try { await fn(); } catch (e) { check(`${name}: ran to completion`, false, e.message.split('\n')[0]); }
  }));
  await Promise.all(pages.map(p => p.context().close()));
  return results;
}

// ── planted faults: each breaks the app in one way the checks must notice ───
const PLANTS = [
  ['the device copy wins again', 'if (Object.keys(diff).length) recipeChoices[id] = { ...recipeChoices[id], ...diff };', 'if (Object.keys(diff).length) { queueEdit(id, diff); }'],
  ['differing copies dropped silently', 'if (Object.keys(diff).length) recipeChoices[id] = { ...recipeChoices[id], ...diff };', ''],
  ['a failed save throws the edit away', "if (!res.ok) throw new Error(`HTTP ${res.status}`);\n  const [saved]", "if (!res.ok) delete recipeEdits[id];\n  const [saved]"],
  ['a save that changed nothing counts as saved', "if (!saved) throw new Error('the recipe changed while saving');", "if (!saved) { delete recipeEdits[id]; saveRecipeStores(); return 'saved'; }"],
  ['online changes not noticed', 'if (conflictingFields(edit, online).length) {', 'if (false) {'],
  ['simultaneous saves not noticed', '&updated_at=eq.${encodeURIComponent(row.updated_at)}', ''],
  ['deleted recipes kept as "custom"', 'if (missingIsRemoved) for (const r of leftovers)', 'if (false) for (const r of leftovers)'],
  ['deleted recipes uploaded again', "recipes.filter(r => typeof r.id === 'number' && r.id !== 0)", 'recipes.filter(r => r.id !== 0 && !cloudCopies.has(r.id))', ['if (missingIsRemoved) for (const r of leftovers)', 'if (false) for (const r of leftovers)']],
  ['a short list treated as deletions', 'rows.length >= cloudCopies.size / 2', 'true'],
  ['every ingredient line rewritten', 'original !== undefined ? original :', ''],
  ['duplicates uploaded', 'const twin = sameNameOnline(r);', 'const twin = null;'],
  ['tips not sent', "else if (f === 'tips') col.tips = v || null;", ''],
  ['waiting edits never retried', "if (!recipeEdits[id]?.conflict) await sendEdit(id);", ';'],
  ['a slow refresh wins', 'while (writes !== _onlineWrites)', 'while (false)'],
  ['a full device loses old copies', 'if (!saveRecipeStores()) { [recipeEdits, recipeChoices] = JSON.parse(before); return; }', 'saveRecipeStores();'],
  ['blank units become grams in the editor', "unit: ing.unit || '', name: ing.name || ''", "unit: ing.unit || 'g', name: ing.name || ''"],
  ['grocery counts as grams', "x:'each', '':'each' }", "x:'each', '':'g' }"],
  ['cleared text online still shows here', "tips: row.tips || '',", 'tips: row.tips || undefined,', ['Object.assign(fd, fullDataFromRow(row));', 'for (const [k, v] of Object.entries(fullDataFromRow(row))) if (v) fd[k] = v;']],
  ['failed delete hidden', "ok ? 'Recipe deleted ✓' : '⚠ Hidden here, but not deleted online yet. The app will try again later'", "'Recipe deleted ✓'"],
  ['a failed delete counts as done', "if (!res.ok) throw new Error(`HTTP ${res.status}`);\n  return res.json();", "return res.ok ? res.json() : 'deleted';"],
  ['deletes never retried', 'for (const id of waitingDeletes()) await sendDelete(id);', ''],
  ['an edit lost when its recipe is deleted', 'await _sendEdit(id); // so', '{} // so'],
  ['add back makes a second copy', 'if (status !== null) {\n    if (status', 'if (false) {\n    if (status'],
  ['old hidden recipes not mentioned', 'if (hidden) say.push', 'if (false) say.push'],
];

const started = Date.now();
const results = await checksFor(0, true);
const failed = results.filter(r => !r.ok).length;
console.log(`\nonline copy test: ${results.length - failed}/${results.length} checks passed (${Math.round((Date.now() - started) / 1000)} s)`);
let missed = 0;
if (process.argv.includes('--plant')) {
  console.log('\nplanted faults:');
  const queue = [...PLANTS];
  await Promise.all([1, 2, 3].map(async () => {
    for (let plant; (plant = queue.shift());) {
      const [name, from, to, also] = plant;
      let html = APP, planted = true;
      for (const [a, b] of [[from, to], ...(also ? [also] : [])]) { planted &&= html.split(a).length === 2; html = html.replace(a, () => b); }
      if (!planted) { missed++; console.log(`❌ ${name} — could not be planted, the app's code has changed`); continue; }
      const caught = (await checksFor(versions.push(html) - 1, false)).filter(r => !r.ok);
      if (!caught.length) missed++;
      console.log(`${caught.length ? '✅ caught' : '❌ MISSED'}: ${name}${caught.length ? ` — by "${caught[0].name}"` : ''}`);
    }
  }));
  console.log(`\nplanted faults: ${PLANTS.length - missed}/${PLANTS.length} caught`);
}
await browser.close();
server.close();
process.exit(failed || missed ? 1 : 0);
