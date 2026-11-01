'use strict';
// 站台前端 docs/app.js 的繪製煙霧測試(SPEC F-9、AC-F01):資料欄位含惡意字串時,輸出一律已跳脫;
// 並證明「不跳脫的版本」會讓同一組斷言失敗。只用 Node 內建模組,不需要瀏覽器。
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { textContent, findProblems, assertSafeHtml } = require('./harness.js');
const app = require('../../docs/app.js');
const hostile = require('./fixtures/hostile.js');

const OPTS = { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target'] };
const LIVE = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'docs', 'data', 'latest.json'), 'utf8'));
const UNSAFE = app.createRenderer((v) => String(v == null ? '' : v), (v) => String(v == null ? '' : v));

const FIXED = {
  schemaVersion: 1, generatedAt: '2026-11-02T08:23:00+08:00', timezone: 'Asia/Taipei', rulesVersion: '2026-11-02',
  kevCatalogTotal: 1766, prioCounts: { P0: 1, P1: 1, P2: 0, P3: 0 },
  items: [
    { id: 'a1', date: '2026-10-30T00:00:00+00:00', title: 'CVE-2026-1 — 遠端程式碼執行', summary: '說明文字', url: 'https://www.cve.org/CVERecord?id=CVE-2026-1',
      assets: 'Acme Widget', kevDueDate: '2026-11-13', kevRequiredAction: '請依廠商指示修補', kevRansom: true, priority: 'P0', priorityRule: 'R-KEV-RANSOM' },
    { id: 'a2', date: '2026-10-29T00:00:00+00:00', title: 'CVE-2026-2 — Bug', summary: 's', url: 'https://example.com/2',
      assets: 'Foo Bar', kevDueDate: null, kevRequiredAction: 'patch', kevRansom: false, priority: 'P1', priorityRule: 'R-KEV' },
  ],
  health: [{ key: 'cisa_kev', name_zh: 'CISA KEV 已知遭利用漏洞', status: 'ok', items: 2, raw: 1766, ms: 385, error: '', degraded: '改用備援' }],
};

test('固定資料:頁面結構、文字與安全', () => {
  const html = app.renderApp(FIXED);
  assertSafeHtml(html, OPTS);
  const text = textContent(html);
  for (const s of ['資料時間(臺北):2026-11-02T08:23:00+08:00', '規則版本 2026-11-02', '結構版本 1', 'KEV 目錄共 1766 筆',
    'P0 1', 'P1 1', 'CISA KEV 已知遭利用漏洞', '正常', '改用備援', 'CVE-2026-1 — 遠端程式碼執行', '項目(2)',
    '日期 2026-10-30 · 資產 Acme Widget · 規則 R-KEV-RANSOM · 勒索使用:已知被勒索使用 · 修補期限 2026-11-13',
    '日期 2026-10-29 · 資產 Foo Bar · 規則 R-KEV · 勒索使用:未知 · 修補期限 —', '請依廠商指示修補']) {
    assert.ok(text.includes(s), `缺少文字 ${s}`);
  }
  assert.equal((html.match(/<article /g) || []).length, 2);
  assert.match(html, /data-id="a1"/);
  assert.match(html, /<article class="card p0" data-id="a1">/);
  assert.match(html, /<article class="card p1" data-id="a2">/);
  assert.match(html, /<li class="p0">P0 <strong>1<\/strong><\/li><li class="p1">P1 <strong>1<\/strong><\/li>/);
  assert.match(html, /<td class="status ok">正常<\/td>/);
  assert.match(html, /href="https:\/\/www\.cve\.org\/CVERecord\?id=CVE-2026-1" target="_blank" rel="noopener noreferrer"/);
});

test('健康列的狀態各有固定的文字與 class', () => {
  const rows = { ok: ['ok', '正常'], error: ['err', '失敗'], unconfigured: ['unc', '未設定'], derived: ['der', '衍生'] };
  for (const [status, [cls, text]] of Object.entries(rows)) {
    const html = app.renderApp({ health: [{ key: 'k', status }] });
    assert.ok(html.includes(`<td class="status ${cls}">${text}</td>`), status);
  }
  assert.ok(app.renderApp({ health: [{ key: 'k', status: 'weird' }] }).includes('<td class="status unk">weird</td>'));
});

test('Unknown 不被當成「未被勒索使用」(AC-R02)', () => {
  const text = textContent(app.renderApp(FIXED));
  assert.ok(text.includes('勒索使用:已知被勒索使用'));
  assert.ok(text.includes('勒索使用:未知'));
  for (const v of [false, null, undefined, 'Known', 'yes', 1, 0, 'Unknown']) {
    const t = textContent(app.renderApp({ items: [{ kevRansom: v }] }));
    assert.ok(t.includes('勒索使用:未知'), String(v));
    assert.ok(!t.includes('未被勒索'), String(v));
  }
});

test('已提交的 docs/data/latest.json 能完整繪製且安全', () => {
  const html = app.renderApp(LIVE);
  assertSafeHtml(html, OPTS);
  const text = textContent(html);
  assert.equal((html.match(/<article /g) || []).length, LIVE.items.length);
  assert.ok(text.includes(`項目(${LIVE.items.length})`));
  assert.ok(text.includes(LIVE.generatedAt));
  assert.ok(text.includes(LIVE.items[0].title));
  assert.ok(text.includes(String(LIVE.kevCatalogTotal)));
  for (const it of LIVE.items) assert.ok(html.includes(`data-id="${it.id}"`));
});

function everyStringField(value) {
  const base = JSON.parse(JSON.stringify(FIXED));
  const set = (obj, key) => { obj[key] = value; return base; };
  return [
    set(base, 'generatedAt'), set(base, 'rulesVersion'), set(base, 'schemaVersion'), set(base, 'kevCatalogTotal'),
    ...['id', 'date', 'title', 'summary', 'url', 'assets', 'kevDueDate', 'kevRequiredAction', 'priority', 'priorityRule']
      .map((k) => { const d = JSON.parse(JSON.stringify(FIXED)); d.items[0][k] = value; return d; }),
    ...['key', 'name_zh', 'status', 'items', 'raw', 'ms', 'error', 'degraded']
      .map((k) => { const d = JSON.parse(JSON.stringify(FIXED)); d.health[0][k] = value; return d; }),
    (() => { const d = JSON.parse(JSON.stringify(FIXED)); d.prioCounts.P0 = value; return d; })(),
  ];
}

test('跳脫:每個惡意字串放進每個資料欄位,輸出都安全', () => {
  for (const h of hostile) {
    for (const data of everyStringField(h.value)) {
      assert.deepEqual(findProblems(app.renderApp(data), OPTS), [], `值 ${JSON.stringify(h.value)}`);
    }
  }
});

test('跳脫:惡意字串在畫面上原樣顯示為文字', () => {
  for (const h of hostile) {
    const d = JSON.parse(JSON.stringify(FIXED));
    d.items[0].title = h.value; d.items[0].summary = h.value; d.generatedAt = h.value;
    const text = textContent(app.renderApp(d));
    assert.ok(text.includes(h.value), JSON.stringify(h.value));
  }
});

test('class 只來自固定對照表,資料不能注入 class', () => {
  const d = JSON.parse(JSON.stringify(FIXED));
  d.items[0].priority = '" onmouseover="x';
  d.health[0].status = 'x" onclick="y';
  const html = app.renderApp(d);
  assert.deepEqual(findProblems(html, OPTS), []);
  assert.match(html, /<article class="card p9"/);
  assert.match(html, /class="status unk"/);
  for (const p of ['__proto__', 'constructor', 'toString', 'hasOwnProperty']) {
    const dd = JSON.parse(JSON.stringify(FIXED));
    dd.items[0].priority = p; dd.health[0].status = p;
    const h = app.renderApp(dd);
    assert.match(h, /<article class="card p9"/, p);
    assert.match(h, /class="status unk"/, p);
    assert.deepEqual(findProblems(h, OPTS), [], p);
  }
});

test('網址欄位:危險協定被改成 #,正常網址保留', () => {
  for (const bad of ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', ' \tjava\tscript:alert(1)', 'java\nscript:alert(1)',
    '&#106;avascript:alert(1)', 'data:text/html,x', 'vbscript:x', '//evil.example/x', 'ftp://x/y', 'foo', '']) {
    assert.equal(app.safeUrl(bad), '#', JSON.stringify(bad));
  }
  for (const good of ['https://www.cve.org/CVERecord?id=CVE-2026-1', 'http://example.com/', '/recent', '#top']) {
    assert.equal(app.safeUrl(good), good);
  }
  assert.equal(app.safeUrl(' https://example.com/a\n'), 'https://example.com/a');
  // 控制字元、DEL、C1、零寬字元在解析網址前會被瀏覽器丟掉,這裡照做(只影響正常網址的清理,壞網址本來就被拒)
  assert.equal(app.safeUrl('https://example.com/\u0001a'), 'https://example.com/a');
  assert.equal(app.safeUrl('https://example.com/\u007fa'), 'https://example.com/a');
  assert.equal(app.safeUrl('https://example.com/\u0085a'), 'https://example.com/a');
  assert.equal(app.safeUrl('https://example.com/\u009fa'), 'https://example.com/a');
  assert.equal(app.safeUrl('https://example.com/\u200ba\u200cb\u200dc\ufeffd'), 'https://example.com/abcd');
  assert.equal(app.safeUrl('https://example.com/\u00a0a'), 'https://example.com/\u00a0a');      // 不間斷空白不在清理範圍
  assert.equal(app.safeUrl(null), '#');
  assert.equal(app.safeUrl(undefined), '#');
  assert.equal(app.safeUrl('https:/'), '#');
  assert.equal(app.safeUrl('https://'), '#');
  const d = JSON.parse(JSON.stringify(FIXED));
  d.items[0].url = 'javascript:alert(1)';
  assert.match(app.renderApp(d), /<a href="#" target="_blank"/);
});

test('跳脫函式處理五個特殊字元與非字串', () => {
  assert.equal(app.esc('<>&"\''), '&lt;&gt;&amp;&quot;&#39;');
  assert.equal(app.esc(null), '');
  assert.equal(app.esc(undefined), '');
  assert.equal(app.esc(0), '0');
  assert.equal(app.esc(5), '5');
});

test('資料形狀異常時不丟例外,輸出仍安全', () => {
  const odd = [undefined, null, 5, 'text', [], {}, { items: 'x' }, { items: [null, 5, 'a', [], {}] },
    { health: [null, 'x', 5, {}], prioCounts: 'x' }, { prioCounts: null }, { items: { length: 3 } }, { health: {} }];
  for (const data of odd) {
    const html = app.renderApp(data);
    assert.deepEqual(findProblems(html, OPTS), [], JSON.stringify(data));
    assert.ok(html.startsWith('<header>'));
  }
  assert.ok(textContent(app.renderApp({})).includes('項目(0)'));
  assert.ok(textContent(app.renderApp({ prioCounts: { P0: 3 } })).includes('P0 3'));
  assert.ok(textContent(app.renderApp({})).includes('P3 0'));
});

test('錯誤訊息也經跳脫', () => {
  const html = app.renderError('<script>alert(1)</script>');
  assert.deepEqual(findProblems(html, OPTS), []);
  assert.equal(textContent(html), '<script>alert(1)</script>');
});

test('未跳脫的版本會讓同一組斷言失敗(AC-F01)', () => {
  let caught = 0;
  let relevant = 0;
  for (const h of hostile) {
    for (const ctx of h.contexts) {
      const fields = { text: ['title', 'summary', 'assets', 'kevRequiredAction'], attr: ['id'], url: ['url'] }[ctx];
      for (const field of fields) {
        relevant += 1;
        const d = JSON.parse(JSON.stringify(FIXED));
        d.items[0][field] = h.value;
        const html = UNSAFE.renderApp(d);
        assert.ok(findProblems(html, OPTS).length > 0, `未跳脫卻沒被抓到:${field} ${JSON.stringify(h.value)}`);
        assert.throws(() => assertSafeHtml(html, OPTS));
        caught += 1;
      }
    }
  }
  assert.equal(caught, relevant);
  assert.ok(relevant >= 40, `語料太少:${relevant}`);
  // 健康列與頂層欄位也一樣
  const d = JSON.parse(JSON.stringify(FIXED));
  d.health[0].error = '<img src=x onerror=alert(1)>';
  assert.ok(findProblems(UNSAFE.renderApp(d), OPTS).length > 0);
  const d2 = JSON.parse(JSON.stringify(FIXED));
  d2.generatedAt = '<script>alert(1)</script>';
  assert.ok(findProblems(UNSAFE.renderApp(d2), OPTS).length > 0);
});

// ── 載入流程 ──────────────────────────────────────────────────────────────

function fakeWindow(fetchImpl, { target = true } = {}) {
  const el = { innerHTML: '' };
  const calls = [];
  return {
    el, calls,
    document: { getElementById: (id) => { calls.push(['id', id]); return target ? el : null; } },
    fetch: fetchImpl && ((...a) => { calls.push(['fetch', ...a]); return fetchImpl(...a); }),
  };
}
const settle = () => new Promise((r) => setImmediate(r));

test('start:成功時把繪製結果放進 #app,只請求站內的 data/latest.json', async () => {
  const win = fakeWindow(() => Promise.resolve({ ok: true, json: () => Promise.resolve(FIXED) }));
  app.start(win);
  await settle();
  assert.deepEqual(win.calls.find((c) => c[0] === 'fetch'), ['fetch', 'data/latest.json', { cache: 'no-store' }]);
  assert.deepEqual(win.calls.find((c) => c[0] === 'id'), ['id', 'app']);
  assert.equal(win.el.innerHTML, app.renderApp(FIXED));
});

test('start:HTTP 錯誤、網路錯誤、JSON 壞掉都顯示固定的錯誤訊息', async () => {
  const cases = [
    () => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) }),
    () => Promise.reject(new Error('<script>alert(1)</script>')),
    () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError('bad')) }),
  ];
  for (const impl of cases) {
    const win = fakeWindow(impl);
    app.start(win);
    await settle();
    assert.equal(win.el.innerHTML, app.renderError('無法載入資料,請稍後重試。'));
    assert.ok(!win.el.innerHTML.includes('script'));          // 例外訊息不進 DOM
  }
});

test('start:沒有 document、fetch 或 #app 時什麼都不做', async () => {
  app.start(undefined);
  app.start({});
  app.start({ document: {} });
  const noFetch = fakeWindow(undefined);
  app.start(noFetch);
  assert.equal(noFetch.calls.length, 0);
  const noTarget = fakeWindow(() => Promise.resolve({ ok: true, json: () => Promise.resolve(FIXED) }), { target: false });
  app.start(noTarget);
  await settle();
  assert.equal(noTarget.calls.filter((c) => c[0] === 'fetch').length, 0);
});

test('app.js 同時能在瀏覽器載入(沒有 module 時掛到全域並自動啟動)', async () => {
  const src = fs.readFileSync(path.join(__dirname, '..', '..', 'docs', 'app.js'), 'utf8');
  const win = fakeWindow(() => Promise.resolve({ ok: true, json: () => Promise.resolve(FIXED) }));
  win.self = win;
  new Function('self', 'module', src).call(win, win, undefined);          // 模擬瀏覽器:沒有 module
  await settle();
  assert.equal(typeof win.DailySOC.renderApp, 'function');
  assert.equal(win.el.innerHTML, app.renderApp(FIXED));
});
