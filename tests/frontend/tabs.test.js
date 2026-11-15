'use strict';
// 第 25 張:分頁式前端的純邏輯與繪製(SPEC §9.1、§9.2 F-7、F-8、F-9、F-13、F-14、AC-F02、AC-F13)。
// 只用 Node 內建模組;docs/app.js 以 module.exports 提供各測試縫。
const test = require('node:test');
const assert = require('node:assert/strict');
const app = require('../../docs/app.js');

test('route:已知分頁原樣回傳,其他一律回總覽', () => {
  assert.equal(app.route('#overview'), 'overview');
  assert.equal(app.route('#p1'), 'p1');
  assert.equal(app.route('#sources'), 'sources');
  // `#tw`、`#dark` 屬第 26 張;加入後這兩個預期值要跟著改
  for (const h of ['', '#', '#tw', '#dark', '#P1', '#p1 ', '#<script>', 'p1', '#constructor', '#__proto__', 'xp1', '/sources', '?#p1', undefined, null, 7]) {
    assert.equal(app.route(h), 'overview', JSON.stringify(h));
  }
});

test('highRisk:只留 P0/P1;P0 在前,同級依日期新到舊,同時刻依 id', () => {
  const items = [
    { id: 'p3', priority: 'P3', date: '2026-11-14T00:00:00+00:00' },
    { id: 'b', priority: 'P1', date: '2026-11-10T00:00:00+00:00' },
    { id: 'a', priority: 'P1', date: '2026-11-10T00:00:00+00:00' },
    { id: 'new', priority: 'P1', date: '2026-11-12T01:02:03.456789+00:00' },     // 實際資料帶微秒
    { id: 'tz', priority: 'P1', date: '2026-11-12T08:00:00+08:00' },             // = 00:00Z,比 new 舊
    { id: 'old0', priority: 'P0', date: '2026-01-01T00:00:00+00:00' },
    { id: 'p2', priority: 'P2', date: '2026-11-14T00:00:00+00:00' },
    { id: 'bad', priority: 'P1', date: 'not-a-date' },                           // 無法解析的日期排在同級最後
    { id: 'unv', priority: 'P1', date: '2026-11-11T00:00:00+00:00', unverifiedClaim: true },  // 待驗證不另外前移
  ];
  const before = JSON.stringify(items);
  assert.deepEqual(app.highRisk(items).map((i) => i.id), ['old0', 'new', 'tz', 'unv', 'a', 'b', 'bad']);
  assert.equal(JSON.stringify(items), before, '不得改動輸入');
});

test('highRisk:輸入異常時回傳空陣列,略過非物件', () => {
  for (const v of [undefined, null, {}, 'x', 3]) assert.deepEqual(app.highRisk(v), []);
  assert.deepEqual(app.highRisk([null, 'P0', 5, { id: 'k', priority: 'P0', date: '2026-11-01' }]).map((i) => i.id), ['k']);
  // priority 只認自有鍵:原型鏈上的同名屬性不算高風險
  assert.deepEqual(app.highRisk(['constructor', 'toString', '__proto__'].map((p) => ({ id: p, priority: p }))), []);
});

test('isFire:P0、已獨立確認、勒索標籤三者都成立才顯示 🔥(F-8)', () => {
  const fire = { priority: 'P0', independentConfirmation: true, tags: ['leak', 'ransom'] };
  assert.equal(app.isFire(fire), true);
  assert.equal(app.isFire({ ...fire, priority: 'P1' }), false, 'P1 不用 🔥');
  assert.equal(app.isFire({ ...fire, independentConfirmation: false }), false, '未獨立確認');
  assert.equal(app.isFire({ ...fire, independentConfirmation: 'true' }), false, '只認布林 true');
  assert.equal(app.isFire({ ...fire, tags: ['leak'] }), false, '不是勒索事件');
  assert.equal(app.isFire({ ...fire, tags: 'ransom' }), false, 'tags 不是陣列');
  assert.equal(app.isFire({ ...fire, tags: undefined, claimGroup: 'lockbit' }), false, '不看 claimGroup');
  for (const v of [undefined, null, 'P0', []]) assert.equal(app.isFire(v), false);
});

function memStorage(init) {
  const m = new Map(Object.entries(init || {}));
  return { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => { m.set(k, String(v)); }, m };
}
const KEY = 'dsvnext_duty_idx';
const ids = (r) => [r.duty.id, r.deputy.id];

test('ANALYSTS:7 位值班分析師,順序照舊站', () => {
  assert.deepEqual(app.ANALYSTS.map((a) => a.id), ['sindy', 'neon', 'vita', 'anita', 'ruby', 'yumi', 'elisa']);
  assert.deepEqual(app.ANALYSTS.map((a) => a.name), ['SINDY', 'NEON', 'VITA', 'ANITA', 'RUBY', 'YUMI', 'ELISA']);
});

test('rotateDuty:首訪隨機起點並記下;副值班是下一位(F-13)', () => {
  const s = memStorage();
  assert.deepEqual(ids(app.rotateDuty(s, () => 0)), ['sindy', 'neon']);
  assert.equal(s.m.get(KEY), '0');
  assert.deepEqual(ids(app.rotateDuty(memStorage(), () => 0.5)), ['anita', 'ruby']);       // floor(3.5)
  assert.deepEqual(ids(app.rotateDuty(memStorage(), () => 0.9999)), ['elisa', 'sindy']);   // 副值班繞回第一位
});

test('rotateDuty:已有紀錄時換下一位,繞回開頭;連續兩次載入主值班不同(AC-F13)', () => {
  assert.deepEqual(ids(app.rotateDuty(memStorage({ [KEY]: '3' }), () => 0)), ['ruby', 'yumi']);
  const s = memStorage({ [KEY]: '6' });
  assert.deepEqual(ids(app.rotateDuty(s, () => 0.5)), ['sindy', 'neon']);
  assert.equal(s.m.get(KEY), '0');
  const t = memStorage();
  const seen = [];
  for (let i = 0; i < 8; i++) seen.push(app.rotateDuty(t, () => 0.5).duty.id);
  for (let i = 1; i < seen.length; i++) assert.notEqual(seen[i], seen[i - 1]);
  assert.equal(new Set(seen.slice(0, 7)).size, 7, '七次輪完每一位');
});

test('rotateDuty:紀錄格式不符或越界時視同首訪', () => {
  for (const bad of ['x', '', '-1', '7', '99', '3.5', ' 3', '0x2', 'NaN']) {
    const s = memStorage({ [KEY]: bad });
    assert.deepEqual(ids(app.rotateDuty(s, () => 0)), ['sindy', 'neon'], JSON.stringify(bad));
    assert.equal(s.m.get(KEY), '0');
  }
});

test('rotateDuty:隨機函式回傳越界值時仍落在名單內', () => {
  for (const r of [1, 1.5, -0.1, NaN, Infinity]) {
    const res = app.rotateDuty(memStorage(), () => r);
    assert.ok(app.ANALYSTS.includes(res.duty), String(r));
    assert.equal(app.ANALYSTS[(app.ANALYSTS.indexOf(res.duty) + 1) % 7], res.deputy);
  }
});

test('rotateDuty:沒有儲存空間或存取拋例外時仍正常(AC-F07)', () => {
  const boom = () => { throw new Error('SecurityError'); };
  for (const s of [null, undefined, {}, { getItem: boom, setItem: boom }, { getItem: () => '2', setItem: boom }]) {
    const res = app.rotateDuty(s, () => 0);
    assert.ok(app.ANALYSTS.includes(res.duty));
  }
  assert.deepEqual(ids(app.rotateDuty({ getItem: () => '2', setItem: boom }, () => 0)), ['anita', 'ruby']);
  assert.deepEqual(ids(app.rotateDuty({ getItem: boom, setItem: () => {} }, () => 0)), ['sindy', 'neon']);
});

// 附錄 F 是 SOP 說明文字的單一來源;前端對照表必須和它逐字相同(第 25 張決議 Q6)。
const fs = require('node:fs');
const path = require('node:path');
const ROOT = path.join(__dirname, '..', '..');

function appendixF() {
  const spec = fs.readFileSync(path.join(ROOT, 'SPEC.md'), 'utf8');
  const start = spec.indexOf('\n## 附錄 F');
  assert.ok(start >= 0, 'SPEC.md 找不到附錄 F');
  const next = spec.indexOf('\n## ', start + 1);
  const rows = {};
  for (const line of spec.slice(start, next < 0 ? undefined : next).split('\n')) {
    const m = line.match(/^\| `([^`]+)` \|/);
    if (!m) continue;
    const cells = line.replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
    rows[m[1]] = cells[2];                                   // 欄位:代號|狀態|中文|English|Owner|SLA
  }
  return rows;
}

test('SOP_TEXT:代號與中文說明和附錄 F 逐字相同', () => {
  const f = appendixF();
  assert.ok(Object.keys(f).length >= 10, '附錄 F 解析結果太少,表格格式可能變了');
  assert.deepEqual(Object.keys(app.SOP_TEXT).sort(), Object.keys(f).sort());
  for (const [code, text] of Object.entries(f)) assert.equal(app.SOP_TEXT[code], text, code);
});

test('SOP_TEXT:黃金檔會指派的每個代號都有說明', () => {
  const golden = JSON.parse(fs.readFileSync(path.join(ROOT, 'tests', 'golden', 'rules-table.json'), 'utf8'));
  const codes = new Set(golden.sop.map((r) => r.code));
  assert.ok(codes.size >= 8);
  for (const c of codes) assert.ok(app.sopText(c), c);
});

test('sopText:未知代號或原型鏈上的鍵回傳空字串', () => {
  assert.equal(app.sopText('T-01'), app.SOP_TEXT['T-01']);
  for (const c of ['T-99', '', 'constructor', '__proto__', 'toString', undefined, null]) assert.equal(app.sopText(c), '', String(c));
});

// ── S5 卡片 ────────────────────────────────────────────────────────────────
const { textContent, findProblems, assertSafeHtml } = require('./harness.js');
const hostile = require('./fixtures/hostile.js');
const CARD_OPTS = { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target'] };
const UNSAFE = app.createRenderer((v) => String(v == null ? '' : v), (v) => String(v == null ? '' : v));

function cardItem(over) {
  return {
    id: 'c1', date: '2026-11-12T21:26:33+00:00', title: '台積電員工個資外洩', summary: '摘要文字', url: 'https://example.com/c1',
    priority: 'P1', priorityRule: 'R-WATCH-HIT', confidence: 'credible', admiralty: 'B3',
    admiraltyBasis: { rel: 'B', relZh: '編輯標準完善之資安專業媒體', cred: 3, credZh: '未經獨立證實;內容合理' },
    sources: [{ name: 'DataBreaches.net', url: 'https://databreaches.net/x' }, { name: 'RansomLook', url: 'https://www.ransomlook.io/recent' }],
    action: 'T-05', owner: 'CSIRT', sla: '24h', tags: ['leak'], independentConfirmation: false, unverifiedClaim: false,
    confirmationRetractions: [], ...over,
  };
}
const card = (over) => app.renderCard(cardItem(over));

test('renderCard:輸出安全,含優先序、規則代號、標題連結與台北日期', () => {
  const html = card();
  assertSafeHtml(html, CARD_OPTS);
  const text = textContent(html);
  for (const s of ['P1', 'R-WATCH-HIT', '台積電員工個資外洩', '摘要文字', '2026-11-13']) assert.ok(text.includes(s), s);  // 21:26Z = 台北隔天
  assert.match(html, /<article class="card p1 conf-credible" data-id="c1">/);
  assert.match(html, /href="https:\/\/example\.com\/c1" target="_blank" rel="noopener noreferrer"/);
  assert.ok(!textContent(card({ date: 'garbage' })).includes('garbage'), '無法解析的日期不原樣顯示');
});

test('renderCard:信心用顏色 class、圖示與文字三重表示;未知值不信任資料', () => {
  const cases = { confirmed: ['✔', '已證實'], credible: ['◐', '可能'], unverified: ['?', '未核實'] };
  for (const [conf, [icon, label]] of Object.entries(cases)) {
    const html = card({ confidence: conf });
    assert.match(html, new RegExp(`class="card p1 conf-${conf}"`));
    assert.ok(html.includes(`<span class="conf conf-${conf}"><span class="conf-icon" aria-hidden="true">${icon}</span>${label}</span>`), conf);
  }
  for (const bad of ['high', '" onclick="x', 'constructor', undefined]) {
    const html = card({ confidence: bad });
    assert.match(html, /class="card p1 conf-unknown"/);
    assert.ok(textContent(html).includes('信心未知'));
  }
  assert.match(card({ priority: 'P9' }), /class="card p9 /);
});

test('renderCard:Admiralty 晶片以 <details> 展開兩軸依據;沒有依據時只顯示代號', () => {
  const html = card();
  assert.ok(html.includes('<details class="adm"><summary>Admiralty B3</summary>'));
  // <details> 是區塊元素,放進 <p> 會讓瀏覽器提早結束段落、打亂版面
  assert.doesNotMatch(html, /<p[^>]*>(?:(?!<\/p>)[\s\S])*<details/);
  const text = textContent(html);
  for (const s of ['來源可靠度 B', '編輯標準完善之資安專業媒體', '資訊可信度 3', '未經獨立證實;內容合理']) assert.ok(text.includes(s), s);
  const bare = card({ admiraltyBasis: null });
  assert.ok(!bare.includes('<details'));
  assert.ok(bare.includes('<span class="adm">Admiralty B3</span>'));
  assert.ok(!card({ admiralty: '', admiraltyBasis: null }).includes('Admiralty'));
});

test('renderCard:來源連結、來源數與佐證數(有才顯示)', () => {
  const text = textContent(card({ corroboration: 2 }));
  assert.ok(text.includes('來源 2'));
  assert.ok(text.includes('DataBreaches.net'));
  assert.ok(text.includes('佐證 2'));
  assert.match(card(), /href="https:\/\/www\.ransomlook\.io\/recent"/);
  for (const c of [undefined, 0, '2', 1.5, -1]) assert.ok(!textContent(card({ corroboration: c })).includes('佐證'), String(c));
  assert.ok(textContent(card({ sources: 'x' })).includes('來源 0'));
  assert.match(card({ sources: [{ name: 'Evil', url: 'javascript:alert(1)' }] }), /href="#"/);
});

test('renderCard:處置代號、SOP 說明、Owner 與 SLA', () => {
  const text = textContent(card());
  for (const s of ['T-05', app.SOP_TEXT['T-05'], 'CSIRT', '24h']) assert.ok(text.includes(s), s);
  const unknown = textContent(card({ action: 'T-99' }));
  assert.ok(unknown.includes('T-99'));
  assert.ok(!textContent(card({ action: null, owner: null, sla: null })).includes('處置'));
});

test('renderCard:🔥 只給已獨立確認的 P0 勒索;待驗證標記且不用 🔥(F-8)', () => {
  const fire = { priority: 'P0', independentConfirmation: true, tags: ['ransom'] };
  assert.ok(card(fire).includes('<span class="fire" aria-label="已獨立確認的勒索事件">🔥</span>'));
  assert.ok(!card({ ...fire, priority: 'P1' }).includes('🔥'));
  const pending = card({ priority: 'P1', unverifiedClaim: true });
  assert.ok(pending.includes('<span class="pending">待驗證</span>'));
  const both = card({ ...fire, unverifiedClaim: true });
  assert.ok(both.includes('待驗證') && !both.includes('🔥'), '待驗證優先,不用 🔥');
  assert.ok(!card({ unverifiedClaim: 'true' }).includes('待驗證'));
});

test('renderCard:撤回紀錄顯示一行「確認已撤回」與台北日期,不顯示原因', () => {
  const html = card({ confirmationRetractions: [{ status: 'retracted', retractedAt: '2026-11-01T16:30:00+00:00', auditIncomplete: false }] });
  assert.ok(textContent(html).includes('確認已撤回(2026-11-02)'));
  assert.ok(!card().includes('撤回'));
  assert.ok(!card({ confirmationRetractions: 'x' }).includes('撤回'));
  const two = textContent(card({ confirmationRetractions: [{ retractedAt: '2026-11-01T00:00:00Z' }, { retractedAt: 'bad' }] }));
  assert.ok(two.includes('確認已撤回(2026-11-01、—)'));
});

test('renderCard:KEV 卡片保留資產、勒索使用(Unknown 不等於未使用,AC-R02)、修補期限與要求行動', () => {
  const kev = { tags: ['kev', 'vuln'], assets: 'Acme Widget', kevRansom: false, kevDueDate: '2026-11-20', kevRequiredAction: '依原廠指示修補' };
  const text = textContent(card(kev));
  for (const s of ['Acme Widget', '勒索使用:未知', '2026-11-20', '依原廠指示修補']) assert.ok(text.includes(s), s);
  assert.ok(textContent(card({ ...kev, kevRansom: true })).includes('勒索使用:已知被勒索使用'));
  assert.ok(!textContent(card()).includes('勒索使用'), '非 KEV 卡不顯示 KEV 欄位');
});

const CARD_FIELDS = ['id', 'title', 'summary', 'url', 'priority', 'priorityRule', 'admiralty', 'action', 'owner', 'sla', 'assets', 'kevRequiredAction'];

test('renderCard:每個惡意字串放進每個欄位,輸出都安全(AC-F01)', () => {
  for (const h of hostile) {
    for (const f of CARD_FIELDS) {
      const html = card({ tags: ['kev'], [f]: h.value });
      assert.deepEqual(findProblems(html, CARD_OPTS), [], `${f} ${JSON.stringify(h.value)}`);
    }
    for (const html of [
      card({ sources: [{ name: h.value, url: h.value }] }),
      card({ admiraltyBasis: { rel: h.value, relZh: h.value, cred: h.value, credZh: h.value } }),
      card({ confirmationRetractions: [{ retractedAt: h.value }] }),
    ]) assert.deepEqual(findProblems(html, CARD_OPTS), [], JSON.stringify(h.value));
  }
});

test('renderCard:未跳脫的版本會讓同一組斷言失敗(測試有牙齒)', () => {
  const bad = hostile.find((h) => /<script/i.test(h.value)).value;
  assert.notDeepEqual(findProblems(UNSAFE.renderCard(cardItem({ title: bad })), CARD_OPTS), []);
  assert.notDeepEqual(findProblems(UNSAFE.renderCard(cardItem({ url: 'javascript:alert(1)' })), CARD_OPTS), []);
});
