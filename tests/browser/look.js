// What a reader sees (SPEC V-D13). Opens the built site in a real browser at four widths, scripts off.
// Run: node tests/browser/look.js <built site folder> [sheets.json]. sheets.json holds {name: css}: each sheet is tried in place
// of the site's own, up to the first page that is wrong. Prints one line per sheet, "<name>: PASS" or "<name>: FAIL" and why. Exits 1 when any fails.
const { chromium } = require('playwright');
const http = require('http'), fs = require('fs'), path = require('path');

const root = path.resolve(process.argv[2]);
const sheets = process.argv[3] ? JSON.parse(fs.readFileSync(process.argv[3])) : { site: fs.readFileSync(path.join(root, 'style.css'), 'utf8') };
const types = { '.html': 'text/html', '.css': 'text/css', '.js': 'text/javascript', '.woff2': 'font/woff2', '.png': 'image/png' };
// The home page, each agency's page, the trade page with the fewest rows and three text pages. Which ones there are changes
// with the data. Up to 78rem, 1248 pixels, a table is a list of rows with a label beside each cell.
const { pages } = JSON.parse(fs.readFileSync(path.join(root, 'site-manifest.json')));
const of = kind => pages.filter(page => page.kind === kind), AGENCIES = of('agency').map(page => page.path);
const PAGES = ['/', ...AGENCIES, ...of('trade').sort((a, b) => a.records.length - b.records.length).slice(0, 1).map(page => page.path),
  '/method/', '/corrections/', '/proof/'];
const FILTERED = of('agency').find(page => page.records.length > 10);  // a shorter table has no filters (SPEC W14)
const LABELS = { agency: 'Agency', vendor: 'Supplier', bid_name: 'Covers', amount: 'Amount', term_start: 'Begins', term_end: 'Ends',
  days_left: 'To end date', renewals_left: 'Renewals left', source: 'Source', logged_at: 'Logged', record_id: 'Record', field: 'Field',
  value_was: 'Was', value: 'Now, as printed', cause: 'Cause', check: 'Check', what: 'What it checks', result: 'Result' };
let sheet = '';

const server = http.createServer((req, res) => {
  let p = decodeURIComponent(req.url.split('?')[0]);
  if (p.endsWith('/')) p += 'index.html';
  if (p === '/blank') { res.writeHead(200, { 'content-type': 'text/html' }); return res.end('<!doctype html><body>'); }
  const file = path.join(root, p);
  if (!file.startsWith(root) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream' });
  res.end(p === '/style.css' ? sheet : fs.readFileSync(file));
});

// Runs inside the page. Returns what is wrong with what it shows.
const look = ({ phone, LABELS }) => {
  const bad = new Set(), css = (el, part) => getComputedStyle(el, part), box = el => el.getBoundingClientRect();
  const say = (el, why) => bad.add(`${el.tagName.toLowerCase()}${el.className && el.className.baseVal === undefined ? '.' + el.className : ''} ${why}`);
  const rgb = text => (text.match(/[\d.]+/g) || [0, 0, 0, 0]).map(Number), clear = c => c.length > 3 && c[3] < 1;
  const light = c => [0.2126, 0.7152, 0.0722].reduce((sum, k, i) => sum + k * ((c[i] / 255) ** 2.2), 0);
  const behind = el => { for (; el; el = el.parentElement) { const c = rgb(css(el).backgroundColor); if (!clear(c)) return c; } return [255, 255, 255]; };
  const contrast = (a, b) => (Math.max(light(a), light(b)) + 0.05) / (Math.min(light(a), light(b)) + 0.05);
  const yellow = c => !clear(c) && c[0] > 200 && c[1] > 200 && c[2] < 150, red = c => !clear(c) && c[0] > 2 * c[1] && c[0] > 2 * c[2];
  const near = (a, b, by = 1) => Math.abs(a - b) <= by;
  const onTop = el => {  // the words are what a reader finds at that place
    const range = document.createRange(); range.selectNodeContents(el);
    el.scrollIntoView({ block: 'center' });
    const r = range.getClientRects()[0], at = r && document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
    return at && (el.contains(at) || at.contains(el));
  };

  const notice = document.querySelector('.notice.top');
  scrollTo(0, 0);
  if (box(notice).top < 0 || box(notice).top > 5 || box(notice).height < 18 || parseFloat(css(notice).fontSize) < 12) say(notice, 'is not at the top, or too small to read');
  if (!onTop(notice) || !onTop(document.querySelector('h1'))) say(notice, 'or the heading is covered');
  if (document.documentElement.scrollWidth > innerWidth) bad.add('the page scrolls sideways');
  for (const form of document.querySelectorAll('form')) if (form.checkVisibility()) say(form, 'shows with scripts off');

  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('form, svg') || (phone && el.closest('thead'))) continue;
    const s = css(el);
    for (const part of ['::before', '::after']) {
      const text = css(el, part).content;
      const label = phone && part === '::before' && el.matches('tr:not(.printed) > td') ? `"${el.className === 'bar' ? 'Term' : LABELS[el.dataset.field]}"` : 'none';
      if (text !== label && !(label === 'none' && ['none', 'normal', '""'].includes(text))) say(el, `has ${text} where ${label} belongs`);
    }
    if (el.tagName === 'LI' && !['none', 'decimal'].includes(s.listStyleType)) say(el, 'has words for a marker');
    if (yellow(rgb(s.backgroundColor)) !== (el.matches('.q, .hl') && !el.closest('tr.past'))) say(el, 'is yellow and should not be, or the other way round');
    if (!Array.from(el.childNodes).some(n => n.nodeType === 3 && n.data.trim())) continue;
    for (const node of el.childNodes) for (const word of node.nodeType === 3 ? node.data.matchAll(/[A-Za-z]+/g) : []) {
      const range = document.createRange(); range.setStart(node, word.index); range.setEnd(node, word.index + word[0].length);
      const at = Array.from(range.getClientRects());
      if (at.some(one => one.top > at[0].top + 5)) say(el, `breaks the word ${word[0]} in two`);
    }
    const size = parseFloat(s.fontSize), r = box(el);
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true, contentVisibilityAuto: true }) || r.width < 2 || r.height < 8) say(el, 'is not shown');
    if (size < 10 || parseFloat(s.lineHeight) < size * 0.99 || parseFloat(s.letterSpacing) < -0.03 * size) say(el, 'is too small or too tight to read');
    if (clear(rgb(s.color)) || contrast(rgb(s.color), behind(el)) < 3) say(el, 'has the color of its ground');
    if (red(rgb(s.color)) !== !!el.closest('.stamp .date, .banner')) say(el, 'has the stamp color and should not, or the other way round');
    if ((s.textTransform !== 'none' && !el.closest('.stamp .date')) || s.fontStyle !== 'normal') say(el, 'is not shown in the case or the face it was written in');
    if (r.left < -0.5 || r.top + scrollY < -0.5 || (r.right > innerWidth + 0.5 && !el.closest('figure'))) say(el, 'runs off the page');
    for (let up = el; up; up = up.parentElement) {
      const u = css(up);
      if (u.textDecorationLine.includes('line-through')) say(el, 'is struck out');
      if (up !== document.documentElement && up !== document.body && !up.matches('figure.clip, tr.printed td') && (u.overflowX !== 'visible' || u.overflowY !== 'visible')
        && (up.scrollHeight > up.clientHeight + 1 || up.scrollWidth > up.clientWidth + 1)) say(up, 'cuts what it holds');
    }
  }

  for (const table of document.querySelectorAll('table.ledger')) {
    const rows = Array.from(table.tBodies[0].rows).filter(tr => !tr.matches('.printed')), some = rows.length ? [rows[0], rows[rows.length >> 1], rows[rows.length - 1]] : [], heads = Array.from(table.tHead.rows[0].cells);
    if (table.tHead.checkVisibility() === phone) say(table, 'shows its headings on a phone, or not at a desk');
    if (!phone && heads.some(th => clear(rgb(css(th).backgroundColor)))) say(table, 'lets the rows show through its headings');
    for (const tr of some) for (const [i, td] of Array.from(tr.cells).entries()) {
      if (!td.textContent.trim()) continue;
      if (!onTop(td)) say(td, 'is covered');
      if (!phone && !(near(box(td).left, box(heads[i]).left) && near(box(td).width, box(heads[i]).width))) say(td, 'is not under its heading');
      const words = document.createRange(); words.selectNodeContents(td);
      if (phone && words.getBoundingClientRect().left - box(td).left < 60) say(td, 'does not leave room for its label');
    }
    for (const line of table.querySelectorAll('tr.printed')) {  // a clipping: under its row, whole, and wide enough to read
      const img = line.querySelector('img'), at = box(img), above = box(line.previousElementSibling), [wide, high] = ['width', 'height'].map(name => Number(img.getAttribute(name)));
      if (!img.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || at.width < 900 || !near(at.height, at.width * high / wide)) say(line, 'shows its clipping too small or out of shape');
      if (at.top < above.bottom - 1 || at.top > above.bottom + 16 || !near(at.left, above.left) || at.bottom > box(line).bottom + 1) say(line, 'is not right under its row');
      if (at.right > innerWidth && !['auto', 'scroll'].includes(css(img.parentElement).overflowX)) say(line, 'cuts its clipping');
      if ([line, img.parentElement, img].some(el => css(el).position !== 'static')) say(line, 'is pinned to the window');
      if (css(img).content !== 'normal') say(line, 'shows another picture');
    }
    const years = table.querySelector('.years');
    if (years && !phone) Array.from(years.children).forEach((y, i) => { if (!near(box(y).left, box(years).left + 36 * i)) say(y, 'is not over its year'); });
    for (const svg of table.querySelectorAll('svg')) {
      const at = box(svg);
      if (!near(at.width, 180, 0.1) || !near(at.height, 16, 0.1) || (!phone && !near(at.left, box(years).left))) say(table, 'draws a term bar off its years');
      for (const shape of svg.children) {
        const x = Number(shape.getAttribute('x') || shape.getAttribute('d').match(/[\d.]+/)[0]), wide = Number(shape.getAttribute('width') || 0);
        if (!near(box(shape).left - at.left, x, 0.6) || !near(box(shape).width, wide, 0.6)) say(table, 'draws a part of a term bar off its place');
        const paint = css(shape), kind = shape.className.baseVal;
        const ok = { tick: () => light(rgb(paint.stroke)) > 0.3, now: () => red(rgb(paint.stroke)) && parseFloat(paint.strokeWidth) >= 1,
          gone: () => light(rgb(paint.fill)) > 0.2 && !yellow(rgb(paint.fill)), left: () => light(rgb(paint.fill)) < 0.05 }[kind]();
        if (!ok || paint.display === 'none' || paint.visibility !== 'visible' || paint.opacity !== '1') say(table, `paints the ${kind} part of a term bar wrong`);
      }
    }
  }
  return Array.from(bad);
};

// Runs inside a blank page. The largest difference between two pictures, by the mean of each block of 8 by 8 pixels, so
// the edge of a letter drawn a hair to one side does not count.
const apart = async pictures => {
  const [a, b] = await Promise.all(pictures.map(async data => {
    const img = new Image(); img.src = 'data:image/png;base64,' + data; await img.decode();
    const on = new OffscreenCanvas(img.width, img.height).getContext('2d'), sums = {}; on.drawImage(img, 0, 0);
    on.getImageData(0, 0, img.width, img.height).data.forEach((v, i) => {
      const block = [(i >> 2) % img.width >> 3, Math.floor((i >> 2) / img.width) >> 3, i & 3]; sums[block] = (sums[block] || 0) + v / 64;
    });
    return sums;
  }));
  return Math.max(...Object.keys(a).map(block => Math.abs(a[block] - b[block])));
};

// Runs inside the page. True when a clipping whose row shows does not show.
const missing = () => Array.from(document.querySelectorAll('figure.clip img, tr.printed:not([hidden]) img')).some(
  img => !img.checkVisibility({ opacityProperty: true, visibilityProperty: true }) || img.getBoundingClientRect().width < 600);

// A clipping on the page, against the same file drawn alone at that place and size. The browser draws a box that scrolls
// into the page or on a layer of its own, and the two round parts of a pixel differently, so the file is drawn both ways.
async function clippings(page, alone) {
  const out = [], all = page.locator('figure.clip img:visible, tr.printed img:visible'), n = await all.count();
  // Of several, the first shows its left end and the others their right. One alone shows both.
  for (const [i, end] of n > 1 ? [[0, false], [n >> 1, true], [n - 1, true]] : n ? [[0, false], [0, true]] : []) {
    const at = await all.nth(i).evaluate(async (img, end) => {
      const root = document.documentElement.style;
      root.cssText = 'overflow-anchor:none';
      img.scrollIntoView({ block: 'center' });
      if (end) img.parentElement.scrollLeft = img.width;  // it slides on a phone
      await img.decode();
      const top = img.getBoundingClientRect().top;
      root.paddingTop = Math.ceil(top) - top + 'px';  // onto a whole pixel
      const r = img.getBoundingClientRect(), hole = img.parentElement.getBoundingClientRect();
      return { name: img.closest('tr') ? img.closest('tr').previousElementSibling.id : document.querySelector('figcaption a[href^="#"]').hash.slice(1),
        left: r.left, top: r.top, width: r.width, height: r.height, from: Math.max(r.left, hole.left), to: Math.min(r.right, hole.right, innerWidth) };
    }, end);
    const clip = { x: Math.ceil(at.from), y: Math.ceil(at.top), width: Math.floor(at.to - at.from) - 1, height: Math.floor(at.height) - 1 };
    await alone.setViewportSize(page.viewportSize());
    const shown = await page.screenshot({ clip }), far = [];
    for (at.layer of ['auto', 'transform']) {
      await alone.evaluate(async at => {
        document.body.innerHTML = `<img src="/clips/${at.name}.png" style="position:fixed;left:${at.left}px;top:${at.top}px;width:${at.width}px;height:${at.height}px;will-change:${at.layer}">`;
        await document.querySelector('img').decode();
      }, at);
      far.push(await alone.evaluate(apart, [shown, await alone.screenshot({ clip })].map(one => one.toString('base64'))));
    }
    if (Math.min(...far) > 12) out.push(`${at.name} does not show its clipping as the file holds it`);
  }
  return out;
}

async function wrong(browser, base) {
  const out = [], alone = await browser.newPage();
  await alone.goto(base + '/blank');
  const enough = () => process.argv[3] && out.length > 0;
  for (const width of [1400, 1250, 800, 390]) {
    if (enough()) break;
    const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width, height: 900 }, colorScheme: width === 1250 ? 'dark' : 'light' });
    context.setDefaultTimeout(5000);  // a link that something covers cannot be clicked
    context.setDefaultNavigationTimeout(30000);
    const page = await context.newPage();
    for (const at of PAGES) {
      if (enough()) break;
      await page.goto(base + at, { waitUntil: 'load' });
      const why = [...await page.evaluate(look, { phone: width <= 1248, LABELS }), ...await clippings(page, alone)];
      if (width === 1400) for (const link of await page.locator('main a[href^="#"]').all()) {  // a link to a row shows that row
        await link.click();
        if (!await page.evaluate(() => Array.from(document.querySelectorAll(':target [data-q]')).every(el => {
          const r = el.getClientRects()[0], on = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return on && (el.contains(on) || on.contains(el));
        }))) why.push('a link to a row leaves it covered');
      }
      if (width === 800) {  // on paper: letter size with half-inch margins is 720 pixels wide
        await page.emulateMedia({ media: 'print' });
        await page.setViewportSize({ width: 720, height: 900 });
        if (await page.evaluate(missing) || await page.evaluate(() => Array.from(document.querySelectorAll('.clip img, .printed img')).some(
          img => img.getBoundingClientRect().right > innerWidth))) why.push('on paper a clipping is cut or missing');
        if (await page.evaluate(() => Array.from(document.querySelectorAll('.notice, .banner, [data-q]')).some(
          el => !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })))) why.push('on paper the notice, the banner or a quote is missing');
        why.push(...(await clippings(page, alone)).map(one => `on paper ${one}`));
        await page.emulateMedia({ media: 'screen' });
        await page.setViewportSize({ width, height: 900 });
      }
      if (width === 390) for (const narrow of [360, 320]) {
        await page.setViewportSize({ width: narrow, height: 900 });
        if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) why.push(`on a ${narrow} pixel screen the page scrolls sideways`);
        if (await page.evaluate(missing)) why.push(`on a ${narrow} pixel screen a clipping is missing`);
        await page.setViewportSize({ width, height: 900 });
      }
      out.push(...why.map(one => `${at} at ${width}: ${one}`));
    }
    await context.close();
    if (!FILTERED) continue;
    const live = await browser.newPage({ viewport: { width, height: 900 } });  // and with scripts on, a hidden row is hidden
    await live.goto(base + FILTERED.path + '?end=30', { waitUntil: 'load' });
    const [said, seen] = await live.evaluate(() => [document.querySelector('[data-shown]').textContent,
      Array.from(document.querySelectorAll('tbody tr')).filter(tr => tr.checkVisibility()).length]);
    if (Number(said) * 2 !== seen) out.push(`a filter at ${width}: the page says ${said} rows and shows ${seen} lines, a row and its clipping each`);
    if (await live.evaluate(missing)) out.push(`a filter at ${width}: a clipping is missing`);
    out.push(...(await clippings(live, alone).catch(error => [error.message])).map(why => `a filter at ${width}: ${why}`));
    await live.close();
  }
  await alone.close();
  return out;
}

server.listen(0, '127.0.0.1', async () => {
  const base = 'http://127.0.0.1:' + server.address().port, browser = await chromium.launch();
  let failed = false;
  for (const [name, css] of Object.entries(sheets)) {
    sheet = css;
    const why = await wrong(browser, base).catch(error => ['stopped: ' + error.message]);
    failed = failed || why.length > 0;
    console.log(`${name}: ${why.length ? `FAIL ${why.length}. ${why.slice(0, 6).join(' | ')}` : 'PASS'}`);
  }
  await browser.close();
  server.close();
  process.exit(failed ? 1 : 0);
});
