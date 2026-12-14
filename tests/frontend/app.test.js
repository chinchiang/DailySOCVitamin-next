'use strict';
// 站台前端 docs/app.js 的整頁安全測試(SPEC F-9、AC-F01):資料欄位含惡意字串時,三個分頁的輸出一律已跳脫;
// 並證明「不跳脫的版本」會讓同一組斷言失敗。各元件的行為測試在 tabs.test.js。只用 Node 內建模組,不需要瀏覽器。
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { textContent, findProblems, assertSafeHtml } = require('./harness.js');
const app = require('../../docs/app.js');
const hostile = require('./fixtures/hostile.js');

const OPTS = { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target', 'src', 'alt', 'width', 'height', 'loading', 'decoding', 'type', 'tabindex',
  'placeholder', 'maxlength', 'autocomplete'] };   // 後三個只給封存搜尋框(M2 第 21 張);value 不放寬
const VIEWS = app.VIEWS.map((v) => v.id);                       // 新分頁自動納入整頁安全測試
const DUTY = { duty: app.ANALYSTS[2], deputy: app.ANALYSTS[3] };
const LIVE = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'docs', 'data', 'latest.json'), 'utf8'));
const FIX = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'latest.fixture.json'), 'utf8'));
const UNSAFE = app.createRenderer((v) => String(v == null ? '' : v), (v) => String(v == null ? '' : v));
const page = (view, data) => app.renderShell(view, data, DUTY);
const clone = (v) => JSON.parse(JSON.stringify(v));

test('已提交的 docs/data/latest.json:每個分頁都安全;P0/P1 頁含每筆 P0/P1,來源頁含每個來源', () => {
  for (const v of VIEWS) assertSafeHtml(page(v, LIVE), OPTS);
  const p1 = page('p1', LIVE);
  const high = LIVE.items.filter((i) => i.priority === 'P0' || i.priority === 'P1');
  assert.equal((p1.match(/<article /g) || []).length, high.length);
  for (const it of high) assert.ok(p1.includes(`data-id="${it.id}"`), it.id);
  const src = textContent(page('sources', LIVE));
  for (const h of LIVE.health) assert.ok(src.includes(h.name_zh), h.key);
  assert.ok(LIVE.generatedAt.endsWith('+08:00'), '前提:收集流程以臺北時間寫出');
  const hhmm = LIVE.generatedAt.slice(0, 10) + ' ' + LIVE.generatedAt.slice(11, 16);   // 已是臺北時間,直接取字面值
  assert.ok(textContent(page('overview', LIVE)).includes(hhmm));
});

// 每個字串欄位各換成同一個值的資料集;卡片欄位放在 P0/P1 項目上,三個分頁都會畫到它
function everyStringField(value) {
  const out = [];
  const top = (k) => { const d = clone(FIX); d[k] = value; out.push(d); };
  ['generatedAt', 'rulesVersion', 'kevCatalogTotal'].forEach(top);
  for (const k of ['id', 'date', 'title', 'summary', 'url', 'assets', 'kevDueDate', 'kevRequiredAction', 'priority',
    'priorityRule', 'confidence', 'admiralty', 'action', 'owner', 'sla']) {
    const d = clone(FIX); d.items[4][k] = value; out.push(d);
  }
  for (const k of ['rel', 'relZh', 'cred', 'credZh']) { const d = clone(FIX); d.items[0].admiraltyBasis[k] = value; out.push(d); }
  for (const k of ['name', 'url']) { const d = clone(FIX); d.items[0].sources[0][k] = value; out.push(d); }
  { const d = clone(FIX); d.items[5].confirmationRetractions[0].retractedAt = value; out.push(d); }
  for (const k of ['type', 'confirmedAt', 'confirmedBy', 'urls']) {     // 確認證據(第 30 張):放在 P0/P1 項目上
    const d = clone(FIX);
    d.items.find((i) => i.id === 'p1new').confirmationSources = [{ type: 'REGULATOR', urls: ['https://gov.example/a'], confirmedAt: '2026-11-01T00:00:00Z',
      confirmedBy: 'SOC', status: 'confirmed', [k]: k === 'urls' ? [value] : value }];
    out.push(d);
  }
  { const d = clone(FIX); d.items.find((i) => i.id === 'dwHit').matchedCompanies[0].zh = value; out.push(d); }
  for (const k of ['transitionStatus', 'isNew']) { const d = clone(FIX); d.items[4][k] = value; out.push(d); }   // 升降級(M2 第 05 張)
  for (const k of ['fromPriority', 'toPriority', 'fromConfidence', 'toConfidence', 'changedAt']) {
    const d = clone(FIX); d.items.find((i) => i.id === 'fire0').transition[k] = value; out.push(d);
  }
  for (const k of ['en', 'id']) {                                 // 缺 zh 時的退路欄位也會畫出
    const d = clone(FIX); d.items.find((i) => i.id === 'dwHit').matchedCompanies = [{ [k]: value }]; out.push(d);
  }
  for (const k of ['title', 'url', 'summary']) {                  // 暗網卡會畫出的欄位(victimName 不畫,遮罩名稱在 title 裡)
    const d = clone(FIX); d.items.find((i) => i.id === 'dwTw')[k] = value; out.push(d);
  }
  for (const k of ['key', 'name_zh', 'status', 'tier', 'items', 'raw', 'ms', 'error', 'degraded', 'truncated', 'staleDays', 'lastData']) {
    const d = clone(FIX); d.health[0][k] = value; d.health[0].name_zh = k === 'name_zh' ? value : ''; out.push(d);
  }
  for (const k of ['zh', 'en', 'kpiKey']) { const d = clone(FIX); d.watchlistMeta[0][k] = value; out.push(d); }   // KPI 磚(M2 第 07 張)
  for (const k of ['id', 'zh', 'en', 'companies']) { const d = clone(FIX); d.watchlistMeta[1][k] = value; d.watchlistMeta[1].zh = k === 'zh' || k === 'en' ? value : ''; out.push(d); }   // 群組分頁(M2 第 10 張)
  for (const k of ['id', 'zh', 'en']) {
    const d = clone(FIX); d.watchlistMeta[1].subsectors[0][k] = value; d.watchlistMeta[1].members[0][k] = value; out.push(d);
  }
  for (const k of ['sector', 'sub']) { const d = clone(FIX); d.items.find((i) => i.id === 'twHigh').matchedCompanies[0][k] = value; out.push(d); }
  { const d = clone(FIX); d.kpiWindowDays = value; out.push(d); }
  { const d = clone(FIX); d.trend.days[0] = value; out.push(d); }                     // 走勢(M2 第 08 張)
  for (const k of ['ransomLeak', 'big5']) { const d = clone(FIX); d.trend.series[k][0] = value; out.push(d); }
  for (const [grp, k] of [['prioCounts', 'P0'], ['confCounts', 'confirmed'], ['newCounts', 'total'], ['kpis', 'ransomLeak'], ['kpis', 'big5']]) {
    const d = clone(FIX); d[grp][k] = value; out.push(d);
  }
  return out;
}

test('VIEWS:整頁安全測試涵蓋所有分頁(前提)', () => {
  assert.deepEqual(VIEWS, ['overview', 'p1', 'tw', 'ot', 'dark', 'dark-all', 'msft', 'sector', 'archive', 'sources']);
});

test('跳脫:每個惡意字串放進每個資料欄位,每個分頁的輸出都安全', () => {
  for (const h of hostile) {
    for (const data of everyStringField(h.value)) {
      for (const v of VIEWS) assert.deepEqual(findProblems(page(v, data), OPTS), [], `${v} 值 ${JSON.stringify(h.value)}`);
    }
  }
});

test('前提:確認證據確實畫在總覽與 P0/P1 分頁的卡片上', () => {
  const d = clone(FIX); d.items.find((i) => i.id === 'p1new').confirmationSources = [{ type: '<b>x</b>', urls: [], confirmedAt: '', confirmedBy: '', status: 'confirmed' }];
  for (const v of ['overview', 'p1']) assert.ok(textContent(page(v, d)).includes('<b>x</b>'), v);
});

test('前提:暗網卡的惡意字串確實畫在暗網分頁上', () => {
  const d = clone(FIX); d.items.find((i) => i.id === 'dwTw').title = '<b>x</b>';
  assert.ok(textContent(page('dark', d)).includes('<b>x</b>'));
});

test('前提:監控名單的 en、id 退路確實畫在卡片上', () => {
  for (const k of ['en', 'id']) {
    const d = clone(FIX); d.items.find((i) => i.id === 'dwHit').matchedCompanies = [{ [k]: '<b>y</b>' }];
    assert.ok(textContent(page('dark', d)).includes('監控名單:<b>y</b>'), k);
  }
});

test('前提:群組名稱、子產業標籤、公司名確實畫在群組分頁上', () => {
  const d = clone(FIX);
  d.watchlistMeta[1].zh = '<b>g</b>'; d.watchlistMeta[1].subsectors[0].zh = '<b>s</b>'; d.watchlistMeta[1].members[0].zh = '<b>m</b>';
  const text = textContent(page('sector', d));
  for (const x of ['<b>g</b>', '子產業:<b>s</b>', '公司:<b>m</b>', '台積電（<b>s</b>）']) assert.ok(text.includes(x), x);
});

test('惡意的 twLevel 不會讓項目被當成臺灣相關', () => {
  for (const h of hostile) {
    const d = clone(FIX); d.items.find((i) => i.id === 'twMid').assessment.twLevel = h.value;
    assert.ok(!page('tw', d).includes('data-id="twMid"'), JSON.stringify(h.value));
  }
});

test('跳脫:惡意字串在畫面上原樣顯示為文字', () => {
  for (const h of hostile) {
    const d = clone(FIX);
    d.items[0].title = h.value; d.items[0].summary = h.value; d.generatedAt = h.value; d.health[0].name_zh = h.value;
    for (const v of ['p1', 'sources']) assert.ok(textContent(page(v, d)).includes(h.value), `${v} ${JSON.stringify(h.value)}`);
  }
});

test('class 只來自固定對照表,資料不能注入 class', () => {
  for (const p of ['" onmouseover="x', 'x" onclick="y', '__proto__', 'constructor', 'toString', 'hasOwnProperty']) {
    const d = clone(FIX);
    d.items[0].confidence = p; d.health[0].status = p;
    const card = app.renderCard({ ...d.items[0], priority: p });
    assert.match(card, /<article class="card p9 conf-unknown"/, p);
    const src = page('sources', { ...d, health: [d.health[0]] });             // 只留這一列,不被其他未知狀態的列掩蓋
    assert.equal((src.match(/class="status [a-z]+"/g) || []).join(), 'class="status unk"', p);
    assert.deepEqual(findProblems(card, OPTS), [], p);
    assert.deepEqual(findProblems(src, OPTS), [], p);
    assert.deepEqual(findProblems(page('p1', d), OPTS), [], p);
  }
});

test('Unknown 不被當成「未被勒索使用」(AC-R02)', () => {
  for (const v of [false, null, undefined, 'Known', 'yes', 1, 0, 'Unknown']) {
    const t = textContent(app.renderCard({ tags: ['kev'], kevRansom: v }));
    assert.ok(t.includes('勒索使用:未知'), String(v));
    assert.ok(!t.includes('未被勒索'), String(v));
  }
  assert.ok(textContent(app.renderCard({ tags: ['kev'], kevRansom: true })).includes('勒索使用:已知被勒索使用'));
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
  assert.match(app.renderCard({ url: 'javascript:alert(1)' }), /<a href="#" target="_blank"/);
});

test('網址欄位:通過協定過濾的網址仍要跳脫,標題、來源、確認證據三種連結都是(M4 第 21 張)', () => {
  const url = 'https://x.example/a?b=1&c="2"';
  const card = app.renderCard({ url, sources: [{ name: 'S', url }],
    confirmationSources: [{ type: 'REGULATOR', urls: [url], confirmedAt: '2026-11-01T00:00:00Z' }] });
  const hrefs = card.match(/href="[^"]*"/g);
  assert.deepEqual(hrefs, Array(3).fill('href="https://x.example/a?b=1&amp;c=&quot;2&quot;"'));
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
    { health: [null, 'x', 5, {}], prioCounts: 'x' }, { prioCounts: null }, { items: { length: 3 } }, { health: {} },
    { items: [{ priority: 'P1', sources: [null, 5, 'x'], admiraltyBasis: 'x', confirmationRetractions: [null, 5] }] }];
  for (const data of odd) {
    for (const v of VIEWS) {
      const html = page(v, data);
      assert.deepEqual(findProblems(html, OPTS), [], `${v} ${JSON.stringify(data)}`);
      assert.ok(html.startsWith('<div class="layout">'));
    }
  }
  assert.ok(textContent(page('overview', {})).includes('P3 —'));
  assert.ok(textContent(page('overview', { prioCounts: { P0: 3 } })).includes('P0 3'));
});

test('未跳脫的版本會讓同一組斷言失敗(AC-F01)', () => {
  let caught = 0;
  let relevant = 0;
  for (const h of hostile) {
    for (const ctx of h.contexts) {
      const fields = { text: ['title', 'summary', 'assets', 'kevRequiredAction', 'owner'], attr: ['id'], url: ['url'] }[ctx];
      for (const field of fields) {
        relevant += 1;
        const d = clone(FIX);
        d.items[4][field] = h.value;
        const html = UNSAFE.renderShell('p1', d, DUTY);
        assert.ok(findProblems(html, OPTS).length > 0, `未跳脫卻沒被抓到:${field} ${JSON.stringify(h.value)}`);
        assert.throws(() => assertSafeHtml(html, OPTS));
        caught += 1;
      }
    }
  }
  assert.equal(caught, relevant);
  assert.ok(relevant >= 40, `語料太少:${relevant}`);
  const d = clone(FIX);
  d.health[0].error = '<img src=x onerror=alert(1)>';
  assert.ok(findProblems(UNSAFE.renderShell('sources', d, DUTY), OPTS).length > 0);
  const d2 = clone(FIX);
  d2.rulesVersion = '<script>alert(1)</script>';                // generatedAt 會先換算成臺北時間,換算不了就是 —
  assert.ok(findProblems(UNSAFE.renderShell('overview', d2, DUTY), OPTS).length > 0);
});

// ── M2 第 14 張:封存分頁(資料來自月封存與索引,不是 latest.json)──
const archOf = (items, months) => ({ index: { months: months || [{ month: '2026-11', count: items.length }, { month: '2026-10', count: 1 }] },
  indexFailed: false, month: null, months: { '2026-11': { items } }, prio: ['P0', 'P1', 'P2', 'P3'], conf: 'all', limit: 50 });

test('跳脫:惡意字串放進封存月份的每個項目欄位、索引的月份與筆數,封存分頁的輸出都安全(中英)', () => {
  for (const h of hostile) {
    for (const data of everyStringField(h.value)) {
      for (const lang of ['zh', 'en']) {
        const html = app.renderShell('archive', FIX, DUTY, lang, archOf(data.items));
        assert.deepEqual(findProblems(html, OPTS), [], `${lang} 值 ${JSON.stringify(h.value)}`);
      }
    }
    const badIndex = archOf(FIX.items, [{ month: h.value, count: h.value }, { month: '2026-11', count: h.value }]);
    assert.deepEqual(findProblems(app.renderShell('archive', FIX, DUTY, 'zh', badIndex), OPTS), [], `索引 ${JSON.stringify(h.value)}`);
    const error = app.renderError('x', 'archive', DUTY, 'zh', archOf(everyStringField(h.value)[0].items));
    assert.deepEqual(findProblems(error, { ...OPTS, allowedAttrs: [...OPTS.allowedAttrs, 'role'] }), [], `主資料失敗時 ${JSON.stringify(h.value)}`);
  }
});

test('前提:封存分頁確實畫出月份裡的卡片;未跳脫的版本在封存分頁上會被抓到', () => {
  const d = clone(FIX);
  d.items[4].title = '<img src=x onerror=alert(1)>';
  const arch = archOf(d.items);
  assert.ok(textContent(app.renderShell('archive', FIX, DUTY, 'zh', arch)).includes('<img src=x onerror=alert(1)>'));
  assert.ok(findProblems(UNSAFE.renderShell('archive', FIX, DUTY, 'zh', arch), OPTS).length > 0);
});

// ── M2 第 21 張:封存搜尋 ──
test('跳脫:搜尋狀態下——惡意字串當關鍵字、或放進每個項目欄位再搜尋,整頁與局部重畫的兩段都安全(中英)', () => {
  for (const h of hostile) {
    for (const lang of ['zh', 'en']) {
      const asQuery = { ...archOf(FIX.items), q: h.value };
      const html = app.renderShell('archive', FIX, DUTY, lang, asQuery);
      assert.deepEqual(findProblems(html, OPTS), [], `${lang} 關鍵字 ${JSON.stringify(h.value)}`);
      assert.ok(!/<input[^>]*value=/.test(html), '搜尋框不帶 value');
      const parts = app.archiveParts(lang, asQuery);
      assert.deepEqual(findProblems(parts.count + parts.results, OPTS), [], `${lang} 局部 ${JSON.stringify(h.value)}`);
      for (const data of everyStringField(h.value)) {
        const searched = { ...archOf(data.items), q: ' ' };               // 空白:沒有詞,全部列出——惡意欄位都會被畫出來
        assert.deepEqual(findProblems(app.renderShell('archive', FIX, DUTY, lang, searched), OPTS), [], `${lang} 值 ${JSON.stringify(h.value)}`);
        const p = app.archiveParts(lang, searched);
        assert.deepEqual(findProblems(p.count + p.results, OPTS), [], `${lang} 局部值 ${JSON.stringify(h.value)}`);
      }
    }
  }
});

test('前提:局部重畫的結果區確實畫出卡片;未跳脫的版本會被抓到', () => {
  const d = clone(FIX);
  d.items[4].title = '<img src=x onerror=alert(1)>';
  const arch = { ...archOf(d.items), q: 'onerror' };
  assert.ok(textContent(app.archiveParts('zh', arch).results).includes('<img src=x onerror=alert(1)>'), '搜得到、而且是以文字畫出');
  assert.ok(findProblems(UNSAFE.archiveParts('zh', arch).results, OPTS).length > 0);
});

test('輸入框只有封存搜尋一處:封存分頁恰好一個 <input>,其他分頁與錯誤畫面都沒有', () => {
  const inputs = (html) => (html.match(/<input\b/g) || []).length;
  for (const lang of ['zh', 'en']) {
    for (const v of app.VIEWS) {
      const html = app.renderShell(v.id, FIX, DUTY, lang, archOf(FIX.items));
      assert.equal(inputs(html), v.id === 'archive' ? 1 : 0, `${lang} ${v.id}`);
    }
    assert.equal(inputs(app.renderError('x', 'overview', DUTY, lang, archOf(FIX.items))), 0);
  }
});

test('M4-31 中英文卡片使用當輪判定理由，不靠標籤重新判定', () => {
  for (const [twLevel, zh, en] of [['高', '高', 'High'], ['中', '中', 'Medium'], ['低', '低', 'Low']]) {
    const it = { tags: ['taiwan'], assessment: { twLevel, twNoteZh: '中文依據', twNoteEn: 'English evidence' } };
    const card = app.renderCard(it, 'zh'), english = app.renderCard(it, 'en');
    assert.ok(card.includes('臺灣相關性（' + zh + '） · 中文依據'));
    assert.ok(english.includes('Taiwan relevance (' + en + ') · English evidence'));
    assert.ok(!card.includes('English evidence') && !english.includes('中文依據'));
  }
});

test('M4-31 舊資料共用說明不宣稱關鍵字命中；無關或缺漏不補理由', () => {
  const it = { assessment: { twLevel: '中', twNoteZh: '內文含臺灣關鍵字', twNoteEn: 'Content mentions Taiwan keywords' } };
  assert.ok(app.renderCard(it, 'zh').includes('舊資料未區分文字關鍵字與標籤'));
  assert.ok(app.renderCard(it, 'en').includes('Legacy data does not distinguish a keyword match from a tag'));
  for (const assessment of [null, { twLevel: '無', twNoteZh: '不顯示' }, { twLevel: '高' },
    { twLevel: '中', twNoteZh: {} }, { twLevel: '低', twNoteZh: '  ' }, { twLevel: 'constructor', twNoteZh: '錯誤' }]) {
    assert.ok(!app.renderCard({ tags: ['taiwan'], assessment }).includes('臺灣相關性'));
  }
});

test('M4-31 理由以文字呈現，兩種語言均跳脫', () => {
  for (const lang of ['zh', 'en']) {
    const note = '<b>TW & evidence</b>';
    const html = app.renderCard({ assessment: { twLevel: '中', twNoteZh: note, twNoteEn: note } }, lang);
    assert.ok(html.includes('&lt;b&gt;TW &amp; evidence&lt;/b&gt;'));
    assertSafeHtml(html, OPTS);
  }
});
