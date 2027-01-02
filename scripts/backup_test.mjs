// Daily Shuffle — backup and restore test (Supabase move, step 5a)
//
// Fills one pretend device with a value for every ds_* key the app has ever
// used, presses "Back up everything", restores the file on a second device, and
// compares every value. Also covers damaged files, a full device, cancelling,
// the phone share sheet and personal cloud sync. Offline: Supabase is stubbed.
//
// Run:  node scripts/backup_test.mjs            the checks
//       node scripts/backup_test.mjs --plant    the checks, then the same checks
//                                               against deliberately broken copies
//                                               of the app, each of which must fail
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

// ── the pretend device ──────────────────────────────────────────────────────
const SECRETS = {
  ds_api_key: 'sk-ant-api03-PRETENDKEYPRETENDKEYPRETENDKEY',
  ds_supabase_url: 'https://pretendpersonalproject.supabase.co',
  ds_supabase_key: 'pretend-personal-supabase-key-123456',
};
const uuid = n => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`;
const ing = n => Array.from({ length: 13 }, (_, i) => ({ qty: i + 0.5, unit: 'g', name: `ingredient ${n}-${i} “½ crème fraîche” 🥕`, note: 'finely chopped' }));
const method = Array.from({ length: 8 }, (_, i) => `Step ${i + 1}: stir, simmer and season until it is done. `.repeat(3));

function deviceData() {
  const now = new Date().toISOString();
  const recipes = Array.from({ length: 317 }, (_, i) => ({
    id: uuid(i), name: `Recipe ${i}`, mealTypes: [['breakfast', 'lunch', 'dinner', 'snack'][i % 4]], proteinSource: 'chicken',
    cuisine: 'british', cravings: [], carbType: 'none', servings: 2, prepTime: '20 min', costTier: '', source: '',
    instagramUrl: '', description: 'A pretend recipe', notes: '',
  }));
  const full = {}, overrides = {}, nutrition = {};
  for (const r of recipes) {
    full[r.id] = { ingredients: ing(r.id.slice(-3)), method, nutrition: { kcal: 500, protein: 40, carbs: 50, fat: 15 } };
    overrides[r.id] = { ...r, id: undefined, ingredients: full[r.id].ingredients, method, tips: 'Rest it', storage: '3 days' };
    nutrition[r.id] = { nutrition: full[r.id].nutrition, costPerPortion: null };
  }
  overrides[uuid(0)].name = 'Edited only on this phone';
  const mine = { ...recipes[0], id: 'mine-1', name: 'Gran’s secret stew' };
  overrides['mine-1'] = { name: mine.name, ingredients: ing('mine'), method };
  const slot = id => ({ id, name: 'x' });
  const prices = Object.fromEntries(Array.from({ length: 200 }, (_, i) => [`price ${i}`, { aliases: [], unitPrice: 0.01, unit: 'g', packSize: 100, packUnit: 'g', packPrice: 1 + i / 100, store: 'Lidl', updatedAt: '2026-04-06' }]));
  const days = Object.fromEntries(Array.from({ length: 45 }, (_, i) => [`ds_trk_day_2026-${String(10 + (i / 28 | 0)).padStart(2, '0')}-${String(i % 28 + 1).padStart(2, '0')}`,
    JSON.stringify({ entries: [{ id: `e_${i}`, title: 'Porridge', calories: 300 + i }], meta: { exercise: [], omegaLogged: true, notes: `day ${i}`, tdee: 2000, steps: 9000 } })]));
  const j = JSON.stringify;
  return {
    ds_recipe_cache: j(recipes), ds_recipe_cache_full: j(full), ds_recipe_cache_at: now,
    ds_custom_recipes: j([mine]), ds_overrides: j(overrides), ds_nutrition: j(nutrition),
    ds_hidden_recipes: j([uuid(5)]), ds_favourites: j([uuid(1), uuid(2), uuid(3)]), ds_serving_overrides: j({ [uuid(1)]: 4 }),
    ds_grocery: j(['carrots', 'milk']), ds_pricebook: j(prices), ds_receipts: j([{ id: 1, date: '2026-12-01', store: 'Lidl', items: [] }]),
    ds_pb_seeded_v1: '1', ds_pb_seeded_v2: '1', ds_schema_version: '2', ds_theme: 'coastal', ds_unit_pref: 'imperial',
    ds_plan_locked: '1', ds_plan_slots: j({ breakfast: true, lunch: true, dinner: true, snack: false, snack2: true }),
    ds_current_plan: j({ days: [{ day: 'Mon', dateISO: '2027-01-04T00:00:00.000Z', slots: { dinner: slot(uuid(2)) } }] }),
    ds_recipe_edits: j({ [uuid(7)]: { base: { name: 'Recipe 7' }, changes: { name: 'Waiting to go online' } } }),
    ds_recipe_choices: j({ [uuid(8)]: { notes: 'older note' } }), ds_removed_recipes: j({ [uuid(900)]: { name: 'Gone', recipe: {}, full: {} } }),
    ds_deleted_recipes: j({ [uuid(901)]: { name: 'Deleted here', online: true } }),
    ds_last_sync: '2026-04-27T07:07:09.813Z', ds_trk_targets: j({ kcal: 1750 }),
    ds_trk_staples: j([{ id: 's1', name: 'Oats' }]), ds_trk_saved_meals: j([{ id: 'm1', name: 'Usual breakfast' }]), ...days,
    // left behind by tabs that now live in legacy/, and a key from a future version
    ds_food_log: j({ '2026-03-01': [1] }), ds_targets: j({ kcal: 1800 }), ds_pantry: j([{ n: 'Skyr' }]), ds_supplements: j(['Omega']),
    ds_supp_log: j({ a: 1 }), ds_saved_posts: j([{ t: 'post' }]), ds_grocery_qty: j({ milk: 2 }),
    ds_edamam_id: 'old-id', ds_edamam_key: 'old-key', ds_something_new: 'added later',
  };
}

// ── harness ─────────────────────────────────────────────────────────────────
const versions = [APP]; // the app, then any deliberately broken copies, at /0/, /1/, …
const server = http.createServer((req, res) => {
  const p = new URL(req.url, 'http://x').pathname;
  if (p === '/blank') { res.writeHead(200, { 'Content-Type': 'text/html' }); res.end('<p>blank'); return; }
  const v = p.match(/^\/(\d+)\/index\.html$/);
  if (v) { res.writeHead(200, { 'Content-Type': 'text/html' }); res.end(versions[v[1]]); return; }
  res.writeHead(404); res.end();
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch();

async function openDevice(version, stored, { init, personalCloud, ...opts } = {}) {
  const ctx = await browser.newContext({ serviceWorkers: 'block', acceptDownloads: true, ...opts });
  const page = await ctx.newPage();
  page.version = version;
  page.setDefaultTimeout(8000);
  page.errors = []; page.dialogs = []; page.accept = true;
  page.on('pageerror', e => page.errors.push(e.message));
  page.on('dialog', d => { page.dialogs.push(d.message()); page.accept ? d.accept() : d.dismiss(); });
  await page.route(u => u.origin !== base, r => (personalCloud && r.request().url().includes('/user_library') && r.request().method() === 'GET')
    ? r.fulfill({ json: personalCloud, headers: { 'Access-Control-Allow-Origin': '*' } }) : r.abort());
  // Filled in from a blank page, so a reload later on is a genuine reload.
  await page.goto(`${base}/blank`);
  await page.evaluate(s => { for (const [k, v] of Object.entries(s)) localStorage.setItem(k, v); }, stored);
  if (init) await page.addInitScript(init);
  await open(page);
  return page;
}
const open = async page => { await page.goto(`${base}/${page.version}/index.html`, { waitUntil: 'load' }); await page.waitForTimeout(400); };
const stored = page => page.evaluate(() => Object.fromEntries(Object.keys(localStorage).map(k => [k, localStorage.getItem(k)])));
const status = page => page.textContent('#backupStatus');
const press = async page => { await page.click('#settingsBtn'); await page.click('#btnBackup'); };
async function download(page) {
  const [d] = await Promise.all([page.waitForEvent('download'), press(page)]);
  return { name: d.suggestedFilename(), text: fs.readFileSync(await d.path(), 'utf8') };
}
async function restore(page, text) {
  await page.evaluate(() => { window.__old = true; });
  await page.setInputFiles('#restoreFileInput', { name: 'b.json', mimeType: 'application/json', buffer: Buffer.from(text) });
  // Finished when the page has reloaded, or a message says why it did not.
  await page.waitForFunction(() => !window.__old || document.getElementById('backupStatus').textContent).catch(() => {});
  await page.waitForTimeout(500);
}
const noSecrets = o => Object.fromEntries(Object.entries(o).filter(([k]) => !(k in SECRETS)));
const diff = (want, got) => [...new Set([...Object.keys(want), ...Object.keys(got)])].filter(k => want[k] !== got[k]);

async function runChecks(version, log) {
  const device = (...args) => openDevice(version, ...args);
  const results = [];
  const check = (name, ok, detail = '') => { results.push({ name, ok }); if (log) console.log(`${ok ? '✅' : '❌'} ${name}${detail ? ` — ${detail}` : ''}`); };
  const section = async (name, fn) => { try { await fn(); } catch (e) { check(`${name}: ran to completion`, false, e.message.split('\n')[0]); } };
  const seed = deviceData();
  let file, before;

  const used = [...new Set([...versions[version].matchAll(/localStorage\.setItem\('(ds_\w+)'/g)].map(m => m[1]))].filter(k => !(k in SECRETS));
  const unseeded = used.filter(k => !Object.keys(seed).some(s => s === k || (k.endsWith('_') && s.startsWith(k))));
  check('the pretend device has a value for every key the app writes', !unseeded.length, unseeded.join(', ') || `${used.length} keys`);

  await section('backup', async () => {
    const a = await device({ ...seed, ...SECRETS, other_app_key: 'not ours' });
    before = await stored(a);
    file = await download(a);
    const b = JSON.parse(file.text);
    const want = Object.fromEntries(Object.entries(noSecrets(before)).filter(([k]) => k.startsWith('ds_')));
    const bad = diff(want, b.data);
    check('backup holds every saved item, unchanged', !bad.length, bad.join(', ') || `${Object.keys(b.data).length} items, ${Math.round(file.text.length / 1024)} KB`);
    const leaked = Object.entries(SECRETS).filter(([k, v]) => file.text.includes(v) || file.text.includes(k)).map(([k]) => k);
    check('backup holds no Anthropic key or Supabase details', !leaked.length, leaked.join(', ') || '0 of 3 found');
    check('making a backup changes nothing on the device', !diff(before, await stored(a)).length);
    check('the file says which device and when', /^daily-shuffle-backup-\d{4}-\d\d-\d\d-\d{4}-\w+-(app|browser)\.json$/.test(file.name), file.name);
    await a.context().close();
  });
  if (!file) return results;

  await section('restore to an empty device', async () => {
    const b = await device({});
    await restore(b, file.text);
    const after = await stored(b);
    const want = JSON.parse(file.text).data;
    const bad = diff(want, after);
    check('empty device: every item restored exactly, after the app has restarted', !bad.length, bad.join(', ') || `${Object.keys(want).length} of ${Object.keys(want).length}`);
    check('empty device: no key or Supabase details appear', !Object.keys(SECRETS).some(k => k in after));
    const app = await b.evaluate(() => ({
      edit: recipes.some(r => r.name === 'Edited only on this phone'), mine: recipes.some(r => r.name === 'Gran’s secret stew'),
      tips: RECIPE_FULL_DATA['mine-1']?.ingredients?.length === 13, prices: Object.keys(priceBook).length, favs: favourites.size,
      receipts: receipts.length, hidden: hiddenRecipes.size, ticks: groceryChecked.size, plan: currentPlan?.[0]?.dinner?.name, locked: planLocked,
      theme: document.body.dataset.theme, unit: unitPref, kcal: trkTargets.kcal, servings: Object.values(servingOverrides)[0],
    }));
    const expected = { edit: true, mine: true, tips: true, prices: 200, favs: 3, receipts: 1, hidden: 1, ticks: 2, plan: 'Recipe 2', locked: true, theme: 'coastal', unit: 'imperial', kcal: 1750, servings: 4 };
    const off = Object.keys(expected).filter(k => app[k] !== expected[k]);
    check('empty device: the app itself shows the restored data', !off.length, off.map(k => `${k}=${app[k]}`).join(', ') || `${Object.keys(expected).length} of ${Object.keys(expected).length} areas`);
    check('empty device: no errors in the app', !b.errors.length, b.errors.join(' | '));
    await b.context().close();
  });

  await section('restore over a used device', async () => {
    const own = { ds_api_key: 'sk-ant-api03-THISDEVICEOWNKEYTHISDEVICEOWNKEY', ds_favourites: '["z"]', ds_extra: 'later', other_app_key: 'not ours' };
    const b = await device({ ...seed, ...own });
    await restore(b, file.text);
    const after = await stored(b);
    check('used device: ends up exactly as the backup', !diff(JSON.parse(file.text).data, Object.fromEntries(Object.entries(noSecrets(after)).filter(([k]) => k.startsWith('ds_')))).length);
    check('used device: keeps its own Anthropic key, and other sites’ data', after.ds_api_key === own.ds_api_key && after.other_app_key === 'not ours');
    check('used device: warned before anything was replaced', b.dialogs.some(d => d.includes('REPLACES')));
    await b.context().close();
  });

  await section('files that must be refused', async () => {
    const b = await device(seed);
    const start = await stored(b);
    const good = JSON.parse(file.text);
    const { ds_pricebook, ...missing } = good.data;
    const cases = {
      'cut short': file.text.slice(0, -500),
      'missing the prices': JSON.stringify({ ...good, data: missing }),
      'some other file': '{"hello":"world"}',
      'from a newer app': JSON.stringify({ ...good, version: 99 }),
      'with a foreign item': JSON.stringify({ ...good, itemCount: good.itemCount + 1, data: { ...good.data, evil: 'x' } }),
    };
    for (const [name, text] of Object.entries(cases)) {
      await b.evaluate(() => { document.getElementById('backupStatus').textContent = ''; });
      await restore(b, text);
      const same = !diff(start, await stored(b)).length;
      check(`refused, nothing changed: file ${name}`, same && (await status(b)).includes('⚠ Not restored'), await status(b));
    }
    b.accept = false;
    await b.evaluate(() => { document.getElementById('backupStatus').textContent = ''; });
    await restore(b, file.text);
    check('cancelled restore changes nothing', !diff(start, await stored(b)).length && (await status(b)).includes('cancelled'));
    b.accept = true;
    await restore(b, JSON.stringify({ ...good, itemCount: good.itemCount + 1, data: { ...good.data, ds_api_key: 'sk-ant-smuggled' } }));
    check('a key smuggled into a file is ignored', !('ds_api_key' in await stored(b)));
    await b.context().close();
  });

  await section('restore that fails half-way', async () => {
    const b = await device({ ...seed, ds_favourites: '["only here"]' });
    const start = await stored(b);
    await b.evaluate(() => {
      const real = Storage.prototype.setItem; let n = 0;
      Storage.prototype.setItem = function (k, v) { if (++n === 20) throw new DOMException('The device is full', 'QuotaExceededError'); return real.call(this, k, v); };
    });
    await restore(b, file.text);
    check('device full half-way: put back as it was, and says so', !diff(start, await stored(b)).length && (await status(b)).includes('Nothing on this device was changed'), await status(b));
    await b.context().close();
  });

  await section('pasted key', async () => {
    const b = await device({ ...seed, ds_serving_overrides: JSON.stringify({ x: 'sk-ant-api03-OLDKEYOLDKEYOLDKEYOLDKEY' }) });
    let made = false; b.on('download', () => { made = true; });
    await press(b); await b.waitForTimeout(400);
    check('a key pasted into other data stops the backup, with a reason', !made && (await status(b)).includes('private key'), await status(b));
    await b.context().close();
  });

  await section('phone share sheet', async () => {
    const phone = mode => ({ hasTouch: true, isMobile: true, viewport: { width: 390, height: 844 }, init: `
      window.__mode='${mode}'; window.__shared=null;
      navigator.canShare = () => window.__mode !== 'unsupported';
      navigator.share = async d => { if (window.__mode === 'cancel') throw new DOMException('x','AbortError'); if (window.__mode === 'broken') throw new DOMException('x','NotAllowedError'); window.__shared = await d.files[0].text(); };` });
    const ok = await device({ ...seed, ...SECRETS }, phone('ok'));
    await press(ok); await ok.waitForFunction(() => window.__shared);
    const shared = JSON.parse(await ok.evaluate(() => window.__shared));
    check('phone: the share sheet gets the complete file', !diff(JSON.parse(file.text).data, { ...shared.data, ds_recipe_cache_at: JSON.parse(file.text).data.ds_recipe_cache_at }).length);
    await ok.context().close();
    const no = await device(seed, phone('cancel'));
    await press(no); await no.waitForTimeout(300);
    check('phone: cancelling says no backup was saved', (await status(no)).includes('no backup was saved'));
    await no.context().close();
    for (const mode of ['unsupported', 'broken']) {
      const d = await device(seed, phone(mode));
      const got = await download(d);
      check(`phone: share sheet ${mode}, so it downloads instead`, JSON.parse(got.text).itemCount > 0);
      await d.context().close();
    }
  });

  await section('personal cloud sync', async () => {
    const cloud = [{ updated_at: '2026-12-31T00:00:00Z', data: { priceBook: { stale: {} } } }];
    const b = await device({ ...SECRETS, ds_last_sync: new Date().toISOString(), ds_pb_seeded_v2: '1' }, { personalCloud: cloud });
    await restore(b, file.text);
    await b.waitForTimeout(1500);
    check('with personal sync on, an older online copy does not undo the restore', (await stored(b)).ds_pricebook === seed.ds_pricebook);
    await b.context().close();
  });

  await section('older export file', async () => {
    const b = await device({ ds_pb_seeded_v2: '1' });
    await restore(b, JSON.stringify({ version: 1, customRecipes: [{ id: 'old-1', name: 'Old export', mealTypes: ['dinner'] }], overrides: {}, nutrition: {}, hiddenRecipes: [], fullData: { 'old-1': { method: ['stir'] } } }));
    check('files from the old "Export library" button still load', await b.evaluate(() => recipes.some(r => r.name === 'Old export') && RECIPE_FULL_DATA['old-1']?.method?.[0] === 'stir'));
    await b.context().close();
  });
  return results;
}

// ── planted faults: each breaks the app in one way the checks must notice ───
const PLANTS = [
  ['Anthropic key left in the backup', "['ds_api_key', 'ds_supabase_url', 'ds_supabase_key'];", "['ds_supabase_url', 'ds_supabase_key'];"],
  ['Supabase address left in the backup', "['ds_api_key', 'ds_supabase_url', 'ds_supabase_key'];", "['ds_api_key', 'ds_supabase_key'];"],
  ['receipts left out', "!BACKUP_EXCLUDED.includes(k)) data[k]", "k !== 'ds_receipts' && !BACKUP_EXCLUDED.includes(k)) data[k]"],
  ['tracker days left out', "if (k.startsWith('ds_') && !B", "if (!k.startsWith('ds_trk_day_') && k.startsWith('ds_') && !B"],
  ['last item skipped', 'i < localStorage.length; i++', 'i < localStorage.length - 1; i++'],
  ['restore drops favourites', 'for (const [k, v] of Object.entries(values)) localStorage', "for (const [k, v] of Object.entries(values)) if (k !== 'ds_favourites') localStorage"],
  ['restore mixes old data in', 'Object.keys(collectDeviceData()).forEach(k => localStorage.removeItem(k));', ''],
  ['failed restore not undone', '    replaceAll(before);\n', ''],
  ['damaged file accepted', ' || entries.length !== backup.itemCount', ''],
  ['restore without asking', 'if (!confirm(`Restore the backup', 'if (false && !confirm(`Restore the backup'],
  ['pasted key not noticed', '  if (leak) throw', '  if (false) throw'],
  ['cloud sync undoes the restore', "if (supabaseUrl && supabaseKey) localStorage.setItem('ds_last_sync'", "if (false) localStorage.setItem('ds_last_sync'"],
  ['cancelled share reported as saved', "if (err.name === 'AbortError')", 'if (false)'],
  ['page not restarted after a restore', "      // Straight away: the page still holds the old data and could save it back.\n      location.reload();", ''],
];

const results = await runChecks(0, true);
const failed = results.filter(r => !r.ok).length;
console.log(`\nbackup test: ${results.length - failed}/${results.length} checks passed`);
let missed = 0;
if (process.argv.includes('--plant')) {
  console.log('\nplanted faults:');
  // Three at a time: separate browser contexts, so they can't affect each other.
  const queue = [...PLANTS];
  await Promise.all([1, 2, 3].map(async () => {
    for (let plant; (plant = queue.shift());) {
      const [name, from, to] = plant;
      if (APP.split(from).length !== 2) { missed++; console.log(`❌ ${name} — could not be planted, the app's code has changed`); continue; }
      const version = versions.push(APP.replace(from, () => to)) - 1;
      const caught = (await runChecks(version, false)).filter(r => !r.ok);
      if (!caught.length) missed++;
      console.log(`${caught.length ? '✅ caught' : '❌ MISSED'}: ${name}${caught.length ? ` — by "${caught[0].name}"` : ''}`);
    }
  }));
  console.log(`\nplanted faults: ${PLANTS.length - missed}/${PLANTS.length} caught`);
}
await browser.close();
server.close();
process.exit(failed || missed ? 1 : 0);
