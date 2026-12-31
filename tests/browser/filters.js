// Checks web/filter.js in a real browser against the built site (SPEC W14).
// Run: node tests/browser/filters.js <built site folder>. Needs the playwright package. Exits 1 on any failure.
// Each rule below is worked out again here from the row's own attributes, not taken from filter.js.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');

const root = path.resolve(process.argv[2]);
const types = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.woff2': 'font/woff2', '.png': 'image/png' };
const { pages } = JSON.parse(fs.readFileSync(path.join(root, 'site-manifest.json')));
const longest = kind => pages.filter(page => page.kind === kind).sort((a, b) => b.records.length - a.records.length)[0];
const failures = [];
const check = (ok, what) => { if (!ok) failures.push(what); };

const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  if (p.endsWith('/')) p += 'index.html';
  const file = path.join(root, p);
  if (!file.startsWith(root) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream' });
  res.end(fs.readFileSync(file));
});

// What the browser shows: each row's ID, whether it is visible, what the filters read, and its whole markup, with its clipping's.
const read = page => page.evaluate(() => ({
  shown: document.querySelector('[data-shown]').textContent,
  formVisible: document.querySelector('form.filters').offsetParent !== null,
  rows: Array.from(document.querySelectorAll('table.ledger tbody tr[data-record]')).map(tr => ({
    id: tr.id, visible: tr.offsetParent !== null, days: tr.dataset.days, amount: tr.dataset.amount,
    trades: tr.dataset.trades, text: tr.textContent.toLowerCase(),
    vendor: tr.querySelector('[data-q="vendor"]').textContent.toLowerCase(), markup: tr.innerHTML,
    under: (at => at && at.matches('.printed') && at.querySelector('img').checkVisibility({ opacityProperty: true, visibilityProperty: true })
      === (tr.offsetParent !== null) && at.outerHTML.replace(' hidden=""', ''))(tr.nextElementSibling),
  })),
  lines: document.querySelectorAll('table.ledger tbody tr').length,
  options: Object.fromEntries(Array.from(document.querySelectorAll('form.filters select')).map(s => [s.name,
    Array.from(s.options).map(o => ({ value: o.value, n: (o.textContent.match(/\((\d+)\)$/) || [])[1] }))])),
}));

const endRule = (value, days) => {
  const d = days === '' ? null : Number(days);
  if (!value) return true;
  if (value === 'open') return d !== null && d >= 0;
  if (value === 'passed') return d !== null && d < 0;
  if (value === 'none') return d === null;
  return d !== null && d >= 0 && d <= Number(value);
};
const tradeRule = (value, trades) => value === 'none' ? trades === '' : trades.split(' ').includes(value);

async function filtered(browser, base, at) {
  const requests = [];
  let page = await browser.newPage();
  page.on('request', r => requests.push(r.url()));
  page.on('pageerror', e => failures.push('script error: ' + e.message));
  await page.goto(base + at, { waitUntil: 'load' });
  const first = await read(page);
  const served = await page.evaluate(async () => Object.fromEntries(Array.from(new DOMParser().parseFromString(await (await fetch(location.href)).text(),
    'text/html').querySelectorAll('tr[data-record]')).map(tr => [tr.id, [tr.innerHTML, tr.nextElementSibling.outerHTML]])));
  const total = first.rows.length;
  const order = first.rows.map(r => r.id);
  check(first.formVisible, 'the form shows once the script runs');
  check(first.rows.every(r => r.visible) && first.shown === String(total), 'every row shows before any filter');
  check(requests.every(u => u.startsWith(base)), 'no request leaves the site: ' + requests.filter(u => !u.startsWith(base)));

  const expect = async (said, keep, sorted) => {
    const what = at + ' ' + said;
    const now = await read(page);
    const visible = now.rows.filter(r => r.visible);
    const want = first.rows.filter(keep);
    check(visible.length === want.length && new Set(visible.map(r => r.id)).size === want.length
      && want.every(r => visible.some(v => v.id === r.id)), what + ': shows ' + visible.length + ' rows, should show ' + want.length);
    check(now.shown === String(want.length), what + ': the count line says ' + now.shown + ', should say ' + want.length);
    check(now.lines === 2 * total && now.rows.every(r => r.under === served[r.id][1] && r.under.includes(`"/clips/${r.id}.png"`)), what + ': a clipping is not under its row as it was served, or shows when its row does not');
    check(now.rows.length === total && now.rows.every(r => served[r.id][0] === r.markup), what + ': a row was changed or lost');
    if (sorted) check(sorted(visible), what + ': rows are out of order');
    return visible;
  };

  for (const { value, n } of first.options.end.filter(o => o.value)) {
    await page.selectOption('select[name=end]', value);
    const visible = await expect('end date ' + value, r => endRule(value, r.days));
    check(String(visible.length) === n, 'end date ' + value + ': the choice says ' + n + ' rows');
  }
  await page.selectOption('select[name=end]', '');
  for (const { value, n } of (first.options.trade || []).filter(o => o.value)) {
    await page.selectOption('select[name=trade]', value);
    const visible = await expect('trade ' + value, r => tradeRule(value, r.trades));
    check(String(visible.length) === n, 'trade ' + value + ': the choice says ' + n + ' rows');
  }
  if (first.options.trade) await page.selectOption('select[name=trade]', '');

  await page.fill('input[name=q]', 'Grounds  MAINT');
  await expect('search for two words', r => r.text.includes('grounds') && r.text.includes('maint'));
  // The page leaves out a choice that would show every row or none, so which ones there are changes with the data.
  const end = (first.options.end.find(o => o.value) || first.options.end[0]).value;
  await page.selectOption('select[name=end]', end);
  await expect('search with an end-date choice', r => r.text.includes('grounds') && r.text.includes('maint') && endRule(end, r.days));
  check(new URL(page.url()).search === '?q=Grounds%20%20MAINT' + (end && '&end=' + end), 'the address carries the filters: ' + page.url());
  await page.fill('input[name=q]', 'no row holds this text');
  await expect('search that matches nothing', () => false);

  await page.click('button[type=reset]');
  await expect('clear', () => true, v => v.map(r => r.id).join() === order.join());
  check(new URL(page.url()).search === '', 'clear empties the address');

  await page.selectOption('select[name=order]', 'amount');
  const byAmount = v => v.every((r, i) => i === 0 || (r.amount === '' ? true : v[i - 1].amount !== '' && Number(v[i - 1].amount) >= Number(r.amount)));
  await expect('order by amount', () => true, byAmount);
  await page.selectOption('select[name=order]', 'end');
  const rank = r => r.days === '' ? 2 : Number(r.days) < 0 ? 1 : 0;
  await expect('order by end date', () => true, v => v.every((r, i) => i === 0 || rank(v[i - 1]) < rank(r) || (rank(v[i - 1]) === rank(r)
    && (rank(r) === 2 || (rank(r) === 0 ? Number(v[i - 1].days) <= Number(r.days) : Number(v[i - 1].days) >= Number(r.days))))));
  await page.selectOption('select[name=order]', 'vendor');
  await expect('order by supplier', () => true, v => v.every((r, i) => i === 0 || v[i - 1].vendor.localeCompare(r.vendor) <= 0));
  await page.selectOption('select[name=order]', '');
  await expect('order as printed', () => true, v => v.map(r => r.id).join() === order.join());
  await page.close();

  // A link can carry a filter.
  page = await browser.newPage();
  await page.goto(base + at + `?end=${end}&order=amount`, { waitUntil: 'load' });
  await expect(`a link with ?end=${end}&order=amount`, r => endRule(end, r.days), byAmount);
  check(await page.inputValue('select[name=end]') === end, at + `: a link with ?end=${end} sets the choice`);
  await page.close();
  return total;
}

async function scriptsOff(browser, base, at, total) {
  const context = await browser.newContext({ javaScriptEnabled: false });
  const page = await context.newPage();
  await page.goto(base + at + '?end=90', { waitUntil: 'load' });
  check(await page.locator('form.filters').isHidden(), 'scripts off: the form does not show');
  check(await page.locator('table.ledger tbody tr[data-record]').count() === total, 'scripts off: every row is on the page');
  check(await page.locator('table.ledger tbody tr:visible').count() === 2 * total, 'scripts off: every row and its clipping shows');
  await context.close();
}

server.listen(0, '127.0.0.1', async () => {
  const base = 'http://127.0.0.1:' + server.address().port;
  const browser = await chromium.launch();
  try {
    const agency = longest('agency'), trade = longest('trade');
    for (const one of [agency, trade]) if (one && one.records.length > 10)  // a shorter table has no filters (SPEC W14)
      check(await filtered(browser, base, one.path) === one.records.length, one.path + ' has its rows');
    await scriptsOff(browser, base, agency.path, agency.records.length);
  } catch (error) {
    failures.push('stopped: ' + error.message);
  }
  await browser.close();
  server.close();
  console.log(failures.length ? 'FAIL\n' + failures.join('\n') : 'PASS');
  process.exit(failures.length ? 1 : 0);
});
