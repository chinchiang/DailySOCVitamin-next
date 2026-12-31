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
  assert.equal(app.route('#tw'), 'tw');
  assert.equal(app.route('#dark'), 'dark');
  assert.equal(app.route('#dark-all'), 'dark-all');
  assert.equal(app.route('#ot'), 'ot');                                       // M4 第 12 張
  assert.equal(app.route('#msft'), 'msft');
  for (const h of ['', '#', '#OT', '#ot ', '#MSFT', '#ms', '#TW', '#DARK', '#dark-all ', '#dark/all', '#darkall', '#P1', '#p1 ', '#<script>', 'p1', '#constructor', '#__proto__', 'xp1', '/sources', '?#p1', undefined, null, 7]) {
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

function appendixF(col = 2) {
  const spec = fs.readFileSync(path.join(ROOT, 'SPEC.md'), 'utf8');
  const start = spec.indexOf('\n## 附錄 F');
  assert.ok(start >= 0, 'SPEC.md 找不到附錄 F');
  const next = spec.indexOf('\n## ', start + 1);
  const rows = {};
  for (const line of spec.slice(start, next < 0 ? undefined : next).split('\n')) {
    const m = line.match(/^\| `([^`]+)` \|/);
    if (!m) continue;
    const cells = line.replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
    rows[m[1]] = cells[col];                                 // 欄位:代號|狀態|中文|English|Owner|SLA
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
  // 桌面 hover:summary 的 title 帶兩軸依據(原生提示);點擊仍可展開
  assert.ok(html.includes('<details class="adm"><summary title="來源可靠度 B:編輯標準完善之資安專業媒體\n資訊可信度 3:未經獨立證實;內容合理">Admiralty B3</summary>'));
  const tricky = card({ admiraltyBasis: { rel: '"', relZh: '<x>', cred: '&', credZh: "'" } });
  assert.ok(tricky.includes('title="來源可靠度 &quot;:&lt;x&gt;\n資訊可信度 &amp;:&#39;"'), 'title 經跳脫');
  // <details> 是區塊元素,放進 <p> 會讓瀏覽器提早結束段落、打亂版面
  assert.doesNotMatch(html, /<p[^>]*>(?:(?!<\/p>)[\s\S])*<details/);
  const text = textContent(html);
  for (const s of ['來源可靠度 B', '編輯標準完善之資安專業媒體', '資訊可信度 3', '未經獨立證實;內容合理']) assert.ok(text.includes(s), s);
  for (const basis of ['x', 5, true]) assert.ok(!card({ admiraltyBasis: basis }).includes('<details'), String(basis));
  const bare = card({ admiraltyBasis: null });
  assert.ok(!bare.includes('<details'));
  assert.ok(bare.includes('<span class="adm">Admiralty B3</span>'));
  assert.ok(!card({ admiralty: '', admiraltyBasis: null }).includes('Admiralty'));
});

test('renderCard:來源連結、來源數與佐證數(≥ 2 才顯示;單一來源的 1 不顯示)', () => {
  const text = textContent(card({ corroboration: 2 }));
  assert.ok(text.includes('來源 2'));
  assert.ok(text.includes('DataBreaches.net'));
  assert.ok(text.includes('佐證 2'));
  assert.match(card(), /href="https:\/\/www\.ransomlook\.io\/recent"/);
  assert.ok(textContent(card({ corroboration: 3 })).includes('佐證 3'));
  for (const c of [undefined, 1, 0, '2', 1.5, -1, Infinity, true]) assert.ok(!textContent(card({ corroboration: c })).includes('佐證'), String(c));
  for (const src of ['x', [], [null, 5]]) assert.ok(!card({ sources: src }).includes('class="sources"'), '沒有來源時不留空殼');
  assert.match(card({ sources: [{ name: 'Evil', url: 'javascript:alert(1)' }] }), /href="#"/);
});

test('renderCard:處置代號、SOP 說明、Owner 與 SLA', () => {
  const text = textContent(card());
  for (const s of ['T-05', app.SOP_TEXT['T-05'], 'CSIRT', '24h']) assert.ok(text.includes(s), s);
  const unknown = textContent(card({ action: 'T-99' }));
  assert.ok(unknown.includes('T-99'));
  assert.ok(!card({ action: null, owner: null, sla: '' }).includes('class="action"'), '全部缺值時不留空段落');
  assert.ok(text.includes(app.SOP_TEXT['T-05'] + ' · Owner CSIRT · SLA 24h'), '三段以 · 分隔');
  // 只顯示有值的部分,不留「Owner  · SLA 」這種空殼(AC-F02)
  const only = textContent(card({ action: 'T-05', owner: null, sla: '' }));
  assert.ok(only.includes('T-05') && !only.includes('Owner') && !only.includes('SLA'));
  const ownerOnly = textContent(card({ action: null, owner: 'CSIRT', sla: null }));
  assert.ok(ownerOnly.includes('Owner CSIRT') && !ownerOnly.includes('處置') && !ownerOnly.includes('SLA'));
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

// 升降級與 NEW(F-7、§6.9;M2 第 05 張決議 T3):箭頭＋文字＋前後值,不只靠顏色
const moved = (status, from, to) => ({ transitionStatus: status, transition: { fromPriority: from[0], toPriority: to[0],
  fromConfidence: from[1], toConfidence: to[1], changedAt: '2026-11-19T09:00:00+08:00' } });

test('renderCard:升級顯示箭頭、文字與優先序的前後值', () => {
  const html = card({ priority: 'P1', ...moved('ESCALATED', ['P2', 'credible'], ['P1', 'credible']) });
  assertSafeHtml(html, CARD_OPTS);
  assert.ok(html.includes('<span class="trend up"><span aria-hidden="true">▲</span> 升級 P2→P1</span>'), html);
});

test('renderCard:優先序沒變時顯示信心的前後值;降級用 ▼(AC-T02 與降級對稱)', () => {
  const up = card({ confidence: 'confirmed', ...moved('ESCALATED', ['P1', 'credible'], ['P1', 'confirmed']) });
  assert.ok(up.includes('<span class="trend up"><span aria-hidden="true">▲</span> 升級 可能→已證實</span>'), up);
  const down = card({ priority: 'P2', ...moved('DE-ESCALATED', ['P1', 'confirmed'], ['P2', 'confirmed']) });
  assert.ok(down.includes('<span class="trend down"><span aria-hidden="true">▼</span> 降級 P1→P2</span>'), down);
});

test('renderCard:ONGOING、NEW 與表外的狀態不顯示升降級;前後值異常時只顯示箭頭與文字', () => {
  for (const st of ['ONGOING', 'NEW', 'UP', 'constructor', '__proto__', undefined, 5]) {
    assert.ok(!card(moved(st, ['P2', 'credible'], ['P1', 'credible'])).includes('class="trend'), String(st));
  }
  const bare = '<span class="trend up"><span aria-hidden="true">▲</span> 升級</span>';
  for (const tr of [undefined, null, 'x', {}, { fromPriority: null, toPriority: 'P1' }, { fromPriority: 'P9', toPriority: 'P1' },
    { fromPriority: 'P1', toPriority: 'P1', fromConfidence: 'rumour', toConfidence: 'confirmed' },
    { fromPriority: 'P1', toPriority: 'P1', fromConfidence: null, toConfidence: 'confirmed' }]) {
    const html = card({ transitionStatus: 'ESCALATED', transition: tr });
    assert.ok(html.includes(bare), JSON.stringify(tr) + ' ' + html);
  }
});

test('renderCard:isNew 為真才顯示 NEW 徽章;第一輪(NEW 但 isNew 為假)不顯示', () => {
  const fresh = card({ isNew: true, ...moved('NEW', [null, null], ['P1', 'credible']) });
  assertSafeHtml(fresh, CARD_OPTS);
  assert.ok(fresh.includes('<span class="new-badge">NEW 新增</span>'), fresh);
  for (const v of [false, 'true', 1, undefined]) {
    assert.ok(!card({ isNew: v, ...moved('NEW', [null, null], ['P1', 'credible']) }).includes('new-badge'), String(v));
  }
  // 前端不信任資料:兩個旗標矛盾(isNew 卻有升級)時兩個都照實顯示,不互相吃掉
  const both = card({ isNew: true, ...moved('ESCALATED', ['P2', 'credible'], ['P1', 'credible']) });
  assert.ok(both.includes('new-badge') && both.includes('class="trend up"'), both);
});

test('英文版:卡片的升降級與 NEW 用英文字串', () => {
  const items = [
    { ...cardItem({ id: 'up' }), ...moved('ESCALATED', ['P2', 'credible'], ['P1', 'credible']) },
    { ...cardItem({ id: 'conf', confidence: 'credible' }), ...moved('DE-ESCALATED', ['P1', 'confirmed'], ['P1', 'credible']) },
    { ...cardItem({ id: 'fresh', isNew: true }), ...moved('NEW', [null, null], ['P1', 'credible']) },
  ];
  const text = textContent(app.renderView('p1', { items }, DUTY, 'en'));
  for (const sub of ['Escalated P2→P1', 'De-escalated Confirmed→Probable', 'NEW']) assert.ok(text.includes(sub), sub);
  for (const sub of ['升級', '降級', '新增']) assert.ok(!text.includes(sub), sub);
});

test('renderCard:撤回紀錄顯示一行「確認已撤回」與台北日期,不顯示原因', () => {
  const html = card({ confirmationRetractions: [{ status: 'retracted', retractedAt: '2026-11-01T16:30:00+00:00', auditIncomplete: false }] });
  assert.ok(textContent(html).includes('確認已撤回(2026-11-02)'));
  assert.ok(!card().includes('撤回'));
  assert.ok(!card({ confirmationRetractions: 'x' }).includes('撤回'));
  const two = textContent(card({ confirmationRetractions: [{ retractedAt: '2026-11-01T00:00:00Z' }, { retractedAt: 'bad' }] }));
  assert.ok(two.includes('確認已撤回(2026-11-01、—)'));
});

// 第 30 張 S1:確認清單的證據(AC-R05)。取自前端固定資料;它與收集端輸出同形由
// tests/test_confirmations.py 的 FrontendContractTest 核對(S6)
const CONFIRMED = require('./fixtures/latest.fixture.json').items.find((i) => i.id === 'p1a').confirmationSources[0];

test('renderCard:確認證據每筆一行,含類型標籤、證據連結、台北日期與登錄者(AC-R05)', () => {
  const html = card({ confirmationSources: [CONFIRMED] });
  assertSafeHtml(html, CARD_OPTS);
  assert.ok(textContent(html).includes('獨立確認:主管機關 · 證據 1、證據 2 · 2026-11-02 · 登錄者 SOC-L2'));  // 16:30Z = 台北隔天
  assert.ok(html.includes('<a href="https://gov.example/a" target="_blank" rel="noopener noreferrer">證據 1</a>'));
  assert.ok(html.includes('<a href="#" target="_blank" rel="noopener noreferrer">證據 2</a>'), '非 http(s) 網址經 safeUrl 變 #');
  const labels = { VICTIM_STATEMENT: '受害者聲明', REGULATOR: '主管機關', LAW_ENFORCEMENT: '執法機關', INDEPENDENT_REPORTING: '獨立報導' };
  for (const [type, zh] of Object.entries(labels)) {
    assert.ok(textContent(card({ confirmationSources: [{ ...CONFIRMED, type }] })).includes('獨立確認:' + zh + ' · '), type);
  }
});

test('renderCard:確認證據的缺值與異常資料', () => {
  const t = (sources) => textContent(card({ confirmationSources: sources }));
  assert.ok(t([{ ...CONFIRMED, type: 'WHISTLEBLOWER' }]).includes('獨立確認:WHISTLEBLOWER · '), '未知類型原樣顯示');
  assert.ok(!t([{ ...CONFIRMED, confirmedBy: null }]).includes('登錄者'), '沒有登錄者就不顯示');
  assert.ok(!t([{ ...CONFIRMED, confirmedBy: '' }]).includes('登錄者'), '空字串也不顯示');
  for (const by of [5, true, {}, ['x']]) assert.ok(!t([{ ...CONFIRMED, confirmedBy: by }]).includes('登錄者'), `非字串 ${JSON.stringify(by)}`);
  assert.ok(t([{ ...CONFIRMED, urls: 'https://x.example/' }]).includes('獨立確認:主管機關 · 2026-11-02'), 'urls 不是陣列:不畫連結');
  assert.ok(t([{ ...CONFIRMED, confirmedAt: 'bad' }]).includes(' · — · '), '日期解析不了顯示 —');
  assert.ok(t([{ ...CONFIRMED, confirmedAt: null }]).includes(' · — · '), '以 id 指認可沒有確認時間:顯示 —');
  const two = card({ confirmationSources: [CONFIRMED, 'x', null, { ...CONFIRMED, type: 'LAW_ENFORCEMENT' }] });
  assert.equal((two.match(/class="confirmed"/g) || []).length, 2, '非物件略過,其餘每筆一行');
  for (const none of [undefined, [], 'x', {}]) assert.ok(!card({ confirmationSources: none }).includes('獨立確認'), String(none));
  const both = card({ confirmationSources: [CONFIRMED], confirmationRetractions: [{ retractedAt: '2026-11-03T00:00:00Z' }] });
  assert.ok(both.indexOf('class="confirmed"') < both.indexOf('class="retracted"'), '確認證據排在撤回紀錄之前');
});

test('renderCard:確認與撤回並存時,撤回那行寫明是「另有 N 筆」;只有撤回時照舊', () => {
  const r = [{ retractedAt: '2026-11-03T00:00:00Z' }, { retractedAt: '2026-11-04T00:00:00Z' }];
  const both = textContent(card({ confirmationSources: [CONFIRMED], confirmationRetractions: r }));
  assert.ok(both.includes('另有 2 筆確認已撤回(2026-11-03、2026-11-04)'), both);
  const only = textContent(card({ confirmationRetractions: r }));
  assert.ok(only.includes('確認已撤回(2026-11-03、2026-11-04)') && !only.includes('另有'));
  const junk = textContent(card({ confirmationSources: ['x'], confirmationRetractions: r }));
  assert.ok(!junk.includes('另有'), '沒有畫出任何確認證據時不算並存');
  const d = JSON.parse(JSON.stringify(FIX));
  Object.assign(d.items.find((i) => i.id === 'p1a'), { confirmationSources: [CONFIRMED], confirmationRetractions: r.slice(0, 1) });
  assert.ok(textContent(app.renderShell('p1', d, DUTY, 'en')).includes('1 other confirmation(s) retracted (2026-11-03)'));
});

test('renderCard:確認證據只畫 §10.4 白名單欄位,混入的私有欄位不出現(AC-G08,第 30 張 S3)', () => {
  const leak = { note: 'PRIVNOTE', retracted_reason: 'PRIVREASON', match: { company: 'PRIVMATCH' }, evidence_urls: ['https://PRIVRAW.example/'],
    confirmed_by: 'PRIVRAWBY', evidence_type: 'PRIVRAWTYPE', reason: 'PRIVREASON2', contact: 'PRIVCONTACT' };
  const html = card({ confirmationSources: [{ ...CONFIRMED, ...leak }],
    confirmationRetractions: [{ status: 'retracted', retractedAt: '2026-11-03T00:00:00Z', ...leak }] });
  assert.ok(textContent(html).includes('獨立確認:主管機關'), '前提:確認證據確實畫出');
  for (const v of ['PRIVNOTE', 'PRIVREASON', 'PRIVMATCH', 'PRIVRAW', 'PRIVCONTACT']) assert.ok(!html.includes(v), v);
});

test('renderCard:KEV 卡片保留資產、勒索使用(Unknown 不等於未使用,AC-R02)、修補期限與要求行動', () => {
  const kev = { tags: ['kev', 'vuln'], assets: 'Acme Widget', kevRansom: false, kevDueDate: '2026-11-20', kevRequiredAction: '依原廠指示修補' };
  const text = textContent(card(kev));
  for (const s of ['Acme Widget', '勒索使用:未知', '2026-11-20', '依原廠指示修補']) assert.ok(text.includes(s), s);
  assert.ok(textContent(card({ ...kev, kevRansom: true })).includes('勒索使用:已知被勒索使用'));
  assert.ok(!textContent(card()).includes('勒索使用'), '非 KEV 卡不顯示 KEV 欄位');
  const bare = textContent(card({ tags: ['kev'] }));
  assert.ok(bare.includes('資產 —') && bare.includes('要求行動:—'), '缺值顯示 —');
  assert.ok(textContent(card({ tags: ['kev'], assets: '', kevRequiredAction: '' })).includes('資產 —'), '空字串也算缺值');
});

// M4 第 12 張縫 6:卡片的弱點行(D6、D7;F-7 的 EPSS probability + score_date + 模型版本)
const vulnLine = (html) => (html.match(/<p class="meta vuln">([\s\S]*?)<\/p>/) || [])[1];
const VULN = { cve: 'CVE-2024-10441', cvss: 9.8, epss: 0.0309, epssMeta: { scoreDate: '2026-12-02', modelVersion: '未取得', source: 'FIRST EPSS API' } };

test('renderCard:有 CVE、CVSS、EPSS 時多一行弱點資料,EPSS 附評分日期與模型版本;英文的「未取得」顯示 unavailable', () => {
  assert.equal(vulnLine(card(VULN)), 'CVE-2024-10441 · CVSS 9.8 · EPSS 3.1%(評分日期 2026-12-02 · 模型 未取得)');
  assert.equal(vulnLine(app.renderCard(cardItem(VULN), 'en')), 'CVE-2024-10441 · CVSS 9.8 · EPSS 3.1% (score date 2026-12-02 · model unavailable)');
  const v3 = { ...VULN, epssMeta: { ...VULN.epssMeta, modelVersion: 'v2025.03.14' } };
  assert.equal(vulnLine(app.renderCard(cardItem(v3), 'en')), 'CVE-2024-10441 · CVSS 9.8 · EPSS 3.1% (score date 2026-12-02 · model v2025.03.14)');
  assert.equal(vulnLine(card(v3)), 'CVE-2024-10441 · CVSS 9.8 · EPSS 3.1%(評分日期 2026-12-02 · 模型 v2025.03.14)');
  const html = card(VULN);
  assert.ok(html.indexOf('class="summary"') < html.indexOf('class="meta vuln"'), '在摘要之後');
  assert.equal(vulnLine(card()), undefined, '都沒有時整行不出現');
});

test('renderCard:沒取到 EPSS 時不顯示 EPSS 段,不寫成 0;EPSS 0 照樣顯示 0.00%(D6、D12)', () => {
  const { epss, ...noEpss } = VULN;
  assert.equal(vulnLine(card(noEpss)), 'CVE-2024-10441 · CVSS 9.8');
  for (const bad of [null, '', '0.03', NaN, Infinity, -0.01, 1.01, [0.03], { v: 0.03 }]) {
    assert.equal(vulnLine(card({ ...VULN, epss: bad })), 'CVE-2024-10441 · CVSS 9.8', String(bad));
  }
  assert.equal(vulnLine(card({ ...VULN, epss: 0 })), 'CVE-2024-10441 · CVSS 9.8 · EPSS 0.00%(評分日期 2026-12-02 · 模型 未取得)');
  assert.equal(vulnLine(card({ ...VULN, epss: 1 })), 'CVE-2024-10441 · CVSS 9.8 · EPSS 100.0%(評分日期 2026-12-02 · 模型 未取得)');
  assert.equal(vulnLine(card({ epss: 0.00049, epssMeta: VULN.epssMeta })), 'EPSS 0.05%(評分日期 2026-12-02 · 模型 未取得)', '只有 EPSS');
});

test('renderCard:EPSS 百分比 ≥1% 一位小數、<1% 兩位小數、>0 而 <0.01% 顯示 <0.01%、0 顯示 0.00%(D12)', () => {
  const shown = (epss) => textContent(vulnLine(card({ epss, epssMeta: VULN.epssMeta }))).split('%')[0] + '%';
  for (const [epss, want] of [[0.0309, 'EPSS 3.1%'], [0.01, 'EPSS 1.0%'], [1, 'EPSS 100.0%'], [0.0099, 'EPSS 0.99%'], [0.0025, 'EPSS 0.25%'],
    [0.0001, 'EPSS 0.01%'], [0.00009, 'EPSS <0.01%'], [0.000001, 'EPSS <0.01%'], [0, 'EPSS 0.00%']]) {
    assert.equal(shown(epss), want, String(epss));
  }
  const tiny = app.renderCard(cardItem({ epss: 0.00004, epssMeta: VULN.epssMeta }), 'en');
  assert.equal(vulnLine(tiny), 'EPSS &lt;0.01% (score date 2026-12-02 · model unavailable)', '小於號已跳脫');
  assertSafeHtml(tiny, CARD_OPTS);
});

test('renderCard:有 EPSS 沒有評分資訊時標「未取得評分資訊」;評分資訊缺欄位時顯示 —(D6)', () => {
  for (const meta of [undefined, null, 'x', ['2026-12-02']]) {
    assert.equal(vulnLine(card({ epss: 0.0309, epssMeta: meta })), 'EPSS 3.1%(未取得評分資訊)', String(meta));
    assert.equal(vulnLine(app.renderCard(cardItem({ epss: 0.0309, epssMeta: meta }), 'en')), 'EPSS 3.1% (scoring details unavailable)');
  }
  assert.equal(vulnLine(card({ epss: 0.0309, epssMeta: {} })), 'EPSS 3.1%(評分日期 — · 模型 —)');
  assert.equal(vulnLine(card({ epss: 0.0309, epssMeta: { scoreDate: '', modelVersion: 7 } })), 'EPSS 3.1%(評分日期 — · 模型 7)');
});

test('renderCard:CVSS 只認 0～10 的數字、顯示一位小數;CVE 只認非空字串(D6)', () => {
  assert.equal(vulnLine(card({ cve: 'CVE-2024-3400' })), 'CVE-2024-3400');
  assert.equal(vulnLine(card({ cvss: 10 })), 'CVSS 10.0');
  assert.equal(vulnLine(card({ cvss: 0 })), 'CVSS 0.0');
  for (const bad of [null, '', '9.8', NaN, -0.1, 10.1, Infinity, [9.8]]) assert.equal(vulnLine(card({ cve: 'CVE-1', cvss: bad })), 'CVE-1', String(bad));
  for (const bad of [null, '', ['CVE-2024-3400'], 7, { id: 'CVE-1' }]) assert.equal(vulnLine(card({ cve: bad, cvss: 9.8 })), 'CVSS 9.8', JSON.stringify(bad));
});

const CARD_FIELDS = ['id', 'title', 'summary', 'url', 'priority', 'priorityRule', 'admiralty', 'action', 'owner', 'sla', 'assets', 'kevRequiredAction',
  'cve'];                                                                                    // cve:M4 第 12 張弱點行

test('renderCard:每個惡意字串放進每個欄位,輸出都安全(AC-F01)', () => {
  for (const h of hostile) {
    for (const f of CARD_FIELDS) {
      const html = card({ tags: ['kev'], [f]: h.value });
      assert.deepEqual(findProblems(html, CARD_OPTS), [], `${f} ${JSON.stringify(h.value)}`);
    }
    for (const html of [
      card({ sources: [{ name: h.value, url: h.value }] }),
      card({ admiraltyBasis: { rel: h.value, relZh: h.value, cred: h.value, credZh: h.value } }),
      card({ epss: 0.5, epssMeta: { scoreDate: h.value, modelVersion: h.value } }),                 // M4 第 12 張弱點行
      card({ confirmationRetractions: [{ retractedAt: h.value }] }),
      ...['type', 'confirmedAt', 'confirmedBy'].map((k) => card({ confirmationSources: [{ ...CONFIRMED, [k]: h.value }] })),
      card({ confirmationSources: [{ ...CONFIRMED, urls: [h.value] }] }),
      card({ isNew: h.value, transitionStatus: h.value, transition: { fromPriority: h.value, toPriority: h.value,
        fromConfidence: h.value, toConfidence: h.value, changedAt: h.value } }),
      ...['ESCALATED', 'DE-ESCALATED'].map((st) => card({ isNew: true, transitionStatus: st, transition: { fromPriority: h.value,
        toPriority: 'P1', fromConfidence: h.value, toConfidence: h.value, changedAt: h.value } })),
    ]) assert.deepEqual(findProblems(html, CARD_OPTS), [], JSON.stringify(h.value));
  }
});

test('renderCard:未跳脫的版本會讓同一組斷言失敗(測試有牙齒)', () => {
  const bad = hostile.find((h) => /<script/i.test(h.value)).value;
  assert.notDeepEqual(findProblems(UNSAFE.renderCard(cardItem({ title: bad })), CARD_OPTS), []);
  assert.notDeepEqual(findProblems(UNSAFE.renderCard(cardItem({ url: 'javascript:alert(1)' })), CARD_OPTS), []);
});

// ── S6 分頁內容 ────────────────────────────────────────────────────────────
const FIX = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'latest.fixture.json'), 'utf8'));
const VIEW_OPTS = { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target', 'src', 'alt', 'width', 'height', 'loading', 'decoding', 'type', 'tabindex',
  'placeholder', 'maxlength', 'autocomplete'] };   // 後三個只給封存搜尋框(M2 第 21 張),值都是固定的;value 不放寬
const ERR_OPTS = { ...VIEW_OPTS, allowedAttrs: [...VIEW_OPTS.allowedAttrs, 'role'] };   // 只有錯誤橫幅用 role=alert
const DUTY = { duty: app.ANALYSTS[0], deputy: app.ANALYSTS[1] };
const view = (v, data) => app.renderView(v, data === undefined ? FIX : data, DUTY);
const cardIds = (html) => [...html.matchAll(/<article class="card [^"]*" data-id="([^"]*)">/g)].map((m) => m[1]);

test('renderView:每個分頁以固定資料繪製都安全、不空殼(AC-F02)', () => {
  for (const v of app.VIEWS.map((x) => x.id)) {
    const html = view(v);
    assertSafeHtml(html, VIEW_OPTS);
    assert.ok(textContent(html).trim().length > 50, v);
  }
});

test('renderView overview:hero 用主值班圖,副值班 avatar 為裝飾', () => {
  const html = view('overview');
  assert.ok(html.includes('<img class="hero-art" src="assets/sindy-hero.webp" alt="SINDY" width="360" height="588" decoding="async">'));
  assert.ok(html.includes('<img src="assets/neon-avatar.webp" alt="" width="200" height="200" loading="lazy" decoding="async">'));
  const text = textContent(html);
  for (const s of ['AI SOC ANALYST · SINDY', '副值班 NEON']) assert.ok(text.includes(s), s);
  // hero 標題用口號,不重複頁首的站名
  assert.ok(html.includes('<h2>敵先我知，敵動我防</h2>'));
  assert.equal((text.match(/臺灣資安威脅情資/g) || []).length, 0, 'renderView 本身不含站名(站名在外框頁首)');
});

test('renderView overview:營運概況磚', () => {
  const text = textContent(view('overview'));
  for (const s of ['P0 2', 'P1 5', 'P3 1', '已證實 2', '可能 4', '未核實 2', '本輪新增 3', '正常 2', '資料逾期 1', '失敗 1', '未設定 1']) assert.ok(text.includes(s), s);
  const mix = textContent(view('overview', { health: ['ok', 'unconfigured', 'unconfigured', 'derived', 'error', 'error', 'error', null]
    .map((status) => (status ? { key: status, status } : null)) }));
  for (const s of ['正常 1', '失敗 3', '未設定 2']) assert.ok(mix.includes(s), s);
  // 計數缺漏顯示 —,不把「沒有資料」說成 0;來源健康表存在時 0 是真的 0(AC-F02)
  const empty = textContent(view('overview', { items: [], health: [] }));
  for (const s of ['P0 —', '已證實 —', '本輪新增 —', '正常 0']) assert.ok(empty.includes(s), s);
  assert.ok(textContent(view('overview', {})).includes('正常 —'));
  assert.ok(textContent(view('overview')).includes('P2 0'), '資料寫明 0 時顯示 0');
});

// KPI 磚(§6.8、§5.8;M2 第 07 張 S10):群組名稱讀 watchlistMeta,不寫死
const KPI_DATA = { kpiWindowDays: 30, kpis: { ransomLeak: 2, unverified: 1, grpA: 4, grpB: 0 },
  watchlistMeta: [{ id: 'a', kpiKey: 'grpA', zh: '測試群組甲', en: 'Test group A' }, { id: 'b', kpiKey: 'grpB', zh: '測試群組乙', en: 'Test group B' }] };

test('renderView overview:KPI 磚有勒索外洩、未核實宣稱與名單各群組,群組名稱取自 watchlistMeta', () => {
  const html = app.renderView('overview', KPI_DATA, DUTY);
  assertSafeHtml(html, VIEW_OPTS);
  const text = textContent(html);
  for (const s of ['近 30 天事件', '勒索/外洩 2', '未核實宣稱 1', '測試群組甲 4', '測試群組乙 0']) assert.ok(text.includes(s), s);
  const en = textContent(app.renderView('overview', KPI_DATA, DUTY, 'en'));
  for (const s of ['Incidents, last 30 days', 'Ransomware / leak 2', 'Unverified claims 1', 'Test group A 4', 'Test group B 0']) {
    assert.ok(en.includes(s), s);
  }
  const real = textContent(view('overview'));                               // 固定資料用實際的 watchlistMeta
  for (const s of ['電子五哥 1', '半導體(臺灣上市櫃) 0', '電子製造(臺灣上市櫃) 1']) assert.ok(real.includes(s), s);
});

// AC-W01、F-15(§5.8;M2 第 09 張):名單只有 bank 一個群組時,每個分頁、中英文都只出現名單給的群組名稱。
// 預設群組與子產業名稱取自 collector/watchlist.json(獨立來源),固定資料裡唯一帶這些名稱的 watchlistMeta 換成 bank。
const DEFAULT_GROUP_NAMES = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'collector', 'watchlist.json'), 'utf8'))
  .groups.flatMap((g) => [g.zh, g.en, ...(g.subsectors || []).flatMap((x) => [x.zh, x.en])]);
const BANK_DATA = { ...FIX, kpis: { ransomLeak: 1, unverified: 0, bank: 3 },
  trend: { days: FIX.trend.days, series: { ransomLeak: FIX.trend.days.map(() => 0), unverified: FIX.trend.days.map(() => 0),
    bank: FIX.trend.days.map((_, n) => (n === 0 ? 3 : 0)) } },
  watchlistMeta: [{ id: 'bank', kpiKey: 'bank', zh: '銀行業', en: 'Banking', subsectors: [{ id: 'retail', zh: '零售銀行', en: 'Retail banking' }], companies: 1 }] };

test('AC-W01:只有 bank 群組時 KPI 磚的群組標籤取自名單,各分頁、中英文都沒有預設群組字樣', () => {
  assert.ok(DEFAULT_GROUP_NAMES.includes('電子五哥'), '前提:讀到預設名單');
  for (const lang of ['zh', 'en']) {
    const overview = textContent(app.renderView('overview', BANK_DATA, DUTY, lang));
    assert.ok(overview.includes(lang === 'zh' ? '銀行業 3' : 'Banking 3'), lang);
    for (const v of app.VIEWS.map((x) => x.id)) {
      const text = textContent(app.renderView(v, BANK_DATA, DUTY, lang));
      for (const name of DEFAULT_GROUP_NAMES) assert.ok(!text.includes(name), `${lang} ${v}:${name}`);
    }
  }
});

// KPI 走勢(§5.3、§6.8、AC-K07;M2 第 08 張決議 W1):每塊 KPI 磚附 30 根迷你長條,高度類別對應當天件數
const TREND_DAYS = Array.from({ length: 30 }, (_, n) => {
  const d = new Date(Date.UTC(2026, 9, 21 + n));
  return d.toISOString().slice(0, 10);
});                                                                   // 2026-10-21 … 2026-11-19
const zeros = () => Array(30).fill(0);
const withTrend = (over) => {
  const series = { ransomLeak: zeros(), unverified: zeros(), grpA: zeros(), grpB: zeros() };
  series.ransomLeak[15] = 2; series.unverified[29] = 1; series.grpA[0] = 7;          // 11-05:2 件;11-19:1 件;10-21:7 件
  return { ...KPI_DATA, trend: { days: TREND_DAYS, series }, ...over };
};
const tileOf = (html, label) => {
  const at = html.indexOf('<span>' + label + '</span>');
  return html.slice(html.lastIndexOf('<li', at), html.indexOf('</li>', at));
};

test('renderView overview:每塊 KPI 磚附 30 天迷你長條,高度依件數,提示寫日期與件數', () => {
  const html = app.renderView('overview', withTrend(), DUTY);
  assertSafeHtml(html, VIEW_OPTS);
  const ransom = tileOf(html, '勒索/外洩');
  assert.equal((ransom.match(/class="bar h\d"/g) || []).length, 30);
  assert.ok(ransom.includes('<span class="bar h2" title="2026-11-05 · 2 件"></span>'), ransom);
  assert.ok(ransom.includes('<span class="bar h0" title="2026-11-04 · 0 件"></span>'));
  assert.ok(tileOf(html, '測試群組甲').includes('<span class="bar h5" title="2026-10-21 · 7 件"></span>'), '超過 5 件封頂在 h5,提示仍寫實數');
  const en = app.renderView('overview', withTrend(), DUTY, 'en');
  assert.ok(tileOf(en, 'Ransomware / leak').includes('title="2026-11-05 · 2 incidents"'));
  assert.ok(tileOf(en, 'Unverified claims').includes('title="2026-11-19 · 1 incident"'));
});

test('renderView overview:走勢另附可展開的表格,欄位是有畫出走勢的 KPI,一天一列', () => {
  const html = app.renderView('overview', withTrend(), DUTY);
  const table = html.slice(html.indexOf('<details class="trend-table">'), html.indexOf('</details>') + 10);
  assert.ok(table.startsWith('<details class="trend-table"><summary>以表格檢視</summary><table>'), table.slice(0, 120));
  assert.ok(table.includes('<thead><tr><th>日期</th><th>勒索/外洩</th><th>未核實宣稱</th><th>測試群組甲</th><th>測試群組乙</th></tr></thead>'));
  assert.equal((table.match(/<tr><td>/g) || []).length, 30);
  assert.ok(table.includes('<tr><td>2026-11-05</td><td>2</td><td>0</td><td>0</td><td>0</td></tr>'));
  const series = withTrend().trend.series;
  const partial = app.renderView('overview', withTrend({ trend: { days: TREND_DAYS, series: { ...series, grpB: 'x' } } }), DUTY);
  const head = partial.slice(partial.indexOf('<thead>'), partial.indexOf('</thead>'));
  assert.ok(head.includes('<th>測試群組甲</th>'), '前提:找得到表頭');
  assert.ok(!head.includes('測試群組乙'), '沒畫走勢的 KPI 不進表格');
  assert.ok(!app.renderView('overview', KPI_DATA, DUTY).includes('trend-table'), '沒有走勢時不留表格');
  assert.ok(app.renderView('overview', withTrend(), DUTY, 'en').includes('<summary>View as table</summary>'));
});

test('renderView overview:走勢缺漏時顯示空狀態;單一序列形狀不對時只有那塊磚不畫', () => {
  const emptyLists = { ransomLeak: [], unverified: [], grpA: [], grpB: [] };
  for (const trend of [undefined, null, 'x', {}, { days: [], series: {} }, { days: [], series: emptyLists }, { days: 'x', series: {} },
    { days: TREND_DAYS.map(() => 'yesterday'), series: withTrend().trend.series }]) {
    const html = app.renderView('overview', { ...KPI_DATA, trend }, DUTY);
    assertSafeHtml(html, VIEW_OPTS);
    assert.ok(!html.includes('class="spark"'), JSON.stringify(trend));
    assert.ok(textContent(html).includes('尚無走勢資料'), JSON.stringify(trend));
  }
  const series = withTrend().trend.series;
  for (const bad of [undefined, 'x', zeros().slice(1), [...zeros().slice(1), -1], [...zeros().slice(1), 1.5], [...zeros().slice(1), '1'],
    [...zeros().slice(1), true]]) {
    const html = app.renderView('overview', withTrend({ trend: { days: TREND_DAYS, series: { ...series, grpA: bad } } }), DUTY);
    assert.ok(!tileOf(html, '測試群組甲').includes('class="spark"'), JSON.stringify(bad));
    assert.ok(tileOf(html, '勒索/外洩').includes('class="spark"'), '其他磚照畫');
    assert.ok(!textContent(html).includes('尚無走勢資料'));
  }
  const en = textContent(app.renderView('overview', KPI_DATA, DUTY, 'en'));
  assert.ok(en.includes('No trend data yet'));
});

test('renderView overview:KPI 資料缺漏或異常時顯示 —,不信任原型鏈上的鍵', () => {
  const kpiText = (d) => {
    const html = app.renderView('overview', d, DUTY);
    assertSafeHtml(html, VIEW_OPTS);
    const start = html.indexOf('<section class="kpis">'), end = html.indexOf('</section>', start);
    assert.ok(start >= 0 && end > start, '前提:找得到 KPI 區塊');
    return textContent(html.slice(start, end));
  };
  const bare = kpiText({});
  for (const s of ['近期事件', '勒索/外洩 —', '未核實宣稱 —']) assert.ok(bare.includes(s), s);
  assert.equal((app.renderView('overview', {}, DUTY).match(/class="tile kpi"/g) || []).length, 2, '沒有名單時只有兩塊固定磚');
  const odd = kpiText({ kpis: { ransomLeak: '3', grpA: 1 }, kpiWindowDays: '30',
    watchlistMeta: [{ kpiKey: 'constructor', zh: '原型' }, { kpiKey: 5, zh: '數字鍵' }, null, 'x', { kpiKey: 'grpA', en: 'Only English' }] });
  for (const s of ['近期事件', '勒索/外洩 —', '原型 —', 'Only English 1']) assert.ok(odd.includes(s), s);
  assert.ok(!odd.includes('數字鍵'), 'kpiKey 不是字串的群組不畫');
  assert.ok(kpiText({ kpis: { grpC: 7 }, watchlistMeta: [{ kpiKey: 'grpC' }] }).includes('grpC 7'), '沒有名稱時退回 kpiKey');
  const shapeless = app.renderView('overview', { kpis: [], watchlistMeta: {} }, DUTY);
  assert.equal((shapeless.match(/<li class="tile kpi"><span>[^<]*<\/span> <strong>—<\/strong><\/li>/g) || []).length, 2,
    'kpis、watchlistMeta 形狀錯誤時只有兩塊固定磚,都顯示 —');
});

test('renderView overview:最新高風險取排序後前 5 筆,並連到 #p1', () => {
  const html = view('overview');
  assert.deepEqual(cardIds(html), ['fire0', 'pend0', 'p1new', 'p1a', 'p1b']);
  assert.match(html, /<a class="more" href="#p1">看全部 7 筆<\/a>/);
  const none = view('overview', { items: [FIX.items[7]] });
  assert.deepEqual(cardIds(none), []);
  assert.ok(textContent(none).includes('目前沒有 P0 或 P1 情資'));
  assert.ok(!none.includes('class="more"'));
});

test('renderView p1:P0、P1 分區,各自排序;沒有 P0 時顯示空狀態;列表上方有免責提示', () => {
  const html = view('p1');
  assert.deepEqual(cardIds(html), ['fire0', 'pend0', 'p1new', 'p1a', 'p1b', 'retr1', 'p1old']);
  const text = textContent(html);
  assert.ok(text.includes('P0(2)') && text.includes('P1(5)'));
  assert.ok(text.includes('leak site 宣稱不代表事實'));
  const noP0 = textContent(view('p1', { items: FIX.items.filter((i) => i.priority !== 'P0') }));
  assert.ok(noP0.includes('目前沒有 P0 情資'));
  assert.ok(textContent(view('p1', { items: [] })).includes('目前沒有 P1 情資'));
});

test('renderView sources:健康表如實顯示各狀態、截斷、過期與衍生列', () => {
  const html = view('sources');
  const text = textContent(html);
  for (const s of ['來源 ok_src', '正常', '失敗', 'AllUrlsFailed: 連線失敗', '未設定', '尚未實作介接(M4)', '衍生',
    '截斷 300 筆', '已 4 天無新資料', 'mystery', '2026-11-14']) assert.ok(text.includes(s), s);
  for (const [cls, n] of [['ok', 2], ['stale', 1], ['err', 1], ['unc', 1], ['der', 1], ['unk', 1]]) {
    assert.equal((html.match(new RegExp(`class="status ${cls}"`, 'g')) || []).length, n, cls);
  }
  assert.ok(text.includes('Admiralty'));
  // 沒有截斷、沒有過期的列不出現這兩種標示
  const plain = textContent(view('sources', { health: [{ key: 'k', status: 'ok', truncated: null, staleDays: null }] }));
  assert.ok(!plain.includes('截斷') && !plain.includes('天無新資料'));
  const zero = textContent(view('sources', { health: [{ key: 'k', status: 'ok', truncated: 0, staleDays: 0 }] }));
  assert.ok(!zero.includes('截斷') && !zero.includes('天無新資料'));
  const blank = view('sources', { health: [{ key: 'k', status: 'ok', tier: null, items: 0 }] });
  assert.ok(blank.includes('<td>k</td><td>—</td><td class="status ok">正常</td><td>0</td><td>—</td><td>—</td><td>—</td><td>—</td>'), '缺值顯示 —,0 照樣顯示');
  const empty = textContent(view('sources', { health: [] }));
  assert.ok(empty.includes('本輪沒有來源健康資料'));
});

test('renderView:未知分頁當總覽;資料形狀異常不丟例外', () => {
  assert.equal(app.renderView('nope', FIX, DUTY), view('overview'));
  for (const d of [null, {}, { items: 'x', health: 5, prioCounts: 'x', confCounts: null, newCounts: [] }]) {
    for (const v of ['overview', 'p1', 'sources']) assertSafeHtml(app.renderView(v, d, DUTY), VIEW_OPTS);
  }
});

test('renderView:已提交的 docs/data/latest.json 三個分頁都能繪製且安全', () => {
  const live = JSON.parse(fs.readFileSync(path.join(ROOT, 'docs', 'data', 'latest.json'), 'utf8'));
  for (const v of ['overview', 'p1', 'sources']) assertSafeHtml(app.renderView(v, live, DUTY), VIEW_OPTS);
});

test('renderView:未跳脫的版本會讓同一組斷言失敗', () => {
  const bad = hostile.find((h) => /<script/i.test(h.value)).value;
  const d = { ...FIX, health: [{ ...FIX.health[0], name_zh: bad }] };
  assert.notDeepEqual(findProblems(UNSAFE.renderView('sources', d, DUTY), VIEW_OPTS), []);
});

// ── S7 外框:側欄、手機頁首、頁首資料時間、頁尾免責聲明 ────────────────────────
const shell = (v, data) => app.renderShell(v, data === undefined ? FIX : data, DUTY);

test('renderShell:安全;側欄三個分頁連結,目前分頁有 aria-current', () => {
  const html = shell('p1');
  assertSafeHtml(html, VIEW_OPTS);
  const links = [...html.matchAll(/<a class="nav-item( active)?" href="#([a-z0-9]+)"/g)].map((m) => [m[2], !!m[1]]);
  assert.deepEqual(links, [['overview', false], ['p1', true], ['tw', false], ['ot', false], ['dark', false], ['msft', false], ['sector', false],
    ['archive', false], ['sources', false]]);
  assert.equal((html.match(/aria-current="page"/g) || []).length, 1);
  assert.match(html, /href="#p1" aria-current="page"/);
});

test('renderShell:P0/P1 徽章顯示 P0+P1 筆數,0 筆時不顯示', () => {
  const p1link = shell('overview').match(/<a class="nav-item" href="#p1"[^>]*>[\s\S]*?<\/a>/)[0];
  assert.match(p1link, /aria-label="P0\/P1 情資,7 筆"/, '完整可及名稱含筆數(AC-F12)');
  assert.ok(p1link.includes('<span class="nav-badge" aria-hidden="true">7</span>'));
  assert.ok(!shell('overview', { items: [FIX.items[7]] }).includes('nav-badge'));
  assert.equal((shell('sources').match(/class="nav-badge"/g) || []).length, 1, '只有 P0/P1 分頁有徽章');
});

test('renderShell:側欄 bust 與手機頁首 avatar 用主值班;頁首有分頁名稱', () => {
  const html = shell('sources');
  assert.ok(html.includes('<img class="side-bust" src="assets/sindy-bust.webp" alt="SINDY" width="420" height="369" loading="lazy" decoding="async">'));
  assert.ok(html.includes('<header class="mobile-head"><img src="assets/sindy-avatar.webp" alt="SINDY" width="200" height="200" decoding="async">'));
  assert.ok(textContent(html.match(/<header class="mobile-head">[\s\S]*?<\/header>/)[0]).includes('來源健康'));
});

test('renderShell:頁首顯示資料時間與規則版本;頁尾常駐免責聲明(F-14)', () => {
  for (const v of ['overview', 'p1', 'sources']) {
    const html = shell(v);
    const text = textContent(html);
    assert.ok(text.includes('資料時間 2026-11-14 10:23(臺北)'), v);
    assert.ok(text.includes('規則版本 2026-11-14'), v);
    assert.match(html, /<footer class="disclaimer"><p>免責聲明:leak site 宣稱不代表事實,未核實情資不應直接觸發處置動作。<\/p><\/footer>/);
  }
});

test('renderShell:未知分頁當總覽', () => {
  for (const v of ['nope', '', undefined, 'constructor']) {
    const html = app.renderShell(v, FIX, DUTY);
    assert.match(html, /href="#overview" aria-current="page"/, String(v));
    assert.ok(html.includes('<main id="view" tabindex="-1">' + app.renderView('overview', FIX, DUTY) + '</main>'));
  }
});

test('renderShell:主內容放在 <main id="view">,內容即 renderView 的結果', () => {
  for (const v of ['overview', 'p1', 'sources']) {
    assert.ok(shell(v).includes('<main id="view" tabindex="-1">' + app.renderView(v, FIX, DUTY) + '</main>'), v);
  }
});

test('renderShell:資料形狀異常不丟例外;未跳脫的版本會失敗', () => {
  for (const d of [null, {}, { items: 'x', generatedAt: 5 }]) assertSafeHtml(app.renderShell('p1', d, DUTY), VIEW_OPTS);
  const bad = hostile.find((h) => /<script/i.test(h.value)).value;
  assert.notDeepEqual(findProblems(UNSAFE.renderShell('overview', { ...FIX, rulesVersion: bad }, DUTY), VIEW_OPTS), []);
});

// ── S8 載入流程:hash 路由、重試、圖片失敗隱藏、輪值 ──────────────────────────
function fakeImg({ complete = false, naturalWidth = 0 } = {}) {
  const ls = {};
  return { complete, naturalWidth, hidden: false, ls, addEventListener: (t, f) => { ls[t] = f; } };
}
const RUN_STATUS_URL = 'data/run-status.json';
function fakeWin(fetchImpl, { hash = '', storage, imgs = () => [], localStorageThrows = false } = {}) {
  const winLs = {};
  const retry = { ls: {}, addEventListener(t, f) { this.ls[t] = f; } };
  const el = { innerHTML: '', querySelectorAll: (sel) => (sel === 'img' ? imgs() : []), querySelector: (sel) => (sel === '.retry' ? retry : null) };
  const win = {
    el, retry, winLs, fetches: 0, scrolled: 0,
    location: { hash },
    document: { getElementById: (id) => (id === 'app' ? el : null) },
    // fetches 只數主資料與封存的請求;run-status(M3 第 07 張,載入成功後另抓)在這個假環境裡一律 404,另有專屬測試
    fetch: (...a) => { if (a[0] === RUN_STATUS_URL) return Promise.reject(new Error('404')); win.fetches += 1; win.lastFetch = a; return fetchImpl(...a); },
    addEventListener: (t, f) => { winLs[t] = f; },
    scrollTo: () => { win.scrolled += 1; },
  };
  Object.defineProperty(win, 'localStorage', { get() { if (localStorageThrows) throw new Error('SecurityError'); return storage; } });
  return win;
}
const ok = (d) => () => Promise.resolve({ ok: true, json: () => Promise.resolve(d) });
const tick = () => new Promise((r) => setImmediate(r));
const bustOf = (html) => (html.match(/assets\/([a-z]+)-bust\.webp/) || [])[1];

test('start:成功時依 hash 繪製外框,只請求站內 data/latest.json', async () => {
  const win = fakeWin(ok(FIX), { hash: '#sources', storage: memStorage() });
  app.start(win);
  await tick();
  assert.deepEqual(win.lastFetch, ['data/latest.json', { cache: 'no-cache' }]);
  assert.match(win.el.innerHTML, /href="#sources" aria-current="page"/);
  assert.ok(win.el.innerHTML.includes(app.renderView('sources', FIX, DUTY)));
});

test('start:hashchange 只重繪、不重抓資料、不換值班,並捲回頂端', async () => {
  const win = fakeWin(ok(FIX), { storage: memStorage() });
  app.start(win);
  await tick();
  const duty = bustOf(win.el.innerHTML);
  assert.match(win.el.innerHTML, /href="#overview" aria-current="page"/);
  win.location.hash = '#p1';
  win.winLs.hashchange();
  assert.match(win.el.innerHTML, /href="#p1" aria-current="page"/);
  assert.equal(win.fetches, 1);
  assert.equal(bustOf(win.el.innerHTML), duty);
  assert.equal(win.scrolled, 1);
});

test('start:連續兩次載入主值班不同(AC-F13);localStorage 存取拋例外仍正常(AC-F07)', async () => {
  const s = memStorage();
  const a = fakeWin(ok(FIX), { storage: s });
  const b = fakeWin(ok(FIX), { storage: s });
  app.start(a); app.start(b);
  await tick();
  assert.ok(bustOf(a.el.innerHTML) && bustOf(b.el.innerHTML));
  assert.notEqual(bustOf(a.el.innerHTML), bustOf(b.el.innerHTML));
  const t = fakeWin(ok(FIX), { localStorageThrows: true });
  app.start(t);
  await tick();
  assert.ok(bustOf(t.el.innerHTML));
});

test('start:吉祥物圖片載入失敗時隱藏(含已失敗的快取圖),資料照常顯示(AC-F13)', async () => {
  const live = fakeImg();
  const already = fakeImg({ complete: true, naturalWidth: 0 });
  const fine = fakeImg({ complete: true, naturalWidth: 420 });
  const win = fakeWin(ok(FIX), { storage: memStorage(), imgs: () => [live, already, fine] });
  app.start(win);
  await tick();
  assert.equal(already.hidden, true);
  assert.equal(fine.hidden, false);
  assert.equal(live.hidden, false);
  live.ls.error();
  assert.equal(live.hidden, true);
  assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
});

const MSG = '無法載入資料,請稍後重試。';
const isError = (html) => html.includes('<div class="error-banner" role="alert">') && html.includes('<main id="view" tabindex="-1"><p class="empty">資料載入失敗</p></main>');

test('start:載入失敗保留外框,頁首顯示錯誤與重試鍵;切分頁仍可用;重試成功後正常繪製(AC-F03)', async () => {
  const bad = [
    () => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) }),
    () => Promise.reject(new Error('<script>alert(1)</script>')),
    () => Promise.resolve({ ok: true, json: () => Promise.reject(new SyntaxError('bad')) }),
  ];
  for (const impl of bad) {
    let first = true;
    const win = fakeWin((...a) => (first ? (first = false, impl(...a)) : ok(FIX)()), { hash: '#p1', storage: memStorage() });
    app.start(win);
    await tick();
    assert.ok(isError(win.el.innerHTML));
    assert.match(win.el.innerHTML, /href="#p1" aria-current="page"/);
    assert.ok(!win.el.innerHTML.includes('script'), '例外訊息不進 DOM');
    win.location.hash = '#sources';
    win.winLs.hashchange();                                      // 沒有資料時切分頁:仍是錯誤畫面,不繪製空殼
    assert.ok(isError(win.el.innerHTML));
    assert.match(win.el.innerHTML, /href="#sources" aria-current="page"/);
    assert.equal(win.fetches, 1);
    win.retry.ls.click();                                        // 重繪後的重試鍵仍然有綁定
    await tick();
    assert.equal(win.fetches, 2);
    assert.ok(!isError(win.el.innerHTML));
    assert.match(win.el.innerHTML, /href="#sources" aria-current="page"/);
    assert.ok(win.el.innerHTML.includes('data-id="fire0"') || win.el.innerHTML.includes('來源健康'));
  }
});

test('renderError:保留外框與頁尾免責聲明;頁首有 role=alert 橫幅與重試鍵;訊息經跳脫;不顯示需要資料的區塊', () => {
  const html = app.renderError('<script>alert(1)</script>', 'p1', DUTY);
  assertSafeHtml(html, ERR_OPTS);
  assert.ok(isError(html));
  assert.ok(html.startsWith('<div class="layout">'));
  assert.match(html, /href="#p1" aria-current="page"/);
  assert.ok(html.includes('<button type="button" class="retry">重試</button>'));
  assert.ok(textContent(html).includes('<script>alert(1)</script>'));
  assert.match(html, /<header class="top"><h1>臺灣資安威脅情資<\/h1><button type="button" class="lang-toggle"[^>]*>EN<\/button><div class="error-banner"/);
  assert.match(html, /<footer class="disclaimer">/);
  assert.match(html, /<header class="mobile-head">/);
  assert.ok(!html.includes('nav-badge'), '沒有資料時不顯示徽章');
  assert.ok(!html.includes('資料時間'), '沒有資料時不顯示資料時間');
  assert.match(app.renderError('x', 'nope', DUTY), /href="#overview" aria-current="page"/);
});

test('start:沒有 document、fetch 或 #app 時什麼都不做', async () => {
  for (const w of [undefined, {}, { document: {} }, { document: { getElementById: () => null }, fetch: () => { throw new Error('不該呼叫'); } }]) app.start(w);
  const noFetch = fakeWin(ok(FIX));
  delete noFetch.fetch;
  app.start(noFetch);
  assert.equal(noFetch.el.innerHTML, '');
});

test('app.js 在瀏覽器載入時(沒有 module)掛到全域並自動啟動', async () => {
  const src = fs.readFileSync(path.join(ROOT, 'docs', 'app.js'), 'utf8');
  const win = fakeWin(ok(FIX), { storage: memStorage() });
  win.self = win;
  new Function('self', 'module', src).call(win, win, undefined);
  await tick();
  assert.equal(typeof win.DailySOC.renderShell, 'function');
  assert.match(win.el.innerHTML, /<div class="layout">/);
});

// ── 第 26 張 T0:分頁自帶 render,renderView 只負責交給它 ─────────────────────────
test('VIEWS:每個分頁自帶 render,renderView 交給它處理', () => {
  for (const v of app.VIEWS) {
    assert.equal(typeof v.render, 'function', v.id);
    assert.equal(app.renderView(v.id, FIX, DUTY), v.render(app.kit, FIX, DUTY), v.id);
  }
  // 導覽順序照 SPEC §9.1(M4 第 12 張 D4:sector 在 msft 之後)
  assert.deepEqual(app.VIEWS.filter((v) => !v.navAs).map((v) => v.id), ['overview', 'p1', 'tw', 'ot', 'dark', 'msft', 'sector', 'archive', 'sources']);
  assert.equal(app.renderView('nope', FIX, DUTY), app.VIEWS[0].render(app.kit, FIX, DUTY), '未知分頁交給第一個(總覽)');
});

test('sortItems:P0→P3,未知優先序排最後;同級依日期新到舊、再依 id;不改動輸入', () => {
  const items = [
    { id: 'p3', priority: 'P3', date: '2026-11-14T00:00:00Z' },
    { id: 'x', priority: 'P9', date: '2026-11-15T00:00:00Z' },
    { id: 'p2', priority: 'P2', date: '2026-11-01T00:00:00Z' },
    { id: 'p1b', priority: 'P1', date: '2026-11-10T00:00:00Z' },
    { id: 'p1a', priority: 'P1', date: '2026-11-10T00:00:00Z' },
    { id: 'p1new', priority: 'P1', date: '2026-11-12T00:00:00Z' },
    { id: 'p0', priority: 'P0', date: '2026-01-01T00:00:00Z' },
    { id: 'proto', priority: 'constructor', date: '2026-11-16T00:00:00Z' },
  ];
  const before = JSON.stringify(items);
  assert.deepEqual(app.sortItems(items).map((i) => i.id), ['p0', 'p1new', 'p1a', 'p1b', 'p2', 'p3', 'proto', 'x']);
  assert.equal(JSON.stringify(items), before);
  for (const v of [undefined, null, {}, 'x']) assert.deepEqual(app.sortItems(v), []);
  assert.deepEqual(app.sortItems([null, 5, 'a', { id: 'k', priority: 'P2' }]).map((i) => i.id), ['k']);
});

test('isTaiwan:assessment.twLevel 為「高」或「中」才算臺灣相關(第 26 張決議 1)', () => {
  assert.equal(app.isTaiwan({ assessment: { twLevel: '高' } }), true);
  assert.equal(app.isTaiwan({ assessment: { twLevel: '中' } }), true);
  for (const lv of ['低', '無', '', 'high', ' 高', null, undefined, 3, ['高']]) {
    assert.equal(app.isTaiwan({ assessment: { twLevel: lv } }), false, JSON.stringify(lv));
  }
  for (const it of [undefined, null, {}, { assessment: null }, { assessment: '高' }, { twLevel: '高' }, 'x']) {
    assert.equal(app.isTaiwan(it), false, JSON.stringify(it));
  }
});

test('darkItems:只取暗網項目;預設只留監控名單命中或臺灣相關,all 時全部;皆經排序(第 26 張決議 2)', () => {
  const dw = (id, over) => ({ id, priority: 'P3', date: '2026-11-10T00:00:00Z', tags: ['darkweb', 'ransom'], matchedCompanies: [], assessment: { twLevel: '無' }, ...over });
  const items = [
    dw('plain'),
    dw('hit', { matchedCompanies: [{ id: 'tsmc', zh: '台積電' }], date: '2026-11-09T00:00:00Z' }),
    dw('tw', { assessment: { twLevel: '中' }, priority: 'P1' }),
    dw('low', { assessment: { twLevel: '低' } }),
    dw('emptyhit', { matchedCompanies: 'x' }),
    { id: 'news', priority: 'P1', tags: ['leak'], matchedCompanies: [{ zh: '鴻海' }], assessment: { twLevel: '高' } },
    { id: 'notags', priority: 'P0', matchedCompanies: [{ zh: '鴻海' }] },
    null,
  ];
  assert.deepEqual(app.darkItems(items, false).map((i) => i.id), ['tw', 'hit']);
  assert.deepEqual(app.darkItems(items, true).map((i) => i.id), ['tw', 'emptyhit', 'low', 'plain', 'hit']);
  for (const v of [undefined, null, 'x', {}]) {
    assert.deepEqual(app.darkItems(v, false), []);
    assert.deepEqual(app.darkItems(v, true), []);
  }
  assert.deepEqual(app.darkItems([dw('t', { tags: 'darkweb' })], true), [], 'tags 不是陣列');
});

test('renderCard:命中監控名單時顯示一行公司名(zh,缺則 en、id);暗網受害者名稱照遮罩原樣(第 26 張決議 6)', () => {
  const hit = card({ matchedCompanies: [{ id: 'tsmc', zh: '台積電', en: 'TSMC' }, { id: 'hh', en: 'Foxconn' }, { id: 'onlyid' }, null, 'x', { zh: '' }] });
  assert.ok(hit.includes('<p class="watch">監控名單:台積電、Foxconn、onlyid</p>'));
  for (const m of [undefined, [], 'x', [null, {}]]) assert.ok(!card({ matchedCompanies: m }).includes('class="watch"'), JSON.stringify(m));
  const evil = card({ matchedCompanies: [{ zh: '<img src=x onerror=alert(1)>' }] });
  assert.deepEqual(findProblems(evil, CARD_OPTS), []);
  assert.ok(textContent(evil).includes('<img src=x onerror=alert(1)>'));
  // 暗網卡:受害者名稱是遮罩字串,原樣顯示,不嘗試還原
  const masked = card({ title: '[受害者 已遮蔽#227510] — 遭 lockbit5 勒索集團公布於 leak site', victimName: '[受害者 已遮蔽#227510]', tags: ['darkweb'] });
  assert.ok(textContent(masked).includes('[受害者 已遮蔽#227510] — 遭 lockbit5 勒索集團公布於 leak site'));
});

test('renderView tw:只列 twLevel 高/中,依優先序與日期排序;國別矛盾與「低」不在其中;空狀態(第 26 張 T6)', () => {
  const html = view('tw');
  assertSafeHtml(html, VIEW_OPTS);
  assert.deepEqual(cardIds(html), ['twHigh', 'twMid', 'dwTw', 'dwHit']);
  assert.ok(textContent(html).includes('臺灣相關(4)'));
  for (const id of ['twLow', 'conflict', 'dwPlain', 'fire0']) assert.ok(!html.includes(`data-id="${id}"`), id);
  assert.ok(html.includes('監控名單:台積電'));
  const empty = textContent(view('tw', { items: FIX.items.filter((i) => ['twLow', 'conflict', 'dwPlain', 'fire0'].includes(i.id)) }));
  assert.ok(empty.includes('目前沒有臺灣相關情資'));
  assert.ok(textContent(view('tw', {})).includes('目前沒有臺灣相關情資'));
});

// M4 第 12 張縫 2:OT/ICS 與微軟專區的清單(D3)
const TAGGED = [
  { id: 'otOld', priority: 'P1', date: '2026-11-10T00:00:00Z', tags: ['ot', 'vuln'], title: 'OT 舊', url: 'https://a.example/1' },
  { id: 'otNew', priority: 'P1', date: '2026-11-12T00:00:00Z', tags: ['ot'], title: 'OT 新', url: 'https://a.example/2' },
  { id: 'otP3', priority: 'P3', date: '2026-11-15T00:00:00Z', tags: ['vuln', 'ot'], title: 'OT P3', url: 'https://a.example/3' },
  { id: 'both', priority: 'P2', date: '2026-11-11T00:00:00Z', tags: ['msft', 'ot'], title: '兩者', url: 'https://a.example/4' },
  { id: 'ms', priority: 'P0', date: '2026-11-01T00:00:00Z', tags: ['kev', 'msft'], title: '微軟', url: 'https://a.example/5' },
  { id: 'plain', priority: 'P0', date: '2026-11-20T00:00:00Z', tags: ['vuln'], title: '其他', url: 'https://a.example/6' },
  { id: 'strTag', priority: 'P0', date: '2026-11-20T00:00:00Z', tags: 'ot msft', title: '字串標籤', url: 'https://a.example/7' },
  { id: 'upper', priority: 'P0', date: '2026-11-20T00:00:00Z', tags: ['OT', 'MSFT'], title: '大寫', url: 'https://a.example/8' },
  { id: 'nested', priority: 'P0', date: '2026-11-20T00:00:00Z', tags: [['ot'], ['msft']], title: '巢狀', url: 'https://a.example/9' },
];

test('renderView ot/msft:只列標籤含 ot/msft 的項目,依優先序與日期排序;標題帶筆數(M4 第 12 張 D3)', () => {
  const ot = view('ot', { items: TAGGED });
  assertSafeHtml(ot, VIEW_OPTS);
  assert.deepEqual(cardIds(ot), ['otNew', 'otOld', 'both', 'otP3']);
  assert.ok(ot.includes('<section class="ot-list"><h2>OT/ICS 專區(4)</h2>'));
  const ms = view('msft', { items: TAGGED });
  assert.deepEqual(cardIds(ms), ['ms', 'both']);
  assert.ok(ms.includes('<section class="msft-list"><h2>微軟專區(2)</h2>'));
  assert.ok(app.renderView('msft', { items: TAGGED }, DUTY, 'en').includes('<section class="msft-list"><h2>Microsoft (2)</h2>'));
  // 前提:共用固定資料在兩個分頁都畫出卡片,整頁安全測試(AC-F01、AC-F02)才涵蓋得到這兩頁的卡片欄位
  assert.deepEqual(cardIds(view('ot')), ['twHigh', 'grpVuln']);
  assert.deepEqual(cardIds(view('msft')), ['p1new']);
});

test('renderView ot/msft:沒有項目時顯示空狀態(中英)', () => {
  for (const d of [{ items: TAGGED.filter((i) => i.id === 'plain') }, { items: [] }, {}]) {
    assert.ok(view('ot', d).includes('<p class="empty">目前沒有 OT/ICS 情資</p>'));
    assert.ok(view('msft', d).includes('<p class="empty">目前沒有微軟相關情資</p>'));
    assert.ok(app.renderView('ot', d, DUTY, 'en').includes('<p class="empty">No OT/ICS intel right now</p>'));
    assert.ok(app.renderView('msft', d, DUTY, 'en').includes('<p class="empty">No Microsoft-related intel right now</p>'));
  }
});

test('renderView ot/msft:列表含暗網卡時上方顯示 leak site 提示,沒有就不顯示(比照 tw)', () => {
  const dark = { id: 'dw', priority: 'P3', date: '2026-11-11T00:00:00Z', tags: ['darkweb', 'ransom', 'ot', 'msft'], title: '暗網', url: 'https://a.example/d' };
  for (const v of ['ot', 'msft']) {
    const withDark = view(v, { items: [...TAGGED, dark] });
    assert.ok(withDark.startsWith('<p class="notice">'), v);
    assert.ok(textContent(withDark).includes('leak site 宣稱不代表事實'), v);
    assert.ok(!view(v, { items: TAGGED }).includes('class="notice"'), v);
    assert.ok(!view(v, { items: [] }).includes('class="notice"'), v);
  }
});

// M4 第 12 張縫 3:OT/ICS 官方預警與研究資源(D1)。預期值取自舊庫 docs/app.js 的 OT_REFS(c15039e),寫死在這裡,不從被測常數讀
const OT_REF_GROUPS = [
  ['官方與政府級預警', 'Official / government advisories', [
    ['CISA ICS Advisories', 'CISA ICS Advisories', 'https://www.cisa.gov/news-events/ics-advisories', '最權威的 ICS/OT 漏洞預警(PLC/SCADA/HMI),幾乎每日更新', 'Most authoritative ICS/OT advisories, near-daily'],
    ['CISA KEV(ICS 交叉比對)', 'CISA KEV (ICS cross-check)', 'https://www.cisa.gov/known-exploited-vulnerabilities-catalog', '已確認遭利用漏洞;與 ICS Advisories 交叉比對定修補優先序', 'Known-exploited list; cross-check with ICS advisories'],
    ['CISA ICS 專區', 'CISA ICS topic', 'https://www.cisa.gov/topics/industrial-control-systems', 'ICS 指導文件、醫療設備建議與最佳實務', 'ICS guidance, medical-device advisories, best practices'],
    ['ICS Advisory Project', 'ICS Advisory Project', 'https://www.icsadvisoryproject.com/', '開源 Dashboard+CSV,含 KEV 關聯分析,適合建立資產漏洞對應', 'Open dashboard + CSV with KEV correlation']]],
  ['專業 OT/ICS 威脅研究機構', 'OT/ICS threat research', [
    ['Dragos Blog', 'Dragos Blog', 'https://www.dragos.com/blog', '工業威脅組織(PIPEDREAM/KAMACITE 等)與勒索對工業影響,常結合 ATT&CK for ICS', 'Industrial threat groups & ransomware impact analyses'],
    ['Claroty Team82', 'Claroty Team82', 'https://claroty.com/team82', '漏洞研究與 CPS 攻擊鏈分析,遠端存取協議濫用/HMI 暴露', 'Vuln research & CPS attack-chain analysis'],
    ['Nozomi Networks Labs', 'Nozomi Networks Labs', 'https://www.nozominetworks.com/blog', 'OT/IoT Security Report:協議漏洞、攻擊趨勢與實例', 'OT/IoT security reports: protocol vulns & trends'],
    ['SANS ICS(+@SANSICS)', 'SANS ICS (+@SANSICS)', 'https://www.sans.org/industrial-control-systems-security/', 'State of ICS/OT Security 年度調查、5 Critical Controls 實務指引', 'Annual ICS/OT survey & 5 Critical Controls']]],
  ['產業新聞與專題媒體', 'Industry news & features', [
    ['SecurityWeek ICS/OT', 'SecurityWeek ICS/OT', 'https://www.securityweek.com/category/ics-ot/', '長期追蹤 ICS 漏洞、事件與 ICS Cybersecurity Conference', 'Long-running ICS vuln & incident coverage'],
    ['Industrial Cyber', 'Industrial Cyber', 'https://industrialcyber.co/', 'OT/ICS/SCADA 新聞與報告,更新頻率高', 'High-frequency OT/ICS/SCADA news'],
    ['Dark Reading ICS/OT', 'Dark Reading ICS/OT', 'https://www.darkreading.com/ics-ot-security', '實際攻擊案例、國家級威脅與技術分析', 'Attack cases, nation-state threats, analysis'],
    ['THN ICS Security 標籤', 'THN ICS Security label', 'https://thehackernews.com/search/label/ICS%20Security', '重大漏洞與事件快訊(經 THN 主 feed 相關性過濾)', 'Fast ICS coverage (via THN main feed filter)']]],
  ['框架與知識庫', 'Frameworks & knowledge bases', [
    ['MITRE ATT&CK for ICS', 'MITRE ATT&CK for ICS', 'https://attack.mitre.org/matrices/ics/', 'ICS 專屬戰術/技術矩陣(含 Inhibit Response Function),偵測工程與威脅建模基準', 'ICS-specific tactics/techniques matrix for detection engineering']]],
];
const decodeText = (s) => textContent(s).trim();
const otRefsOf = (html) => {
  const sec = html.match(/<section class="ot-refs">[\s\S]*?<\/section>/);
  if (!sec) return null;
  return [...sec[0].matchAll(/<h3>([\s\S]*?)<\/h3><ul class="refs">([\s\S]*?)<\/ul>/g)].map((g) => [decodeText(g[1]),
    [...g[2].matchAll(/<li><a href="([^"]*)" target="_blank" rel="noopener noreferrer">([\s\S]*?)<\/a>(?:<span class="auto">[^<]*<\/span>)?<span class="ref-desc">([\s\S]*?)<\/span><\/li>/g)]
      .map((m) => [decodeText(m[2]), m[1].replace(/&amp;/g, '&'), decodeText(m[3])])]);
};

test('renderView ot:清單上方有 4 組 13 個研究資源連結,名稱、網址、說明照舊庫;中英文皆然(M4 第 12 張 D1)', () => {
  for (const [lang, k] of [['zh', 0], ['en', 1]]) {
    const html = app.renderView('ot', FIX, DUTY, lang);
    assertSafeHtml(html, VIEW_OPTS);
    const want = OT_REF_GROUPS.map((g) => [g[k], g[2].map((l) => [l[k], l[2], l[3 + k]])]);
    assert.deepEqual(otRefsOf(html), want, lang);
    assert.ok(html.indexOf('class="ot-refs"') < html.indexOf('class="ot-list"'), '研究資源在清單上方');
  }
  assert.ok(textContent(view('ot')).includes('OT/ICS 官方預警與研究資源'));
  assert.ok(textContent(app.renderView('ot', FIX, DUTY, 'en')).includes('OT/ICS Official Advisories and Research Resources'));
  assert.ok(!view('msft').includes('class="ot-refs"'), '微軟專區沒有這段');
});

const autoMarked = (html) => [...(html.match(/<section class="ot-refs">[\s\S]*?<\/section>/) || [''])[0]
  .matchAll(/<a [^>]*>([^<]*)<\/a><span class="auto">([^<]*)<\/span>/g)].map((m) => [m[1], m[2]]);

test('renderView ot:健康表的來源狀態是 ok(含降級)才標「自動收集」;error、unconfigured 等不標(M4 第 12 張 D11)', () => {
  const health = [
    { key: 'cisa_ics', status: 'ok' },
    { key: 'cisa_kev', status: 'ok', degraded: '改用備援網址 #1' },
    { key: 'research_dragos', status: 'error', error: 'HTTP 403' },
    { key: 'research_team82', status: 'unconfigured' },
    { key: 'research_nozomi', status: 'derived' },
    { key: 'research_sansics', status: 'OK' },
    { key: 'research_team82', status: 'ok', staleDays: 15 },
    { key: 'ot_securityweek' },
    { status: 'ok' },                                                 // 沒有 key:不能讓沒有對應來源的三個連結被標
    { key: ['research_nozomi'], status: 'ok' },
  ];
  assert.deepEqual(autoMarked(view('ot', { ...FIX, health })).map((m) => m[0]), ['CISA ICS Advisories', 'CISA KEV(ICS 交叉比對)']);
});

test('renderView ot:研究資源的「自動收集」標示跟著本輪健康表;沒有對應來源的三個永遠不標(M4 第 12 張 D1)', () => {
  const withKeys = (...keys) => ({ ...FIX, health: keys.map((key) => ({ key, status: 'ok' })) });
  assert.deepEqual(autoMarked(view('ot', withKeys('cisa_ics', 'research_dragos'))),
    [['CISA ICS Advisories', '✓ 自動收集'], ['Dragos Blog', '✓ 自動收集']]);
  const all = withKeys('cisa_ics', 'cisa_kev', 'research_dragos', 'research_team82', 'research_nozomi', 'research_sansics',
    'ot_securityweek', 'ot_industrialcyber', 'ot_darkreading', 'news_hackernews', 'nvd', 'twcert');
  assert.deepEqual(autoMarked(view('ot', all)).map((m) => m[0]), ['CISA ICS Advisories', 'CISA KEV(ICS 交叉比對)', 'Dragos Blog',
    'Claroty Team82', 'Nozomi Networks Labs', 'SANS ICS(+@SANSICS)', 'SecurityWeek ICS/OT', 'Industrial Cyber', 'Dark Reading ICS/OT',
    'THN ICS Security 標籤']);
  assert.deepEqual(autoMarked(app.renderView('ot', withKeys('cisa_kev'), DUTY, 'en')), [['CISA KEV (ICS cross-check)', '✓ auto-ingested']]);
  assert.deepEqual(autoMarked(view('ot', withKeys('error_src', 'CISA_ICS', 'cisa_ics '))), [], '鍵要完全相同');
  for (const health of [undefined, null, 'cisa_ics', { cisa_ics: 1 }, [null, 'cisa_ics', 7, ['cisa_ics'], { key: ['cisa_ics'] }]]) {
    assert.deepEqual(autoMarked(view('ot', { ...FIX, health })), [], JSON.stringify(health));
  }
  assert.ok(textContent(view('ot')).includes('✓ 標示者是本站自動收集的情資來源(依本輪來源健康表);其餘供人工查閱或框架參考'));
});

test('renderView msft:清單上方有範圍說明,照後端的 msft 標籤定義;中英文皆然;OT 分頁沒有(M4 第 12 張 D2)', () => {
  const zh = view('msft', { items: TAGGED });
  assert.ok(zh.includes('<section class="msft-note"><h2>微軟專區範圍</h2><p>收錄帶 msft 標籤的情資:來源是微軟安全更新指南(MSRC),' +
    '或標題、摘要命中微軟產品關鍵字(如 Windows、Exchange Server、Azure、Microsoft 365、Active Directory)。' +
    'CISA ICS 通告的受影響產品含微軟產品時也會帶這個標籤。</p></section>'));
  assert.ok(zh.indexOf('class="msft-note"') < zh.indexOf('class="msft-list"'), '說明在清單上方');
  const en = app.renderView('msft', { items: TAGGED }, DUTY, 'en');
  assert.ok(en.includes('<section class="msft-note"><h2>Microsoft zone scope</h2><p>Intel tagged msft: items from the Microsoft Security ' +
    'Update Guide (MSRC), or whose title or summary mentions a Microsoft product keyword (e.g. Windows, Exchange Server, Azure, ' +
    'Microsoft 365, Active Directory). CISA ICS advisories whose affected products include Microsoft products carry the tag too.</p></section>'));
  assert.ok(view('msft', {}).includes('class="msft-note"'), '沒有資料時也顯示');
  assert.ok(!view('ot').includes('class="msft-note"'));
});

test('renderView dark:預設只列相關,#dark-all 列全部;切換連結標示目前範圍;有 leak site 提示(第 26 張 T7)', () => {
  const rel = view('dark');
  assertSafeHtml(rel, VIEW_OPTS);
  assert.deepEqual(cardIds(rel), ['dwTw', 'dwHit']);
  const all = view('dark-all');
  assertSafeHtml(all, VIEW_OPTS);
  assert.deepEqual(cardIds(all), ['pend0', 'dwPlain', 'conflict', 'dwTw', 'dwHit']);
  assert.ok(rel.includes('<nav class="scope" aria-label="暗網範圍"><a class="scope-item active" href="#dark" aria-current="true">臺灣或監控名單相關(2)</a><a class="scope-item" href="#dark-all">全部(5)</a></nav>'));
  assert.ok(all.includes('<a class="scope-item" href="#dark">臺灣或監控名單相關(2)</a><a class="scope-item active" href="#dark-all" aria-current="true">全部(5)</a>'));
  for (const html of [rel, all]) assert.ok(textContent(html).includes('leak site 宣稱不代表事實'));
  assert.ok(textContent(all).includes('[受害者 已遮蔽#ee33ff] — 遭 play 勒索集團公布於 leak site'), '遮罩原樣顯示');
  assert.ok(rel.includes('監控名單:鴻海'));
});

test('renderView dark:沒有相關項目時顯示空狀態並附「看全部 N 筆」;完全沒有暗網項目時不附連結', () => {
  const onlyPlain = { items: FIX.items.filter((i) => ['dwPlain', 'conflict'].includes(i.id)) };
  const html = view('dark', onlyPlain);
  assert.deepEqual(cardIds(html), []);
  assert.ok(html.includes('<p class="empty">目前沒有臺灣或監控名單相關的暗網情資。<a href="#dark-all">看全部 2 筆</a></p>'));
  for (const d of [{ items: [] }, {}]) {
    for (const v of ['dark', 'dark-all']) {
      const h = view(v, d);
      assert.ok(h.includes('<p class="empty">目前沒有暗網情資</p>'), v);
      assert.ok(!h.includes('看全部'), v);
    }
  }
});

test('renderShell:#dark-all 時導覽列與手機頁首都標示「暗網」;#dark-all 不出現在導覽列(第 26 張 T8)', () => {
  const html = shell('dark-all');
  assertSafeHtml(html, VIEW_OPTS);
  assert.equal((html.match(/aria-current="page"/g) || []).length, 1);
  assert.match(html, /<a class="nav-item active" href="#dark" aria-current="page"/);
  assert.ok(!html.includes('href="#dark-all" aria-current="page"'));
  assert.ok(!/class="nav-item[^"]*" href="#dark-all"/.test(html), '#dark-all 不在導覽列');
  assert.match(html, /<span class="mpt-icon" aria-hidden="true">DW<\/span><span class="mpt-name">暗網<\/span>/);
  assert.match(shell('tw'), /<a class="nav-item active" href="#tw" aria-current="page"/);
  assert.match(shell('tw'), /<span class="mpt-name">臺灣專區<\/span>/);
});

test('renderView overview:分區磚依導覽順序連到臺灣、OT/ICS、暗網、微軟、群組並帶筆數(第 26 張 T9、M4 第 12 張 D5)', () => {
  const html = view('overview');
  assert.ok(html.includes('<section class="zones"><h2>分區</h2><ul class="tiles zone-tiles">' +
    '<li class="tile zone"><a href="#tw"><span>臺灣專區</span> <strong>4</strong></a></li>' +
    '<li class="tile zone"><a href="#ot"><span>OT/ICS 專區</span> <strong>2</strong></a></li>' +            // M4 第 12 張 D5
    '<li class="tile zone"><a href="#dark"><span>暗網</span> <strong>相關 2/全部 5</strong></a></li>' +
    '<li class="tile zone"><a href="#msft"><span>微軟專區</span> <strong>1</strong></a></li>' +
    '<li class="tile zone"><a href="#sector"><span>監控群組</span> <strong>3</strong></a></li></ul></section>'));
  const order = ['class="ops"', 'class="zones"', 'class="latest"'].map((s) => html.indexOf(s));
  assert.deepEqual([...order].sort((a, b) => a - b), order, '營運概況 → 分區 → 最新高風險');
  assert.ok(textContent(view('overview', {})).includes('臺灣專區 0'));
  for (const [href, label] of [['#ot', 'OT/ICS 專區'], ['#msft', '微軟專區']]) {
    assert.ok(view('overview', {}).includes(`<li class="tile zone"><a href="${href}"><span>${label}</span> <strong>0</strong></a></li>`), href);
  }
});

test('start:#tw → #ot → #msft 切換只重繪、不重抓資料;導覽標示目前分頁(M4 第 12 張)', async () => {
  const win = fakeWin(ok(FIX), { hash: '#tw', storage: memStorage() });
  app.start(win);
  await tick();
  win.location.hash = '#ot';
  win.winLs.hashchange();
  assert.deepEqual(cardIds(win.el.innerHTML), ['twHigh', 'grpVuln']);
  assert.match(win.el.innerHTML, /href="#ot" aria-current="page"/);
  win.location.hash = '#msft';
  win.winLs.hashchange();
  assert.deepEqual(cardIds(win.el.innerHTML), ['p1new']);
  assert.match(win.el.innerHTML, /href="#msft" aria-current="page"/);
  assert.equal(win.fetches, 1);
});

// M4 第 12 張 D10:底部導覽放不下時,把目前分頁的導覽項目捲到導覽列中間;只動導覽列的 scrollLeft,不動整頁捲動(F-1)
function navWin(hash, nav, cur) {
  const win = fakeWin(ok(FIX), { hash, storage: memStorage() });
  const base = win.el.querySelector;
  win.el.querySelector = (sel) => (sel === '.side-nav' ? nav : sel === '.nav-item[aria-current="page"]' ? cur : base(sel));
  return win;
}

test('start:底部導覽放不下時,目前分頁的導覽項目捲到導覽列中間;放得下時不動;不動整頁捲動(M4 第 12 張 D10)', async () => {
  const nav = { scrollWidth: 640, clientWidth: 390, scrollLeft: 0 };
  const win = navWin('#sources', nav, { offsetLeft: 520, offsetWidth: 64 });
  app.start(win);
  await tick();
  assert.equal(nav.scrollLeft, 357, '520 - (390 - 64) / 2');
  assert.equal(win.scrolled, 0, '整頁不捲動');
  const wide = { scrollWidth: 800, clientWidth: 800, scrollLeft: 0 };
  const w2 = navWin('#sources', wide, { offsetLeft: 700, offsetWidth: 64 });
  app.start(w2);
  await tick();
  assert.equal(wide.scrollLeft, 0, '桌面或放得下時不動');
});

test('start:找不到導覽列或目前分頁的項目時照常繪製、不丟例外', async () => {
  for (const [nav, cur] of [[null, { offsetLeft: 1, offsetWidth: 1 }], [{ scrollWidth: 640, clientWidth: 390, scrollLeft: 0 }, null]]) {
    const win = navWin('#ot', nav, cur);
    app.start(win);
    await tick();
    assert.match(win.el.innerHTML, /href="#ot" aria-current="page"/);
    if (nav) assert.equal(nav.scrollLeft, 0);
  }
});

test('start:#dark ↔ #dark-all 切換只重繪、不重抓資料、不換值班(第 26 張 T10)', async () => {
  const win = fakeWin(ok(FIX), { hash: '#dark', storage: memStorage() });
  app.start(win);
  await tick();
  const duty = bustOf(win.el.innerHTML);
  assert.deepEqual(cardIds(win.el.innerHTML), ['dwTw', 'dwHit']);
  win.location.hash = '#dark-all';
  win.winLs.hashchange();
  assert.deepEqual(cardIds(win.el.innerHTML), ['pend0', 'dwPlain', 'conflict', 'dwTw', 'dwHit']);
  assert.match(win.el.innerHTML, /href="#dark" aria-current="page"/);
  win.location.hash = '#tw';
  win.winLs.hashchange();
  assert.deepEqual(cardIds(win.el.innerHTML), ['twHigh', 'twMid', 'dwTw', 'dwHit']);
  assert.equal(win.fetches, 1);
  assert.equal(bustOf(win.el.innerHTML), duty);
});

test('未跳脫的版本:臺灣、暗網、暗網全部三頁的惡意字串都會被抓到(kit 注入的反向證明)', () => {
  const bad = hostile.find((h) => /<script/i.test(h.value)).value;
  const d = clone26(FIX);
  for (const id of ['twMid', 'dwTw', 'dwPlain']) d.items.find((i) => i.id === id).title = bad;
  for (const v of ['tw', 'dark', 'dark-all']) {
    assert.notDeepEqual(findProblems(UNSAFE.renderView(v, d, DUTY), VIEW_OPTS), [], v);
    assert.deepEqual(findProblems(app.renderView(v, d, DUTY), VIEW_OPTS), [], `${v}(安全版)`);
  }
});
function clone26(v) { return JSON.parse(JSON.stringify(v)); }

test('監控名單:「相關」判定與卡片顯示用同一套名稱;沒有可顯示名稱的元素不算命中', () => {
  const dw = (id, m) => ({ id, priority: 'P3', tags: ['darkweb'], matchedCompanies: m, assessment: { twLevel: '無' } });
  const items = [dw('junk', [null, {}, 'x', { zh: '' }]), dw('real', [null, { en: 'Foxconn' }])];
  assert.deepEqual(app.darkItems(items, false).map((i) => i.id), ['real']);
  assert.deepEqual(app.watchNames(items[1]), ['Foxconn']);
  assert.deepEqual(app.watchNames(items[0]), []);
  for (const it of [undefined, null, {}, { matchedCompanies: 'x' }]) assert.deepEqual(app.watchNames(it), []);
  assert.ok(!card({ matchedCompanies: items[0].matchedCompanies }).includes('class="watch"'));
});

test('renderView tw:列表含暗網卡時上方顯示 leak site 提示,沒有就不顯示(第 26 張審查決定 A)', () => {
  const withDark = view('tw');
  assert.ok(withDark.startsWith('<p class="notice">'));
  assert.ok(textContent(withDark).includes('leak site 宣稱不代表事實'));
  const noDark = view('tw', { items: FIX.items.filter((i) => ['twHigh', 'twMid'].includes(i.id)) });
  assert.ok(!noDark.includes('class="notice"'));
  assert.ok(!view('tw', { items: [] }).includes('class="notice"'));
});

// ── 第 27 張 L0:介面文字全部經字串表 ───────────────────────────────────────────
// 第 27 張 L0 搬完時共 78 個鍵;遠低於這個數表示有人把字串搬回程式裡
const MIN_STR_KEYS = 70;
test('STR:中英字串表的鍵完全相同、值都是非空字串', () => {
  assert.deepEqual(Object.keys(app.STR.en).sort(), Object.keys(app.STR.zh).sort());
  assert.ok(Object.keys(app.STR.zh).length >= MIN_STR_KEYS, '字串表太少,可能沒搬完');
  for (const lang of ['zh', 'en']) {
    for (const [k, v] of Object.entries(app.STR[lang])) assert.ok(typeof v === 'string' && v.trim(), `${lang}.${k}`);
  }
});

// 扣掉 STR、SOP 兩個表與註解後,字串字面值裡不得有中文(資料值例外須在行尾標 `// i18n:資料值`)
function uiLiteralsWithCjk(src) {
  const cut = (s, startMark, endMark = '\n  };\n') => {
    const i = s.indexOf(startMark);
    if (i < 0) return s;
    const j = s.indexOf(endMark, i);
    return s.slice(0, i) + s.slice(j + endMark.length - 1);
  };
  // 中英對照的內容表:字串表、SOP 處置說明、OT/ICS 研究資源(M4 第 12 張 D1;每筆同時帶 zh 與 en)
  let s = cut(cut(cut(cut(src, '  var STR = {'), '  var SOP_TEXT = {'), '  var SOP_TEXT_EN = {'), '  var OT_REFS = [', '\n  ];\n');
  s = s.replace(/\/\*[\s\S]*?\*\//g, '');
  return s.split('\n').filter((l) => !/\/\/ i18n:資料值/.test(l)).map((l) => l.replace(/\/\/.*$/, ''))
    .flatMap((l) => l.match(/'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`(?:[^`\\]|\\.)*`/g) || [])   // 由左到右取最先出現的字面值
    .filter((lit) => /[　-〿一-鿿＀-￯]/.test(lit));
}

test('app.js:STR 與 SOP 表以外的字串字面值沒有中文(全部經字串表)', () => {
  const src = fs.readFileSync(path.join(ROOT, 'docs', 'app.js'), 'utf8');
  assert.ok(src.includes('  var STR = {') && src.includes('  var SOP_TEXT = {') && src.includes('  var OT_REFS = ['), '前提:找得到三個表');
  assert.deepEqual(uiLiteralsWithCjk(src), []);
  assert.deepEqual(uiLiteralsWithCjk("  x('中文');\n"), ["'中文'"], '前提:掃描器抓得到單引號字面值');
  assert.deepEqual(uiLiteralsWithCjk("  var OT_REFS = [\n    { zh: '表內' }\n  ];\n  x('表外');\n"), ["'表外'"], '前提:只略過 OT_REFS 本身');
  assert.deepEqual(uiLiteralsWithCjk('  x("中文");\n'), ['"中文"'], '前提:雙引號字面值');
  assert.deepEqual(uiLiteralsWithCjk('  x(`中文`);\n'), ['`中文`'], '前提:樣板字面值');
  assert.deepEqual(uiLiteralsWithCjk("  x('<a class=\"b\">');\n"), [], '前提:單引號字面值裡的雙引號不被誤判');
});

test('readLang/saveLang:預設中文;只認 zh/en;存取拋例外時不中斷(F-11、AC-F07)', () => {
  const s = memStorage();
  assert.equal(app.readLang(s), 'zh');
  app.saveLang(s, 'en');
  assert.equal(s.m.get('dsvnext_lang'), 'en');
  assert.equal(app.readLang(s), 'en');
  app.saveLang(s, 'zh');
  assert.equal(app.readLang(s), 'zh');
  for (const bad of ['EN', 'fr', '', 'zh-TW', 'constructor', ' en']) assert.equal(app.readLang(memStorage({ dsvnext_lang: bad })), 'zh', bad);
  const boom = () => { throw new Error('SecurityError'); };
  for (const st of [null, undefined, {}, { getItem: boom, setItem: boom }]) {
    assert.equal(app.readLang(st), 'zh');
    app.saveLang(st, 'en');                                    // 不拋例外
  }
  const bad = memStorage();
  app.saveLang(bad, 'fr');
  assert.equal(bad.m.has('dsvnext_lang'), false, '不合法的語言不寫入');
});

test('taipeiDateTime:換算成臺北時間「YYYY-MM-DD HH:mm」;無法解析回傳 —(F-6)', () => {
  assert.equal(app.taipeiDateTime('2026-11-15T00:46:37+00:00'), '2026-11-15 08:46');
  assert.equal(app.taipeiDateTime('2026-11-15T08:46:37+08:00'), '2026-11-15 08:46');
  assert.equal(app.taipeiDateTime('2026-11-14T16:30:00.123456+00:00'), '2026-11-15 00:30', '跨日、帶微秒');
  assert.equal(app.taipeiDateTime('2026-11-15T01:00:00-05:00'), '2026-11-15 14:00', '其他時區');
  for (const bad of ['', 'garbage', null, undefined, 5e20, {}]) assert.equal(app.taipeiDateTime(bad), '—', String(bad));
  for (const n of [2026, 123, 0]) {                               // 數字會被 Date.parse 轉成字串當年份解析
    assert.equal(app.taipeiDateTime(n), '—', String(n));
    assert.equal(app.renderCard({ date: n }).includes('· 日期 —'), true, `卡片日期 ${n}`);
  }
  // 接近上限的日期加 8 小時後無效:不得拋例外
  assert.equal(app.taipeiDateTime('+275760-09-13T00:00:00.000Z'), '—');
});

test('taipeiDateTime:沒帶時區的日期時間視為臺北時間,結果不隨執行環境時區改變(第 30 張 S5)', () => {
  const saved = process.env.TZ;
  try {
    for (const tz of ['UTC', 'America/New_York', 'Asia/Taipei']) {
      process.env.TZ = tz;                                        // Node 會依新值重算本地時區
      assert.equal(app.taipeiDateTime('2026-11-01T20:00:00'), '2026-11-01 20:00', tz);
      assert.equal(app.taipeiDateTime('2026-11-01T23:30'), '2026-11-01 23:30', `${tz} 省略秒`);
      assert.equal(app.taipeiDateTime('2026-11-01 23:30:00'), '2026-11-01 23:30', `${tz} 空白分隔`);
      assert.equal(app.taipeiDateTime('2026-11-01T23:30:00.5'), '2026-11-01 23:30', `${tz} 帶小數秒`);
      assert.equal(app.taipeiDateTime('2026-11-01T20:00:00+00:00'), '2026-11-02 04:00', `${tz} 帶時區照舊`);
      assert.equal(app.taipeiDateTime('2026-11-01T20:00:00Z'), '2026-11-02 04:00', `${tz} Z 照舊`);
      assert.equal(app.taipeiDateTime('2026-11-01'), '2026-11-01 08:00', `${tz} 純日期照舊(UTC 午夜)`);
      const t = textContent(card({ confirmationSources: [{ ...CONFIRMED, confirmedAt: '2026-11-01T23:30:00' }],
        confirmationRetractions: [{ retractedAt: '2026-11-03T23:30:00' }] }));
      assert.ok(t.includes(' · 2026-11-01 · ') && t.includes('確認已撤回(2026-11-03)'), `${tz} 卡片日期`);
    }
  } finally {
    if (saved === undefined) delete process.env.TZ; else process.env.TZ = saved;
  }
});

test('SOP_TEXT_EN:代號與英文說明和附錄 F 的 English 欄逐字相同;sopText 依語言取用', () => {
  const f = appendixF(3);
  assert.ok(Object.keys(f).length >= 10);
  assert.deepEqual(Object.keys(app.SOP_TEXT_EN).sort(), Object.keys(f).sort());
  for (const [code, text] of Object.entries(f)) assert.equal(app.SOP_TEXT_EN[code], text, code);
  assert.equal(app.sopText('T-01', 'en'), f['T-01']);
  assert.equal(app.sopText('T-01'), app.SOP_TEXT['T-01'], '預設中文');
  assert.equal(app.sopText('T-01', 'fr'), app.SOP_TEXT['T-01'], '不認得的語言用中文');
  for (const c of ['T-99', 'constructor', undefined]) assert.equal(app.sopText(c, 'en'), '');
});

test('renderCard(it, en):Admiralty 用 relEn/credEn、監控名單用 en、SOP 用英文;來源原文與 owner/sla 照舊(第 27 張 L4)', () => {
  const it = cardItem({
    admiraltyBasis: { rel: 'B', relZh: '資安媒體', relEn: 'Security media', cred: 3, credZh: '未經獨立證實', credEn: 'Not independently confirmed' },
    matchedCompanies: [{ id: 'tsmc', zh: '台積電', en: 'TSMC' }, { id: 'onlyzh', zh: '鴻海' }, { id: 'onlyid' }],
    title: 'TSMC 員工個資外洩', summary: '原文摘要', owner: 'CSIRT(人工複核)', sla: '本週',
  });
  const en = app.renderCard(it, 'en');
  assertSafeHtml(en, CARD_OPTS);
  const text = textContent(en);
  for (const sub of ['Security media', 'Not independently confirmed', 'TSMC, 鴻海, onlyid',
    appendixF(3)['T-05'], 'TSMC 員工個資外洩', '原文摘要', 'CSIRT(人工複核)', '本週']) assert.ok(text.includes(sub), sub);
  for (const zh of ['資安媒體', '未經獨立證實', '台積電', appendixF()['T-05']]) assert.ok(!text.includes(zh), `英文版不該有 ${zh}`);
  const zh = textContent(app.renderCard(it));
  for (const sub of ['資安媒體', '台積電', appendixF()['T-05']]) assert.ok(zh.includes(sub), sub);
  // 缺英文欄位時退回中文
  const fallback = textContent(app.renderCard(cardItem({ admiraltyBasis: { rel: 'B', relZh: '只有中文', cred: 3, credZh: '中文依據' } }), 'en'));
  assert.ok(fallback.includes('只有中文') && fallback.includes('中文依據'));
});

test('watchNames(item, lang):en 時取 en→zh→id,zh 時取 zh→en→id', () => {
  const it = { matchedCompanies: [{ id: 'a', zh: '甲', en: 'A' }, { id: 'b', zh: '乙' }, { id: 'c', en: 'C' }, { id: 'd' }] };
  assert.deepEqual(app.watchNames(it, 'en'), ['A', '乙', 'C', 'd']);
  assert.deepEqual(app.watchNames(it), ['甲', '乙', 'C', 'd']);
});

// ── L5:英文版沒有漏翻 ──────────────────────────────────────────────────────────
const CJK = /[　-〿一-鿿＀-￯]/;
// 資料裡的中文字串換成 ASCII,只留判定用的資料值(twLevel);這樣英文版畫面出現中文就一定是介面漏翻
function asciiData(v, key) {
  if (typeof v === 'string') return key === 'twLevel' || !CJK.test(v) ? v : `x-${key}`;
  if (Array.isArray(v)) return v.map((x) => asciiData(x, key));
  if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).map(([k, x]) => [k, asciiData(x, k)]));
  return v;
}

test('STR.en:沒有任何中文字元;STR.zh 每個值都有中文(避免漏翻成英文佔位)', () => {
  for (const [k, v] of Object.entries(app.STR.en)) assert.ok(!CJK.test(v), `en.${k}: ${v}`);
  for (const [k, v] of Object.entries(app.STR.zh)) assert.ok(CJK.test(v), `zh.${k}: ${v}`);
});

test('英文版:每個分頁、外框與錯誤畫面以 ASCII 資料繪製時,整頁沒有中文(F-6)', () => {
  const data = asciiData(FIX);
  assert.ok(!CJK.test(JSON.stringify(data).replace(/"twLevel":"[^"]*"/g, '')), '前提:資料已無中文');
  for (const v of app.VIEWS.map((x) => x.id)) {
    const full = app.renderShell(v, data, DUTY, 'en');
    assertSafeHtml(full, VIEW_OPTS);
    const html = full.replace(/<button type="button" class="lang-toggle"[^>]*>[^<]*<\/button>/, '');   // 切換鈕刻意顯示「中文」
    const hit = textContent(html).match(new RegExp(CJK.source + '+', 'g'));
    assert.equal(hit, null, `${v}: ${hit}`);
    assert.ok(!CJK.test(html.replace(/>[^<]*</g, '><')), `${v}:屬性裡也不能有中文`);
  }
  const err = app.renderError('Could not load', 'dark', DUTY, 'en').replace(/<button type="button" class="lang-toggle"[^>]*>[^<]*<\/button>/, '');
  assert.ok(!CJK.test(err), '錯誤畫面');
});

test('英文版:健康表來源名稱用 name_en(缺則 name_zh、key),備註照資料原文(F-6:備註僅中文)', () => {
  const d = { health: [{ key: 'k1', name_zh: '甲來源', name_en: 'Source A', status: 'error', error: '連線失敗' },
    { key: 'k2', name_zh: '乙來源', status: 'ok' }, { key: 'k3', status: 'ok' }] };
  const text = textContent(app.renderView('sources', d, DUTY, 'en'));
  for (const sub of ['Source A', '乙來源', 'k3', '連線失敗']) assert.ok(text.includes(sub), sub);
  assert.ok(!text.includes('甲來源'));
  assert.ok(textContent(app.renderView('sources', d, DUTY)).includes('甲來源'), '中文版照舊用 name_zh');
});

// ── L6:外框的語言切換鈕、跳到主內容、導覽可及名稱、臺北時間 ──────────────────────
test('renderShell:語言切換鈕顯示另一種語言,並帶 lang 與 aria-label', () => {
  const zh = shell('p1');
  assert.ok(zh.includes('<button type="button" class="lang-toggle" lang="en" aria-label="EN, switch to English">EN</button>'));
  const en = app.renderShell('p1', FIX, DUTY, 'en');
  assert.ok(en.includes('<button type="button" class="lang-toggle" lang="zh-Hant-TW" aria-label="切換為中文">中文</button>'));
  assert.ok(app.renderError('x', 'p1', DUTY, 'en').includes('class="lang-toggle"'), '錯誤畫面也能切換');
});

test('renderShell(en):確認證據的類型與欄位標籤是英文(第 30 張 S2)', () => {
  const labels = { VICTIM_STATEMENT: 'Victim statement', REGULATOR: 'Regulator', LAW_ENFORCEMENT: 'Law enforcement',
    INDEPENDENT_REPORTING: 'Independent reporting' };
  for (const [type, en] of Object.entries(labels)) {
    const d = JSON.parse(JSON.stringify(FIX));
    d.items.find((i) => i.id === 'p1a').confirmationSources = [{ ...CONFIRMED, type }];
    const text = textContent(app.renderShell('p1', d, DUTY, 'en'));
    assert.ok(text.includes(`Independent confirmation: ${en} · Evidence 1, Evidence 2 · 2026-11-02 · Recorded by SOC-L2`), type);
  }
});

test('renderShell:最前面有「跳到主內容」連結,主內容可被聚焦', () => {
  for (const [lang, label] of [['zh', '跳到主內容'], ['en', 'Skip to main content']]) {
    const html = app.renderShell('tw', FIX, DUTY, lang);
    assert.ok(html.startsWith(`<div class="layout"><a class="skip" href="#view">${label}</a>`), lang);
    assert.ok(html.includes('<main id="view" tabindex="-1">'), lang);
  }
});

test('renderShell:導覽列每項都有完整可及名稱(含筆數)與短名稱;中英文皆然(AC-F12)', () => {
  const navOf = (html) => [...html.matchAll(/<a class="nav-item[^"]*" href="#([a-z0-9-]+)"[^>]*aria-label="([^"]+)"[^>]*>[\s\S]*?<span class="nav-short" aria-hidden="true">([^<]+)<\/span>/g)]
    .map((m) => [m[1], m[2], m[3]]);
  assert.deepEqual(navOf(shell('overview')), [['overview', '總覽', '總覽'], ['p1', 'P0/P1 情資,7 筆', 'P0/P1'],
    ['tw', '臺灣專區', '臺灣'], ['ot', 'OT/ICS 專區', 'OT'], ['dark', '暗網', '暗網'], ['msft', '微軟專區', '微軟'], ['sector', '監控群組', '群組'],
    ['archive', '封存', '封存'], ['sources', '來源健康', '來源']]);
  assert.deepEqual(navOf(app.renderShell('overview', FIX, DUTY, 'en')), [['overview', 'Overview', 'Overview'],
    ['p1', 'P0/P1 intel, 7 items', 'P0/P1'], ['tw', 'Taiwan', 'Taiwan'], ['ot', 'OT/ICS', 'OT'], ['dark', 'Dark web', 'Dark web'], ['msft', 'Microsoft', 'MSFT'],
    ['sector', 'Watch groups', 'Groups'], ['archive', 'Archive', 'Archive'],
    ['sources', 'Source health', 'Sources']]);
  assert.match(shell('overview', { items: [] }), /href="#p1" aria-label="P0\/P1 情資"/, '0 筆時名稱不帶筆數');
});

test('renderShell:頁首資料時間以臺北時間到分鐘顯示;無法解析時顯示 —(F-6)', () => {
  const t = (lang, d) => textContent(app.renderShell('overview', d, DUTY, lang));
  assert.ok(t('zh', { generatedAt: '2026-11-15T00:46:37+00:00' }).includes('資料時間 2026-11-15 08:46(臺北)'));
  assert.ok(t('en', { generatedAt: '2026-11-15T00:46:37+00:00' }).includes('Data as of 2026-11-15 08:46 (Taipei, UTC+8)'));
  assert.ok(t('zh', { generatedAt: 'garbage' }).includes('資料時間 —(臺北)'));
  assert.ok(!t('zh', { generatedAt: 'garbage' }).includes('garbage'));
});

// ── L7:語言切換與跳到主內容的整合 ─────────────────────────────────────────────────
function fakeWinL7(fetchImpl, { hash = '', storage, localStorageThrows = false, scrollY = 0 } = {}) {
  const ls = {};
  const mk = () => ({ ls: {}, addEventListener(t, f) { this.ls[t] = f; }, focused: 0, focus() { this.focused += 1; } });
  const parts = { '.retry': mk(), '.lang-toggle': mk(), '.skip': mk(), '#view': mk() };
  const el = { innerHTML: '', querySelectorAll: () => [], querySelector: (sel) => parts[sel] || null };
  const win = {
    el, parts, ls, fetches: 0, scrollY, scrolls: [],
    location: { hash },
    document: { getElementById: (id) => (id === 'app' ? el : null), documentElement: { lang: 'zh-Hant-TW' } },
    fetch: (...a) => { if (a[0] === RUN_STATUS_URL) return Promise.reject(new Error('404')); win.fetches += 1; return fetchImpl(...a); },
    addEventListener: (t, f) => { ls[t] = f; },
    scrollTo: (x, y) => { win.scrolls.push([x, y]); },
  };
  Object.defineProperty(win, 'localStorage', { get() { if (localStorageThrows) throw new Error('SecurityError'); return storage; } });
  return win;
}
const click = (w, sel) => { const ev = { prevented: 0, preventDefault() { this.prevented += 1; } }; w.parts[sel].ls.click(ev); return ev; };

test('start:依記住的語言繪製並設定 <html lang>;切換後寫入設定、保留分頁與暗網範圍、還原捲動位置', async () => {
  const s = memStorage({ dsvnext_lang: 'en' });
  const win = fakeWinL7(ok(FIX), { hash: '#dark-all', storage: s, scrollY: 480 });
  app.start(win);
  await tick();
  assert.equal(win.document.documentElement.lang, 'en');
  assert.ok(win.el.innerHTML.includes('Dark-web scope'));
  assert.deepEqual(cardIds(win.el.innerHTML), ['pend0', 'dwPlain', 'conflict', 'dwTw', 'dwHit']);
  click(win, '.lang-toggle');
  assert.equal(s.m.get('dsvnext_lang'), 'zh');
  assert.equal(win.document.documentElement.lang, 'zh-Hant-TW');
  assert.ok(win.el.innerHTML.includes('暗網範圍'));
  assert.deepEqual(cardIds(win.el.innerHTML), ['pend0', 'dwPlain', 'conflict', 'dwTw', 'dwHit'], '暗網範圍仍是全部');
  assert.equal(win.location.hash, '#dark-all');
  assert.deepEqual(win.scrolls.at(-1), [0, 480], '捲動位置還原');
  assert.equal(win.fetches, 1, '切換語言不重抓資料');
  win.location.hash = '#tw';
  win.ls.hashchange();
  assert.ok(win.el.innerHTML.includes('臺灣相關('), '之後切分頁維持新語言');
  click(win, '.lang-toggle');
  assert.ok(win.el.innerHTML.includes('Taiwan-related ('), '可以再切回來');
});

test('start:localStorage 拋例外時預設中文,仍可切換語言(只是不記住)', async () => {
  const win = fakeWinL7(ok(FIX), { localStorageThrows: true });
  app.start(win);
  await tick();
  assert.equal(win.document.documentElement.lang, 'zh-Hant-TW');
  click(win, '.lang-toggle');
  assert.equal(win.document.documentElement.lang, 'en');
  assert.ok(win.el.innerHTML.includes('Operations'));
});

test('start:錯誤畫面也能切換語言,重試鍵仍有效', async () => {
  let first = true;
  const win = fakeWinL7(() => (first ? (first = false, Promise.reject(new Error('x'))) : ok(FIX)()), { storage: memStorage() });
  app.start(win);
  await tick();
  assert.ok(win.el.innerHTML.includes('無法載入資料,請稍後重試。'));
  click(win, '.lang-toggle');
  assert.ok(win.el.innerHTML.includes('Could not load data. Please try again later.'));
  assert.ok(win.el.innerHTML.includes('>Retry</button>'));
  win.parts['.retry'].ls.click();
  await tick();
  assert.ok(win.el.innerHTML.includes('Operations'), '重試成功後以目前語言繪製');
});

test('start:「跳到主內容」把焦點移到 <main>,不改 hash、不重繪', async () => {
  const win = fakeWinL7(ok(FIX), { hash: '#p1', storage: memStorage() });
  app.start(win);
  await tick();
  const before = win.el.innerHTML;
  const ev = click(win, '.skip');
  assert.equal(ev.prevented, 1, '阻止預設的 hash 跳轉');
  assert.equal(win.parts['#view'].focused, 1);
  assert.equal(win.location.hash, '#p1');
  assert.equal(win.el.innerHTML, before);
});

test('start:列印前展開所有 Admiralty 晶片,列印後只關回原本關著的(AC-F11)', async () => {
  const chips = [{ open: false }, { open: true }, { open: false }];
  const win = fakeWinL7(ok(FIX), { storage: memStorage() });
  win.el.querySelectorAll = (sel) => (sel === 'details.adm' ? chips : []);
  app.start(win);
  await tick();
  assert.equal(typeof win.ls.beforeprint, 'function');
  win.ls.beforeprint();
  assert.deepEqual(chips.map((c) => c.open), [true, true, true]);
  win.ls.afterprint();
  assert.deepEqual(chips.map((c) => c.open), [false, true, false]);
  win.ls.afterprint();                                          // 重複觸發不出錯、不亂關
  assert.deepEqual(chips.map((c) => c.open), [false, true, false]);
});

// ── L9:CSS 結構(列印、減少動態效果、手機底部導覽、鍵盤焦點)──────────────────────
const CSS = fs.readFileSync(path.join(ROOT, 'docs', 'style.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
function cssBlock(css, head) {
  const i = css.indexOf(head);
  if (i < 0) return '';
  let depth = 0;
  for (let j = css.indexOf('{', i); j < css.length; j++) {
    if (css[j] === '{') depth++;
    if (css[j] === '}' && --depth === 0) return css.slice(i, j + 1);
  }
  return '';
}
const ruleOf = (block, sel) => (block.match(new RegExp(`(^|[},\\s])${sel.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*[,{][^}]*}`, 'm')) || [''])[0];

test('CSS:尊重「減少動態效果」,關掉動畫、轉場與平滑捲動(F-10)', () => {
  const b = cssBlock(CSS, '@media (prefers-reduced-motion: reduce)');
  assert.ok(b, '缺 prefers-reduced-motion 區塊');
  for (const decl of ['animation-duration', 'transition-duration', 'scroll-behavior: auto']) assert.ok(b.includes(decl), decl);
});

test('CSS:列印改淺色、隱藏導覽與裝飾、卡片不在中間斷頁(AC-F11)', () => {
  const b = cssBlock(CSS, '@media print');
  assert.ok(b, '缺 @media print 區塊');
  assert.match(b, /color-scheme:\s*light/);
  const hidden = b.match(/([^{}]+)\{[^}]*display:\s*none[^}]*\}/g) || [];
  const sels = hidden.join(' ');
  for (const sel of ['.side', '.mobile-head', '.lang-toggle', '.retry', '.scope', '.skip', '.hero-art', '.deputy img']) {
    assert.ok(sels.includes(sel), `列印要隱藏 ${sel}`);
  }
  assert.match(b, /\.card[^{]*\{[^}]*break-inside:\s*avoid/);
});

test('CSS:≤900px 導覽固定在底部、顯示短名稱、內容預留 safe-area(AC-F12)', () => {
  const b = cssBlock(CSS, '@media (max-width: 900px)');
  assert.ok(b);
  const side = ruleOf(b, '.side');
  assert.match(side, /position:\s*fixed/);
  assert.match(side, /bottom:\s*0/);
  assert.match(ruleOf(b, '.nav-label'), /display:\s*none/);
  assert.match(ruleOf(b, '.nav-short'), /display:\s*(block|inline|inline-block)/);
  assert.match(b, /padding-bottom:\s*calc\([^)]*env\(safe-area-inset-bottom\)/);
  assert.match(ruleOf(CSS, '.nav-short'), /display:\s*none/, '桌面不顯示短名稱');
});

test('CSS:≤900px 底部導覽可橫向捲動,每項有固定最小寬度,10 個分頁時短名稱也不會被擠掉(M4 第 12 張 D8)', () => {
  const b = cssBlock(CSS, '@media (max-width: 900px)');
  assert.match(ruleOf(b, '.side-nav'), /overflow-x:\s*auto/);
  assert.match(ruleOf(b, '.side-nav'), /position:\s*relative/, 'app.js 以導覽列為基準算目前分頁的位置(D10)');
  const item = ruleOf(b, '.nav-item');
  assert.match(item, /flex:\s*1 0 auto/, '放得下時撐滿、放不下時不縮小(可縮小時 10 項在 360px 寬只剩 36px)');
  assert.match(item, /min-width:\s*(\d+)px/);
  assert.ok(Number(item.match(/min-width:\s*(\d+)px/)[1]) >= 56, '至少 56px,放得下四個字的短名稱');
  assert.doesNotMatch(item, /min-width:\s*0[;\s]/);
});

test('CSS:連結、summary、按鈕都有 :focus-visible 外框;跳到主內容平時隱藏、聚焦時出現', () => {
  for (const sel of ['a:focus-visible', 'summary:focus-visible', 'button:focus-visible']) assert.ok(CSS.includes(sel), sel);
  assert.match(ruleOf(CSS, '.skip'), /position:\s*absolute/);
  assert.ok(/\.skip:focus[^{]*\{[^}]*(left|top|transform)/.test(CSS), '聚焦時移到可見位置');
});

test('CSS:列印時為深色背景設計的淺色文字改成深色,印在白紙上看得見(AC-F11)', () => {
  const b = cssBlock(CSS, '@media print');
  const darkRule = (b.match(/([^{}]+)\{[^}]*color:\s*#000\s*!important[^}]*\}/g) || []).join(' ');
  for (const sel of ['.notice', '.adm summary', 'span.adm', '.watch', '.retracted', '.kicker', '.pending', '.rule', '.generated', '.meta']) {
    assert.ok(darkRule.includes(sel), `列印要把 ${sel} 改深色`);
  }
});

test('CSS:OT 研究資源與微軟說明列印時改深色;連結只印名稱,不印網址(M4 第 12 張 D9)', () => {
  const b = cssBlock(CSS, '@media print');
  // 逐條規則:選擇器清單裡要有這個選擇器本身(不是子字串),且同一條規則把文字改成 #000(審查 S2)
  const darkSelectors = new Set([...b.matchAll(/([^{}]+)\{([^}]*)\}/g)].filter((m) => /color:\s*#000\s*!important/.test(m[2]))
    .flatMap((m) => m[1].split(',').map((x) => x.trim().replace(/\s+/g, ' '))));
  for (const sel of ['.ref-desc', '.refs .auto', '.ot-refs .note', '.msft-note p', '.refs a']) assert.ok(darkSelectors.has(sel), `列印要把 ${sel} 改深色`);
  assert.ok(!darkSelectors.has('.refs'), '前提:比對的是完整選擇器,不是子字串');
  assert.doesNotMatch(CSS, /attr\(\s*href\s*\)/, '不以 attr(href) 印出網址');
  for (const sel of ['.ot-refs', '.msft-note', '.refs', '.ref-desc', '.meta.vuln']) assert.ok(ruleOf(CSS, sel), `${sel} 有樣式`);
});

test('CSS:列印時健康表不捲動(不印出捲軸)、衍生狀態用深色', () => {
  const b = cssBlock(CSS, '@media print');
  assert.match(ruleOf(b, '.health'), /overflow:\s*visible/);
  assert.match(ruleOf(b, '.status.der'), /color:\s*#[0-5]/);
});

// ── 第 27 張審查 ────────────────────────────────────────────────────────────────
test('start:切換語言後焦點回到切換鈕,使用者展開的 Admiralty 晶片維持展開', async () => {
  const win = fakeWinL7(ok(FIX), { hash: '#p1', storage: memStorage() });
  let chips = [];
  let html = '';
  Object.defineProperty(win.el, 'innerHTML', {                    // 重繪時產生一組新的、全部收合的晶片
    get: () => html,
    set: (v) => { html = v; chips = [{ open: false }, { open: false }, { open: false }]; },
  });
  win.el.querySelectorAll = (sel) => (sel === 'details.adm' ? chips : []);
  app.start(win);
  await tick();
  chips[1].open = true;                                          // 使用者點開第二張卡的晶片
  click(win, '.lang-toggle');
  assert.deepEqual(chips.map((c) => c.open), [false, true, false]);
  assert.equal(win.parts['.lang-toggle'].focused, 1, '焦點回到切換鈕');
});

test('語言切換鈕:可及名稱包含可見文字(WCAG 2.5.3,語音操控叫得到)', () => {
  for (const lang of ['zh', 'en']) {
    const m = app.renderShell('p1', FIX, DUTY, lang).match(/<button type="button" class="lang-toggle"[^>]*aria-label="([^"]+)">([^<]+)<\/button>/);
    assert.ok(m, lang);
    assert.ok(m[1].includes(m[2]), `${lang}:「${m[1]}」要包含「${m[2]}」`);
  }
});

test('STR:值不含 HTML 特殊字元 < > & ",未跳脫插入文字或屬性都安全', () => {
  for (const lang of ['zh', 'en']) {
    for (const [k, v] of Object.entries(app.STR[lang])) assert.ok(!/[<>&"]/.test(v), `${lang}.${k}: ${v}`);
  }
});

test('fmt:每個呼叫端給的佔位與中英文範本的佔位完全一致;有佔位的範本一定經 fmt 使用', () => {
  const src = fs.readFileSync(path.join(ROOT, 'docs', 'app.js'), 'utf8');
  // 只取「鍵名:」,參數值裡的逗號、巢狀大括號不影響
  const calls = [...src.matchAll(/fmt\(s\.(\w+), \{([^}]*)/g)]
    .map((m) => [m[1], [...m[2].matchAll(/(?:^|,)\s*(\w+)\s*:/g)].map((k) => k[1]).sort()]);
  assert.ok(calls.length >= 10, '前提:找得到 fmt 呼叫');
  const holes = (t) => [...new Set([...t.matchAll(/\{(\w+)\}/g)].map((m) => m[1]))].sort();
  for (const [key, given] of calls) {
    for (const lang of ['zh', 'en']) assert.deepEqual(holes(app.STR[lang][key]), given, `${lang}.${key}`);
  }
  const used = new Set(calls.map((c) => c[0]));
  for (const [k, v] of Object.entries(app.STR.zh)) if (holes(v).length) assert.ok(used.has(k), `${k} 有佔位卻沒有經 fmt`);
});

test('CSS:信心線型 已證實實線、可能點線、未核實虛線,關掉顏色仍可分辨(第 25 張驗收、F-7)', () => {
  const style = (cls) => (ruleOf(CSS, `.conf.conf-${cls}`).match(/border-style:\s*(\w+)/) || [])[1];
  assert.deepEqual(['confirmed', 'credible', 'unverified'].map(style), ['solid', 'dotted', 'dashed']);
  assert.equal(new Set(['confirmed', 'credible', 'unverified'].map(style)).size, 3, '三種線型互不相同');
});

// 群組分頁(§9.1 sector、F-8、F-15;M2 第 10 張決議 D5):群組成員 = 命中該群組公司或 sectors 含該群組,且不是產品漏洞
test('groupItems:命中公司或 sectors 屬於該群組、排除 vuln;🔥 最前,再來帶 ransom 的 P0/P1,其餘照 sortItems', () => {
  const co = (sector) => [{ sector, id: sector + '-co', zh: '公司', en: 'Co' }];
  const items = [
    { id: 'p2', priority: 'P2', date: '2026-11-18T00:00:00Z', tags: [], matchedCompanies: co('a') },
    { id: 'p0', priority: 'P0', date: '2026-11-10T00:00:00Z', tags: [], sectors: ['a'] },
    { id: 'p1ransom', priority: 'P1', date: '2026-11-01T00:00:00Z', tags: ['ransom'], matchedCompanies: co('a') },
    { id: 'fire', priority: 'P0', date: '2026-10-01T00:00:00Z', tags: ['ransom'], independentConfirmation: true, matchedCompanies: co('a') },
    { id: 'p2ransom', priority: 'P2', date: '2026-11-19T00:00:00Z', tags: ['ransom'], sectors: ['a'] },
    { id: 'vuln', priority: 'P0', date: '2026-11-19T00:00:00Z', tags: ['vuln'], matchedCompanies: co('a') },
    { id: 'other', priority: 'P0', date: '2026-11-19T00:00:00Z', tags: [], matchedCompanies: co('b'), sectors: ['b'] },
    { id: 'p0ransom', priority: 'P0', date: '2026-11-02T00:00:00Z', tags: ['ransom'], sectors: ['a', 'b'] },
    null, 'x',
  ];
  assert.deepEqual(app.groupItems(items, 'a').map((i) => i.id), ['fire', 'p0ransom', 'p1ransom', 'p0', 'p2ransom', 'p2']);
  assert.deepEqual(app.groupItems(items, 'b').map((i) => i.id), ['p0ransom', 'other'], '同一則可屬多個群組');
  assert.deepEqual(app.groupItems(items, 'c'), []);
  for (const v of [undefined, null, {}, 'x']) assert.deepEqual(app.groupItems(v, 'a'), []);
  assert.deepEqual(app.groupItems([{ id: 'odd', matchedCompanies: [null, 'a', { sector: 'a' }], sectors: 'a' }], 'a').map((i) => i.id), ['odd'],
    '非物件的命中列略過,sectors 不是陣列時不看');
});

// 群組分頁本體(§9.1 sector、F-15;M2 第 10 張決議 D1～D7)。段落以 class 切開,各段只看自己的卡片
const sectionsOf = (html, cls) => html.split('<section class="' + cls + '">').slice(1).map((x) => x.split('</section>')[0]);

test('sector:三個群組各一段,KPI 磚附走勢、監控範圍列子產業與公司、清單卡片標出子產業', () => {
  const html = app.renderView('sector', FIX, DUTY);
  assertSafeHtml(html, VIEW_OPTS);
  const groups = sectionsOf(html, 'group');
  assert.deepEqual(groups.map((g) => textContent(g.split('</h2>')[0])), ['電子五哥', '半導體(臺灣上市櫃)', '電子製造(臺灣上市櫃)']);
  assert.deepEqual(groups.map(cardIds), [['dwHit'], ['twHigh'], ['grpRansom']]);
  assert.deepEqual(groups.map((g) => (g.match(/class="spark"/g) || []).length), [1, 1, 1], '每段一塊 KPI 磚附走勢');
  const [big5, semi, ems] = groups.map(textContent);
  assert.ok(big5.includes('近 30 天事件電子五哥 1') && ems.includes('電子製造(臺灣上市櫃) 1') && semi.includes('半導體(臺灣上市櫃) 0'),
    'KPI 磚標籤是群組名稱(F-15),上方是時間窗');
  assert.deepEqual(groups.map((g) => (g.match(/<details class="trend-table">/g) || []).length), [1, 1, 1], '每段的走勢有表格檢視');
  assert.ok(textContent(groups[0].split('<details class="trend-table">')[1]).startsWith('以表格檢視日期電子五哥'));
  assert.ok(!big5.includes('子產業'), '沒有子產業的群組不列子產業');
  assert.ok(big5.includes('公司:廣達電腦、仁寶電腦、緯創資通、英業達、和碩聯合科技') && big5.includes('共 5 家'));
  assert.ok(semi.includes('子產業:晶圓代工、IC 設計、封裝測試、記憶體、設備／材料') && semi.includes('共 18 家'));
  assert.ok(semi.includes('監控名單:台積電（晶圓代工）'), '卡片在命中公司旁標子產業');
  assert.ok(ems.includes('監控名單:光寶科技（EMS／ODM）'));
  const en = sectionsOf(app.renderView('sector', FIX, DUTY, 'en'), 'group').map(textContent);
  assert.ok(en[1].includes('Subsectors: Foundry, IC Design') && en[1].includes('18 companies') && en[1].includes('TSMC (Foundry)'));
  assert.ok(en[0].includes('Coverage') && en[0].includes('Incidents, last 30 daysBig Five ODMs 1'));
});

test('sector:勒索面板先列已確認、待驗證另列一段;廠商產品漏洞另列;其他分頁的卡片不標子產業', () => {
  const html = app.renderView('sector', FIX, DUTY);
  const [ransom] = sectionsOf(html, 'ransom-panel');
  const [firm, pending] = ransom.split('<h3 class="pending-head">');
  assert.deepEqual([cardIds(firm), cardIds(pending)], [['grpRansom'], ['dwHit']]);
  assert.ok(textContent(pending).startsWith('待驗證宣稱'));
  assert.deepEqual(cardIds(sectionsOf(html, 'watch-vuln')[0]), ['grpVuln']);
  assert.ok(textContent(html).includes(app.STR.zh.claimNotice), 'leak site 宣稱提示(F-14)');
  assert.ok(textContent(view('tw')).includes('監控名單:台積電') && !textContent(view('tw')).includes('台積電（晶圓代工）'));
});

test('sector:沒有任何相關項目時,每一區都顯示空狀態', () => {
  const text = textContent(app.renderView('sector', { ...FIX, items: [] }, DUTY));
  assert.equal(text.split('目前沒有此群組的相關情資').length - 1, 3);
  for (const s of ['目前沒有監控群組的勒索事件', '目前沒有監控名單廠商的產品漏洞']) assert.ok(text.includes(s), s);
});

test('sector:名單只有一個群組或有五個群組時,段落數等於群組數且沒有預設群組字樣(F-15)', () => {
  const five = [1, 2, 3, 4, 5].map((n) => ({ id: 'g' + n, kpiKey: 'k' + n, zh: '群組' + n, en: 'Group ' + n, subsectors: [], companies: 1,
    members: [{ id: 'm' + n, zh: '公司' + n, en: 'Co ' + n }] }));
  for (const [meta, want] of [[BANK_DATA.watchlistMeta, ['銀行業']], [five, five.map((g) => g.zh)]]) {
    const html = app.renderView('sector', { ...FIX, watchlistMeta: meta }, DUTY);
    assertSafeHtml(html, VIEW_OPTS);
    assert.deepEqual(sectionsOf(html, 'group').map((g) => textContent(g.split('</h2>')[0])), want);
    const text = textContent(html);
    for (const name of DEFAULT_GROUP_NAMES) assert.ok(!text.includes(name), name);
  }
});

test('sector:watchlistMeta 形狀錯誤時不壞;沒有可用群組時說明名單沒有群組', () => {
  for (const meta of [undefined, null, {}, 'x', [], [null, 'x', 5, { id: 7 }, { zh: '沒有 id' }]]) {
    const html = app.renderView('sector', { ...FIX, watchlistMeta: meta }, DUTY);
    assertSafeHtml(html, VIEW_OPTS);
    assert.equal(sectionsOf(html, 'group').length, 0, JSON.stringify(meta));
    assert.ok(textContent(html).includes('監控名單沒有群組'), JSON.stringify(meta));
  }
  const odd = app.renderView('sector', { ...FIX, watchlistMeta: [{ id: 'big5', subsectors: 'x', members: {}, companies: 'x' }] }, DUTY);
  assert.deepEqual(sectionsOf(odd, 'group').map((g) => textContent(g.split('</h2>')[0])), ['big5'], '沒有名稱時退回 id');
  assert.ok(!textContent(odd).includes('共 x 家'), '家數不是數字時不顯示');
});

test('overview:分區磚有「監控群組」,連到 #sector,值是任一群組清單內的項目數(去重)', () => {
  const html = view('overview');
  assert.ok(html.includes('<a href="#sector"><span>監控群組</span> <strong>3</strong></a>'));
  const twoGroups = { ...FIX, items: [{ id: 'x', priority: 'P2', tags: [], sectors: ['big5', 'semiconductor'] }] };
  assert.ok(view('overview', twoGroups).includes('<a href="#sector"><span>監控群組</span> <strong>1</strong></a>'));
});

test('sector:勒索面板只收 P0/P1 或有 claimStatus 的勒索項目;信心未核實者即使不是宣稱也列待驗證', () => {
  const g = (id, extra) => ({ id, priority: 'P2', date: '2026-11-10T00:00:00Z', tags: ['ransom'], confidence: 'credible', sectors: ['big5'], ...extra });
  const items = [g('p2plain'), g('p3claim', { priority: 'P3', claimStatus: 'Unverified-CompanySpecific', unverifiedClaim: true }),
    g('p1unv', { priority: 'P1', confidence: 'unverified', unverifiedClaim: false }), g('p0firm', { priority: 'P0' })];
  const [ransom] = sectionsOf(app.renderView('sector', { ...FIX, items }, DUTY), 'ransom-panel');
  const [firm, pending] = ransom.split('<h3 class="pending-head">');
  assert.deepEqual([cardIds(firm), cardIds(pending)], [['p0firm'], ['p1unv', 'p3claim']]);
});

test('sector:子產業標籤依「群組＋子產業」查,不同群組同 id 的子產業各用自己的名稱', () => {
  const meta = [{ id: 'a', kpiKey: 'ka', zh: '甲', en: 'A', subsectors: [{ id: 'x', zh: '甲子產業', en: 'A sub' }] },
    { id: 'b', kpiKey: 'kb', zh: '乙', en: 'B', subsectors: [{ id: 'x', zh: '乙子產業', en: 'B sub' }] }];
  const items = [{ id: 'hit', priority: 'P2', tags: [], matchedCompanies: [{ sector: 'b', sub: 'x', id: 'c', zh: '某公司', en: 'Co' }] }];
  const text = textContent(app.renderView('sector', { ...FIX, watchlistMeta: meta, items }, DUTY));
  assert.ok(text.includes('監控名單:某公司（乙子產業）') && !text.includes('甲子產業）'));
});

test('sector:勒索面板已確認段也是 🔥 最前;廠商產品漏洞只看有沒有命中列(決議 D7)', () => {
  const g = (id, extra) => ({ id, date: '2026-11-10T00:00:00Z', tags: ['ransom'], confidence: 'confirmed', sectors: ['big5'], ...extra });
  const items = [g('p0', { priority: 'P0', date: '2026-11-18T00:00:00Z' }), g('fire', { priority: 'P0', independentConfirmation: true }),
    { id: 'nameless', priority: 'P3', tags: ['vuln'], matchedCompanies: [{ sector: 'big5' }] }, { id: 'nohit', priority: 'P3', tags: ['vuln'], matchedCompanies: [] }];
  const html = app.renderView('sector', { ...FIX, items }, DUTY);
  assert.deepEqual(cardIds(sectionsOf(html, 'ransom-panel')[0]), ['fire', 'p0']);
  assert.deepEqual(cardIds(sectionsOf(html, 'watch-vuln')[0]), ['nameless']);
});

// ── M2 第 14 張:封存分頁(§9.1 archive、F-3)──────────────────────────────
test('route:#archive 與 #archive/YYYY-MM 都是封存分頁;格式不對的月份退回封存分頁、不帶月份', () => {
  assert.equal(app.route('#archive'), 'archive');
  assert.equal(app.route('#archive/2026-10'), 'archive');
  assert.equal(app.archiveMonth('#archive/2026-10'), '2026-10');
  for (const h of ['#archive', '#archive/', '#archive/2026-13', '#archive/2026-1', '#archive/x', '#archive/2026-10<b>',
    '#archive/２０２６-10', '#archive/2026-10/extra', '#archive/2026-00']) {
    assert.equal(app.route(h), 'archive', JSON.stringify(h));
    assert.equal(app.archiveMonth(h), null, JSON.stringify(h));
  }
  for (const h of ['#archives', '#archive2026-10', '#ARCHIVE', '#sources/2026-10']) {
    assert.equal(app.route(h), 'overview', JSON.stringify(h));
    assert.equal(app.archiveMonth(h), null, JSON.stringify(h));
  }
});

// 封存狀態(start() 持有,分頁繪製是純函式):index 是 archive/index.json;months 是各月的讀取結果
const ARCH_ITEMS = FIX.items.slice(0, 6);
function archState(over = {}) {
  return { index: { months: [{ month: '2026-10', count: 3 }, { month: '2026-11', count: ARCH_ITEMS.length }] }, indexFailed: false,
    month: null, months: { '2026-11': { items: ARCH_ITEMS } }, prio: ['P0', 'P1', 'P2', 'P3'], conf: 'all', limit: 50, ...over };
}
const archView = (arch, lang) => app.renderView('archive', FIX, DUTY, lang, arch);
test('封存分頁:月份由新到舊列出筆數並連到 #archive/YYYY-MM;沒選月份時看最新月份,卡片依 sortItems 排序', () => {
  const html = archView(archState());
  assertSafeHtml(html, VIEW_OPTS);
  const months = [...html.matchAll(/<a class="arch-month( active)?" href="#archive\/([0-9-]+)"( aria-current="page")?>([^<]*)<span class="cnt">(\d+)<\/span><\/a>/g)]
    .map((m) => [m[2], !!m[1], !!m[3], m[4], m[5]]);
  assert.deepEqual(months, [['2026-11', true, true, '2026-11', String(ARCH_ITEMS.length)], ['2026-10', false, false, '2026-10', '3']]);
  // 手算:P0 依時間新到舊(fire0 02:00、pend0 01:00);P1 p1new 最新,p1a/p1b 同時刻依 id,retr1 最舊
  assert.deepEqual(cardIds(html), ['fire0', 'pend0', 'p1new', 'p1a', 'p1b', 'retr1']);
  assert.ok(textContent(html).includes(`2026-11:顯示 ${ARCH_ITEMS.length} 筆,共 ${ARCH_ITEMS.length} 筆`), textContent(html));
});

test('封存分頁:索引或月份讀取中、讀取失敗(附重試鈕)、月份不在索引、沒有封存時各有訊息,不畫卡片', () => {
  const t = (arch) => textContent(archView(arch));
  const retry = (which) => `<button type="button" class="arch-retry" data-arch-retry="${which}">重試</button>`;
  const cases = [
    [archState({ index: null }), '封存索引載入中…', null],
    [archState({ index: null, indexFailed: true }), '封存索引載入失敗,請重試。', 'index'],
    [archState({ months: {} }), '2026-11 封存載入中…', null],
    [archState({ months: { '2026-11': { loading: true } } }), '2026-11 封存載入中…', null],
    [archState({ months: { '2026-11': { failed: true } } }), '2026-11 封存載入失敗,請重試。', 'month'],
    [archState({ month: '2026-12' }), '封存索引裡沒有 2026-12。', null],
    [archState({ index: { months: [] } }), '目前沒有封存。', null],
  ];
  for (const [arch, message, which] of cases) {
    const html = archView(arch);
    assertSafeHtml(html, VIEW_OPTS);
    assert.ok(t(arch).includes(message), message);
    assert.deepEqual(cardIds(html), [], message);
    assert.equal(html.includes('class="arch-retry"'), which !== null, message);
    if (which) assert.ok(html.includes(retry(which)), message);
  }
});

test('封存分頁:選了索引裡較舊的月份就畫那個月;格式不對的索引月份與筆數不進畫面', () => {
  const html = archView(archState({ month: '2026-10', months: { '2026-10': { items: [FIX.items[0]] } } }));
  assert.match(html, /<a class="arch-month active" href="#archive\/2026-10" aria-current="page">/);
  assert.deepEqual(cardIds(html), [FIX.items[0].id]);
  const odd = archView(archState({ index: { months: [{ month: '2026-11', count: -1 }, { month: '<b>x</b>', count: 2 }, { month: '2026-13', count: 1 },
    { month: '2026-11', count: 9 }, 'x', null] } }));
  assertSafeHtml(odd, VIEW_OPTS);
  assert.deepEqual([...odd.matchAll(/href="#archive\/([^"]+)"/g)].map((m) => m[1]), ['2026-11'], '只留合法、不重複的月份');
  assert.ok(odd.includes('2026-11<span class="cnt">—</span>'), '筆數不是非負整數時顯示 —');
});

test('封存分頁:優先序(多選)與信心(單選)篩選按鈕標示目前狀態;篩選後才排序、計數', () => {
  const items = [{ id: 'a', priority: 'P0', confidence: 'confirmed', title: 'a', date: '2026-11-01' },
    { id: 'b', priority: 'P2', confidence: 'credible', title: 'b', date: '2026-11-02' },
    { id: 'c', priority: 'P2', confidence: 'confirmed', title: 'c', date: '2026-11-03' },
    { id: 'd', priority: 'P3', confidence: 'unverified', title: 'd', date: '2026-11-04' }];
  const html = archView(archState({ months: { '2026-11': { items } }, prio: ['P0', 'P2'], conf: 'confirmed' }));
  assertSafeHtml(html, VIEW_OPTS);
  const pressed = (attr) => [...html.matchAll(new RegExp(`data-${attr}="([^"]+)" aria-pressed="(true|false)"`, 'g'))].map((m) => [m[1], m[2] === 'true']);
  assert.deepEqual(pressed('arch-prio'), [['P0', true], ['P1', false], ['P2', true], ['P3', false]]);
  assert.deepEqual(pressed('arch-conf'), [['all', false], ['confirmed', true], ['credible', false], ['unverified', false]]);
  assert.deepEqual(cardIds(html), ['a', 'c']);
  assert.ok(textContent(html).includes('2026-11:顯示 2 筆,共 2 筆'));
  assert.ok(textContent(html).includes('全部') && textContent(html).includes('已證實'), '信心按鈕有文字標籤');
});

test('封存分頁:先顯示 limit 筆,超過時有「顯示更多」鈕', () => {
  const items = Array.from({ length: 53 }, (_, n) => ({ id: `i${String(n).padStart(2, '0')}`, priority: 'P3', title: 't', date: '2026-11-01' }));
  const first = archView(archState({ months: { '2026-11': { items } } }));
  assert.equal(cardIds(first).length, 50);
  assert.ok(first.includes('<button type="button" class="arch-more">顯示更多</button>'));
  assert.ok(textContent(first).includes('2026-11:顯示 50 筆,共 53 筆'));
  const all = archView(archState({ months: { '2026-11': { items } }, limit: 100 }));
  assert.equal(cardIds(all).length, 53);
  assert.ok(!all.includes('arch-more'));
});

// start() 的封存流程:假 DOM 從 innerHTML 找出按鈕(依 class 與 data-* 屬性),點擊即呼叫綁定的處理函式
function archWin(routes, { hash = '#archive', storage = memStorage() } = {}) {
  const el = { innerHTML: '' };
  let seen = null;
  const fresh = () => { if (el.innerHTML !== seen) { seen = el.innerHTML; el.bound = {}; } };   // 重繪後的按鈕是新的
  const buttons = (cls) => (fresh(), [...el.innerHTML.matchAll(new RegExp(`<button type="button" class="${cls}[^"]*"([^>]*)>`, 'g'))].map((m) => {
    const dataset = {};
    for (const [, k, v] of m[1].matchAll(/data-([a-z-]+)="([^"]*)"/g)) dataset[k.replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v;
    const b = { dataset, ls: {}, addEventListener(t, f) { this.ls[t] = f; }, focus() { el.focused = { cls, dataset }; } };
    (el.bound[cls] = el.bound[cls] || []).push(b);
    return b;
  }));
  el.querySelectorAll = (sel) => (sel === 'img' ? [] : buttons(sel.replace(/^\./, '')));
  el.querySelector = (sel) => (sel === '.retry' && el.innerHTML.includes('class="retry"') ? buttons('retry')[0] : (fresh(), null));
  el.bound = {};
  const win = {
    el, requests: [], winLs: {}, location: { hash },
    document: { getElementById: (id) => (id === 'app' ? el : null) },
    fetch: (url, opts) => { win.requests.push([url, opts]); const r = routes[url]; return typeof r === 'function' ? r() : r === undefined ? Promise.reject(new Error('404')) : Promise.resolve({ ok: true, json: () => Promise.resolve(r) }); },
    addEventListener: (t, f) => { win.winLs[t] = f; }, scrollTo: () => {},
  };
  return win;
}
const press = (win, cls, pick = () => true) => { const b = (win.el.bound[cls] || []).find((x) => pick(x.dataset)); assert.ok(b, `找不到 ${cls}`); b.ls.click(); };
const ARCH_INDEX = { months: [{ month: '2026-10', count: 1 }, { month: '2026-11', count: 2 }], updatedAt: '2026-11-21T08:00:00+08:00' };
const monthFile = (...items) => ({ items: Object.fromEntries(items.map((i) => [i.id, i])) });
const ARCH_ROUTES = () => ({ 'data/latest.json': FIX, 'data/archive/index.json': ARCH_INDEX,
  'data/archive/2026-11.json': monthFile(FIX.items[0], FIX.items[1]), 'data/archive/2026-10.json': monthFile(FIX.items[2]) });
const fetched = (win) => win.requests.map((r) => r[0]).filter((u) => u !== RUN_STATUS_URL);   // 主資料與封存的請求;run-status 另計

test('start:進入封存分頁才抓索引與最新月份(no-cache);讀過的月份與索引再進來不重抓', async () => {
  const win = archWin(ARCH_ROUTES(), { hash: '#overview' });
  app.start(win);
  await tick();
  assert.deepEqual(fetched(win), ['data/latest.json'], '其他分頁不抓封存');
  win.location.hash = '#archive';
  win.winLs.hashchange();
  await tick(); await tick();
  assert.deepEqual(fetched(win), ['data/latest.json', 'data/archive/index.json', 'data/archive/2026-11.json']);
  assert.ok(win.requests.slice(1).every((r) => r[1] && r[1].cache === 'no-cache'));
  assert.deepEqual(cardIds(win.el.innerHTML), ['fire0', 'pend0']);
  win.location.hash = '#p1'; win.winLs.hashchange();
  win.location.hash = '#archive'; win.winLs.hashchange();
  await tick();
  assert.equal(fetched(win).length, 3, '成功的結果有快取');
  win.location.hash = '#archive/2026-10'; win.winLs.hashchange();
  await tick();
  assert.deepEqual(fetched(win).slice(3), ['data/archive/2026-10.json']);
  assert.deepEqual(cardIds(win.el.innerHTML), [FIX.items[2].id]);
});

test('start:月份或索引讀取失敗時顯示錯誤與重試鈕;重試重新請求,失敗不快取(離開再回來也會重抓)(F-3、AC-F04)', async () => {
  for (const [url, which] of [['data/archive/2026-11.json', 'month'], ['data/archive/index.json', 'index']]) {
    const routes = ARCH_ROUTES(), good = routes[url];
    let fails = 2;
    routes[url] = () => (fails-- > 0 ? Promise.resolve({ ok: false, status: 503, json: () => Promise.resolve({}) })
      : Promise.resolve({ ok: true, json: () => Promise.resolve(good) }));
    const win = archWin(routes);
    app.start(win);
    await tick(); await tick(); await tick();
    const count = () => fetched(win).filter((u) => u === url).length;
    assert.equal(count(), 1, which);
    assert.ok(win.el.innerHTML.includes(`data-arch-retry="${which}"`), which);
    assert.deepEqual(cardIds(win.el.innerHTML), [], which);
    press(win, 'arch-retry');                                        // 第一次重試:還是失敗
    await tick(); await tick(); await tick();
    assert.equal(count(), 2, which);
    assert.ok(win.el.innerHTML.includes(`data-arch-retry="${which}"`), which);
    win.location.hash = '#p1'; win.winLs.hashchange();
    win.location.hash = '#archive'; win.winLs.hashchange();          // 離開再回來:失敗沒有快取,重新請求(這次成功)
    await tick(); await tick(); await tick();
    assert.equal(count(), 3, which);
    assert.ok(!win.el.innerHTML.includes('arch-retry'), which);
    assert.equal(cardIds(win.el.innerHTML).length, 2, which);
  }
});

test('start:篩選鈕切換優先序與信心、「顯示更多」每次加 50 筆;換月份時筆數重設;都不重抓', async () => {
  const many = Array.from({ length: 120 }, (_, n) => ({ id: `m${String(n).padStart(3, '0')}`, priority: n % 2 ? 'P3' : 'P2',
    confidence: n % 3 ? 'credible' : 'confirmed', title: 't', date: '2026-11-01' }));
  const routes = { ...ARCH_ROUTES(), 'data/archive/2026-11.json': monthFile(...many) };
  const win = archWin(routes);
  app.start(win);
  await tick(); await tick(); await tick();
  const n = () => cardIds(win.el.innerHTML).length;
  assert.equal(n(), 50);
  press(win, 'arch-more'); assert.equal(n(), 100);
  press(win, 'arch-more'); assert.equal(n(), 120);
  press(win, 'arch-prio', (d) => d.archPrio === 'P3');            // 取消 P3:只剩 P2 的 60 筆
  assert.ok(cardIds(win.el.innerHTML).every((id) => Number(id.slice(1)) % 2 === 0));
  assert.equal(n(), 60);
  press(win, 'arch-conf', (d) => d.archConf === 'confirmed');     // P2 且已證實
  assert.ok(cardIds(win.el.innerHTML).every((id) => Number(id.slice(1)) % 6 === 0));
  assert.equal(n(), 20);
  press(win, 'arch-prio', (d) => d.archPrio === 'P3');            // 再按一次 P3:加回
  assert.equal(n(), 40);
  const before = win.requests.length;
  win.location.hash = '#archive/2026-10'; win.winLs.hashchange();
  await tick();
  win.location.hash = '#archive/2026-11'; win.winLs.hashchange();
  assert.equal(n(), 40, '篩選保留;筆數上限重設為 50(40 筆未達上限)');
  press(win, 'arch-conf', (d) => d.archConf === 'all');
  assert.equal(n(), 50, '換過月份後,上限回到 50');
  assert.equal(win.requests.length, before + 1, '只多抓了 2026-10');
});

test('start:主資料載入失敗時封存分頁照常抓索引與月份並畫出卡片,頁首仍有錯誤橫幅(決議 Q3)', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': () => Promise.reject(new Error('down')) };
  const win = archWin(routes);
  app.start(win);
  await tick(); await tick(); await tick();
  assert.ok(win.el.innerHTML.includes('<div class="error-banner" role="alert">'), '頁首有錯誤橫幅');
  assert.deepEqual(cardIds(win.el.innerHTML), ['fire0', 'pend0']);
  win.location.hash = '#p1'; win.winLs.hashchange();
  assert.ok(isError(win.el.innerHTML), '其他分頁照舊只顯示載入失敗');
});

test('start:索引裡沒有的月份不去抓,直接說明;優先序全部取消時回到全選', async () => {
  const win = archWin(ARCH_ROUTES(), { hash: '#archive/2026-12' });
  app.start(win);
  await tick(); await tick(); await tick();
  assert.deepEqual(fetched(win), ['data/latest.json', 'data/archive/index.json']);
  assert.ok(textContent(win.el.innerHTML).includes('封存索引裡沒有 2026-12。'));
  win.location.hash = '#archive'; win.winLs.hashchange();
  await tick(); await tick();
  for (const p of ['P0', 'P1', 'P2', 'P3']) press(win, 'arch-prio', (d) => d.archPrio === p);
  assert.deepEqual([...win.el.innerHTML.matchAll(/data-arch-prio="(P\d)" aria-pressed="true"/g)].map((m) => m[1]), ['P0', 'P1', 'P2', 'P3']);
  assert.equal(cardIds(win.el.innerHTML).length, 2);
});

test('start:月份讀完時已經離開封存分頁,就不重繪目前的分頁', async () => {
  let release;
  const routes = { ...ARCH_ROUTES(), 'data/archive/2026-11.json': () => new Promise((r) => { release = r; }) };
  const win = archWin(routes);
  app.start(win);
  await tick(); await tick();
  assert.ok(release, '前提:月份請求已發出');
  win.location.hash = '#p1'; win.winLs.hashchange();
  let html = win.el.innerHTML, writes = 0;                       // 同一分頁重繪的字串相同,改數寫入次數(重繪會收起展開的晶片)
  Object.defineProperty(win.el, 'innerHTML', { get: () => html, set: (v) => { writes += 1; html = v; }, configurable: true });
  release({ ok: true, json: () => Promise.resolve(monthFile(FIX.items[0])) });
  await tick(); await tick();
  assert.equal(writes, 0);
  win.location.hash = '#archive'; win.winLs.hashchange();
  assert.deepEqual(cardIds(win.el.innerHTML), [FIX.items[0].id], '結果有存下來,回來時直接畫');
});

test('start:月份檔 items 不是物件、索引 months 不是陣列時算讀取失敗,不快取、可重試(F-3、AC-F04)', async () => {
  for (const [url, bad, which] of [['data/archive/2026-11.json', { items: ['x'] }, 'month'], ['data/archive/2026-11.json', 'x', 'month'],
    ['data/archive/index.json', { months: {} }, 'index'], ['data/archive/index.json', null, 'index']]) {
    const routes = ARCH_ROUTES(), good = routes[url];
    let first = true;
    routes[url] = () => Promise.resolve({ ok: true, json: () => Promise.resolve(first ? (first = false, bad) : good) });
    const win = archWin(routes);
    app.start(win);
    await tick(); await tick(); await tick();
    assert.ok(win.el.innerHTML.includes(`data-arch-retry="${which}"`), `${which} ${JSON.stringify(bad)}`);
    press(win, 'arch-retry');
    await tick(); await tick(); await tick();
    assert.equal(cardIds(win.el.innerHTML).length, 2, `${which} ${JSON.stringify(bad)}`);
  }
});

test('封存分頁:四個優先序全選時不濾(優先序缺漏或未知的項目照常列出);只選部分時才濾', () => {
  const items = [{ id: 'k', priority: 'P1', title: 'k', date: '2026-11-01' }, { id: 'u', priority: 'P9', title: 'u', date: '2026-11-01' },
    { id: 'n', title: 'n', date: '2026-11-01' }];
  assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items } } }))).sort(), ['k', 'n', 'u']);
  assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items } }, prio: ['P1'] }))), ['k']);
});

test('start:按篩選鈕或「顯示更多」重繪後,焦點留在同一顆按鈕', async () => {
  const many = Array.from({ length: 120 }, (_, n) => ({ id: `f${String(n).padStart(3, '0')}`, priority: 'P3', title: 't', date: '2026-11-01' }));
  const win = archWin({ ...ARCH_ROUTES(), 'data/archive/2026-11.json': monthFile(...many) });
  app.start(win);
  await tick(); await tick(); await tick();
  press(win, 'arch-prio', (d) => d.archPrio === 'P2');
  assert.deepEqual(win.el.focused, { cls: 'arch-prio', dataset: { archPrio: 'P2' } });
  press(win, 'arch-conf', (d) => d.archConf === 'credible');
  assert.deepEqual(win.el.focused, { cls: 'arch-conf', dataset: { archConf: 'credible' } });
  press(win, 'arch-conf', (d) => d.archConf === 'all');
  press(win, 'arch-more');                                         // 120 筆:按一次後還有更多
  assert.deepEqual(win.el.focused, { cls: 'arch-more', dataset: {} });
});

// ── M3 第 06 張:逾時、主資料形狀、重試連按(AC-F03、AC-F04)──
// 假計時器:記下 start() 設的計時器,測試自己決定何時到期;AbortController 記下有沒有被中斷
function withTimers(win, { abortable = true } = {}) {
  win.timers = [];
  win.aborted = 0;
  win.setTimeout = (f, ms) => { const t = { f, ms, cleared: false }; win.timers.push(t); return t; };
  win.clearTimeout = (t) => { if (t) t.cleared = true; };
  if (abortable) win.AbortController = function AbortController() { this.signal = { tag: 'signal' }; this.abort = () => { win.aborted += 1; }; };
  win.expire = () => win.timers.filter((t) => !t.cleared).forEach((t) => { t.cleared = true; t.f(); });
  return win;
}
const never = () => new Promise(() => {});
const settle = async () => { await tick(); await tick(); await tick(); };

test('start:latest.json 掛住不回應,15 秒後算載入失敗(錯誤橫幅與重試鍵),請求被中斷;重試成功後恢復(AC-F03)', async () => {
  for (const abortable of [true, false]) {                           // 沒有 AbortController 的瀏覽器:只計時、不中斷
    const routes = ARCH_ROUTES();
    let hang = true;
    routes['data/latest.json'] = () => (hang ? never() : Promise.resolve({ ok: true, json: () => Promise.resolve(FIX) }));
    const win = withTimers(archWin(routes, { hash: '#p1' }), { abortable });
    app.start(win);
    await settle();
    assert.ok(!isError(win.el.innerHTML), '時限內不算失敗');
    assert.deepEqual(win.timers.map((t) => t.ms), [15000]);
    assert.equal(win.requests[0][1].cache, 'no-cache');
    assert.equal(win.requests[0][1].signal !== undefined, abortable);
    win.expire();
    await settle();
    assert.ok(isError(win.el.innerHTML), `abortable=${abortable}`);
    assert.equal(win.aborted, abortable ? 1 : 0);
    hang = false;
    press(win, 'retry');
    await settle();
    assert.ok(!isError(win.el.innerHTML));
    assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
    assert.ok(win.timers.every((t) => t.cleared), '成功後計時器已清掉,不會事後把畫面改成錯誤');
  }
});

test('start:逾時之後才回來的 latest.json 不會蓋掉錯誤畫面;成功的請求計時器到期也不影響', async () => {
  let release;
  const routes = ARCH_ROUTES();
  routes['data/latest.json'] = () => new Promise((r) => { release = () => r({ ok: true, json: () => Promise.resolve(FIX) }); });
  const win = withTimers(archWin(routes, { hash: '#p1' }));
  app.start(win);
  await settle();
  win.expire();
  await settle();
  assert.ok(isError(win.el.innerHTML));
  release();
  await settle();
  assert.ok(isError(win.el.innerHTML), '逾時的請求事後回來,不改畫面');

  const down = withTimers(archWin({ ...ARCH_ROUTES(), 'data/latest.json': () => Promise.reject(new Error('down')) }, { hash: '#p1' }));
  app.start(down);
  await settle();
  assert.ok(isError(down.el.innerHTML));
  assert.ok(down.timers.length === 1 && down.timers[0].cleared, '請求自己失敗時也清掉計時器');

  const fine = withTimers(archWin(ARCH_ROUTES(), { hash: '#p1' }));
  app.start(fine);
  await settle();
  fine.timers.forEach((t) => t.f());                                 // 就算計時器沒被清掉而到期
  await settle();
  assert.ok(!isError(fine.el.innerHTML));
});

test('start:封存索引或月份掛住不回應,15 秒後顯示錯誤與重試鈕;重試重新請求(AC-F04)', async () => {
  for (const [url, which] of [['data/archive/2026-11.json', 'month'], ['data/archive/index.json', 'index']]) {
    const routes = ARCH_ROUTES(), good = routes[url];
    let hang = true;
    routes[url] = () => (hang ? never() : Promise.resolve({ ok: true, json: () => Promise.resolve(good) }));
    const win = withTimers(archWin(routes));
    app.start(win);
    await settle();
    assert.ok(!win.el.innerHTML.includes('arch-retry'), which);
    win.expire();
    await settle();
    assert.ok(win.el.innerHTML.includes(`data-arch-retry="${which}"`), which);
    assert.equal(win.aborted, 1, which);
    hang = false;
    press(win, 'arch-retry');
    await settle();
    assert.ok(!win.el.innerHTML.includes('arch-retry'), which);
    assert.equal(cardIds(win.el.innerHTML).length, 2, which);
    assert.equal(fetched(win).filter((u) => u === url).length, 2, which);
  }
});

test('start:沒有 setTimeout 的環境照常載入(不設時限)', async () => {
  const win = archWin(ARCH_ROUTES(), { hash: '#p1' });
  app.start(win);
  await settle();
  assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
  assert.deepEqual(win.requests[0], ['data/latest.json', { cache: 'no-cache' }]);
});

test('start:latest.json 是合法 JSON 但不是物件、或 items 不是陣列 → 載入失敗,不畫空殼;重試成功後恢復(AC-F03)', async () => {
  for (const bad of [null, [], 'text', 42, true, {}, { items: null }, { items: {} }, { items: 'x' }]) {
    const routes = ARCH_ROUTES();
    let first = true;
    routes['data/latest.json'] = () => Promise.resolve({ ok: true, json: () => Promise.resolve(first ? (first = false, bad) : FIX) });
    const win = archWin(routes, { hash: '#p1' });
    app.start(win);
    await settle();
    const label = JSON.stringify(bad);
    assert.ok(isError(win.el.innerHTML), label);
    win.location.hash = '#sources';
    win.winLs.hashchange();                                          // 切分頁有反應,仍是錯誤畫面
    assert.ok(isError(win.el.innerHTML), label);
    assert.match(win.el.innerHTML, /href="#sources" aria-current="page"/, label);
    press(win, 'retry');
    await settle();
    assert.ok(!isError(win.el.innerHTML), label);
  }
});

test('start:items 是空陣列的 latest.json 是正常資料,不算失敗', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': { ...FIX, items: [] } };
  const win = archWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  assert.ok(!isError(win.el.innerHTML));
});

test('start:重試的請求還沒回來時再按重試,不多發請求;回來之後才能再重試', async () => {
  const pending = [];
  const routes = ARCH_ROUTES();
  let calls = 0;
  routes['data/latest.json'] = () => (calls++ === 0 ? Promise.reject(new Error('down')) : new Promise((r) => pending.push(r)));
  const win = archWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  assert.ok(isError(win.el.innerHTML));
  const count = () => fetched(win).filter((u) => u === 'data/latest.json').length;
  press(win, 'retry'); press(win, 'retry'); press(win, 'retry');
  await settle();
  assert.equal(count(), 2, '進行中的重試只發一個請求');
  pending[0]({ ok: false, status: 503, json: () => Promise.resolve({}) });   // 這次重試失敗
  await settle();
  assert.ok(isError(win.el.innerHTML));
  press(win, 'retry');                                               // 結果回來後可以再試
  await settle();
  assert.equal(count(), 3);
  pending[1]({ ok: true, json: () => Promise.resolve(FIX) });
  await settle();
  assert.ok(!isError(win.el.innerHTML));
});

test('start:資料到了但繪製丟例外 → 退回錯誤畫面與重試鍵,不留下空白頁', async () => {
  const win = archWin(ARCH_ROUTES(), { hash: '#p1' });
  let boom = 1;
  Object.defineProperty(win.location, 'hash', { get() { if (boom-- > 0) throw new Error('render blew up'); return '#p1'; } });
  app.start(win);
  await settle();
  assert.ok(isError(win.el.innerHTML));
  press(win, 'retry');
  await settle();
  assert.ok(!isError(win.el.innerHTML));
});

test('start:15 秒只管「有沒有回應」;回應開始後本文另有 60 秒,慢但有在傳的大檔不會被切掉', async () => {
  let finish;
  const routes = ARCH_ROUTES();
  routes['data/latest.json'] = () => Promise.resolve({ ok: true, json: () => new Promise((r) => { finish = () => r(FIX); }) });
  const win = withTimers(archWin(routes, { hash: '#p1' }));
  app.start(win);
  await settle();
  assert.deepEqual(win.timers.map((t) => [t.ms, t.cleared]), [[15000, true], [60000, false]], '回應一到就換成本文的時限');
  win.timers[0].f();                                                 // 就算第一個計時器沒被清掉而到期,也不該中斷
  await settle();
  assert.ok(!isError(win.el.innerHTML));
  finish();
  await settle();
  assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
  assert.ok(win.timers.every((t) => t.cleared));
  assert.equal(win.aborted, 0);
});

test('start:回應開始後本文掛住,60 秒後算載入失敗並中斷(AC-F03)', async () => {
  const routes = ARCH_ROUTES();
  routes['data/latest.json'] = () => Promise.resolve({ ok: true, json: never });
  const win = withTimers(archWin(routes, { hash: '#p1' }));
  app.start(win);
  await settle();
  assert.ok(!isError(win.el.innerHTML));
  win.expire();
  await settle();
  assert.ok(isError(win.el.innerHTML));
  assert.equal(win.aborted, 1);
});

test('start:資料到了但繪製丟例外時,原因寫到主控台(沒有主控台也不中斷)', async () => {
  for (const withConsole of [true, false]) {
    const win = archWin(ARCH_ROUTES(), { hash: '#p1' });
    const logged = [];
    if (withConsole) win.console = { error: (...a) => logged.push(a) };
    let boom = 1;
    Object.defineProperty(win.location, 'hash', { get() { if (boom-- > 0) throw new Error('render blew up'); return '#p1'; } });
    app.start(win);
    await settle();
    assert.ok(isError(win.el.innerHTML));
    assert.equal(logged.length, withConsole ? 1 : 0);
    if (withConsole) assert.match(String(logged[0][0] && logged[0][0].message), /render blew up/);
  }
});

// ── M3 第 07 張:新鮮度燈號、輪詢、run-status(F-1、F-2、F-4;AC-F05、AC-F06、AC-F08)──
const H = 3600 * 1000;
const GEN = '2026-11-24T08:41:35+08:00', GEN_MS = Date.parse(GEN);
const dataAt = (over) => ({ ...FIX, generatedAt: GEN, staleAfterHours: 18, ...over });

test('freshness:門檻內 LIVE、超過 STALE(剛好等於門檻仍是 LIVE)、離線 OFFLINE;門檻取自資料檔(AC-F05)', () => {
  const f = (data, now, offline) => app.freshness(data, now, offline);
  assert.deepEqual(f(dataAt(), GEN_MS + 1 * H, false), { led: 'live', ageHours: 1 });
  assert.deepEqual(f(dataAt(), GEN_MS + 18 * H, false), { led: 'live', ageHours: 18 }, '剛好 18 小時不算過期(與站台看門狗相同)');
  assert.deepEqual(f(dataAt(), GEN_MS + 18 * H + 1, false), { led: 'stale', ageHours: 18 });
  assert.deepEqual(f(dataAt(), GEN_MS + 50.9 * H, false), { led: 'stale', ageHours: 50 });
  assert.deepEqual(f(dataAt({ staleAfterHours: 6 }), GEN_MS + 7 * H, false), { led: 'stale', ageHours: 7 }, '門檻讀資料檔,不是寫死 18');
  assert.deepEqual(f(dataAt(), GEN_MS + 1 * H, true), { led: 'offline', ageHours: 1 });
  assert.deepEqual(f(dataAt(), GEN_MS + 99 * H, true), { led: 'offline', ageHours: 99 }, '離線優先於過期');
});

test('freshness:判斷不了就不亮 LIVE(門檻缺漏或不是正數、generatedAt 缺漏或解析不了、時間在未來)', () => {
  const now = GEN_MS + 1 * H;
  for (const bad of [{ staleAfterHours: undefined }, { staleAfterHours: null }, { staleAfterHours: '18' }, { staleAfterHours: 0 },
    { staleAfterHours: -1 }, { generatedAt: undefined }, { generatedAt: 'not a date' }, { generatedAt: 20261124 }, { generatedAt: 2026 }]) {
    assert.equal(app.freshness(dataAt(bad), now, false).led, 'unknown', JSON.stringify(bad));
    assert.equal(app.freshness(dataAt(bad), now, true).led, 'offline', JSON.stringify(bad));
  }
  assert.equal(app.freshness(dataAt(), GEN_MS - H, false).led, 'live');
  assert.equal(app.freshness(dataAt(), GEN_MS - H - 1, false).led, 'unknown');
  assert.equal(app.freshness(dataAt({ generatedAt: '2026-11-24T12:00:00' }), now, false).led, 'unknown');
  assert.equal(app.freshness(null, now, false).led, 'unknown');
  assert.deepEqual(app.freshness(dataAt(), GEN_MS - 10 * 60 * 1000, false), { led: 'live', ageHours: 0 }, '使用者時鐘略慢:不算過期,時數不為負');
});

const LIVE_OPTS = { ...VIEW_OPTS, allowedAttrs: [...VIEW_OPTS.allowedAttrs, 'role', 'aria-hidden'] };
const liveShell = (live, lang, v = 'overview') => app.renderShell(v, dataAt(), DUTY, lang, undefined, live);

test('renderShell:燈號有文字與各自的圖示(不只靠顏色),中英文都有;STALE 另有頁首橫幅寫明時數(F-2、L2-14)', () => {
  const cases = { live: ['LIVE', '●'], stale: ['STALE', '▲'], offline: ['OFFLINE', '✕'], unknown: ['—', '○'] };
  for (const lang of ['zh', 'en']) {
    for (const [led, [word, icon]] of Object.entries(cases)) {
      const html = liveShell({ led, ageHours: 30 }, lang);
      assertSafeHtml(html, LIVE_OPTS);
      assert.ok(html.includes(`<span class="led led-${led}" role="status"><span class="led-icon" aria-hidden="true">${icon}</span>${word}`), `${lang} ${led}`);
      assert.equal(html.includes('class="stale-banner"'), led === 'stale', `${lang} ${led}`);
      if (led !== 'live') assert.ok(!html.includes('LIVE'), `${lang} ${led}:不得出現 LIVE`);
    }
    const stale = liveShell({ led: 'stale', ageHours: 30 }, lang);
    assert.match(stale, lang === 'zh' ? /<div class="stale-banner"><p>資料已 30 小時沒有更新/ : /<div class="stale-banner"><p>Data has not been updated for 30 hours/);
    assert.ok(!stale.includes('role="alert"'), '橫幅不帶 role=alert:每次整頁重繪(切分頁、篩選)都會被讀屏軟體重唸');
    for (const v of ['overview', 'p1', 'tw', 'sector', 'dark', 'archive', 'sources']) {
      assert.ok(liveShell({ led: 'stale', ageHours: 30 }, lang, v).includes('class="stale-banner"'), `${v}:每個分頁都看得到`);
    }
  }
  assert.ok(!app.renderShell('overview', dataAt(), DUTY).includes('class="led'), '沒有給狀態時不畫燈號');
  for (const led of ['weird', undefined, 'constructor', 'LIVE']) {
    const html = liveShell({ led, ageHours: 1 }, 'zh');
    assert.ok(html.includes('class="led led-unknown"') && !html.includes('LIVE'), `不在表裡的狀態(${led})當成無法判斷`);
  }
});

test('renderShell:run-status 與本輪相同時,來源健康分頁列出關鍵來源錯誤、長期無資料與警示(皆跳脫);不同或沒有就不顯示(F-4、AC-F08)', () => {
  const rs = { generatedAt: GEN, criticalErrors: ['cisa_kev: <b>timeout</b>'], criticalStale: ['twcert: 9 天'], warnings: ['duplicate-id: 2 筆', 'privacy: x'] };
  const live = (runStatus) => ({ led: 'live', ageHours: 1, runStatus });
  for (const lang of ['zh', 'en']) {
    const html = liveShell(live(rs), lang, 'sources');
    assertSafeHtml(html, LIVE_OPTS);
    assert.ok(html.includes('<section class="run-status">'));
    assert.ok(html.includes('cisa_kev: &lt;b&gt;timeout&lt;/b&gt;') && !html.includes('<b>timeout'));
    assert.ok(html.includes('twcert: 9 天') && html.includes('duplicate-id: 2 筆') && html.includes('privacy: x'));
    assert.ok(!liveShell(live(rs), lang, 'overview').includes('run-status'), '只在來源健康分頁');
    for (const other of [undefined, null, { ...rs, generatedAt: '2026-11-23T19:28:00+08:00' }, { ...rs, generatedAt: undefined }, 'x', []]) {
      const out = liveShell(live(other), lang, 'sources');
      assert.ok(!out.includes('run-status') && !out.includes('cisa_kev: '), JSON.stringify(other));
    }
    const calm = liveShell(live({ generatedAt: GEN, criticalErrors: [], criticalStale: [], warnings: [] }), lang, 'sources');
    assert.ok(calm.includes('<section class="run-status">') && calm.includes(lang === 'zh' ? '本輪沒有降級或警示' : 'No degradation or warnings this round'));
    // 形狀不對(三個清單缺一、不是陣列、或含非字串)→ 整段不顯示;不得把「看不懂」說成「沒有降級或警示」
    const full = { generatedAt: GEN, criticalErrors: [], criticalStale: [], warnings: ['ok'] };
    for (const bad of [{ criticalErrors: undefined }, { criticalStale: 'x' }, { warnings: null }, { warnings: {} },
      { criticalStale: [1] }, { warnings: ['ok', null] }, { criticalErrors: [{ code: 'x' }] }, { warnings: [''] }]) {
      const odd = liveShell(live({ ...full, ...bad }), lang, 'sources');
      assertSafeHtml(odd, LIVE_OPTS);
      assert.ok(!odd.includes('run-status'), JSON.stringify(bad));
    }
    assert.ok(liveShell(live(full), lang, 'sources').includes('<li>ok</li>'));
  }
});

// start() 的輪詢:假時鐘、假 setInterval、可切換的 navigator.onLine;draws 計算重繪次數(innerHTML 被指定的次數)
function liveWin(routes, { hash = '#p1', now = GEN_MS + 1 * H, onLine = true } = {}) {
  const win = archWin(routes, { hash });
  let html = '';
  win.draws = 0;
  Object.defineProperty(win.el, 'innerHTML', { configurable: true, get: () => html, set: (v) => { html = v; win.draws += 1; } });
  win.clock = now;
  win.Date = { now: () => win.clock };
  win.navigator = { onLine };
  win.intervals = [];
  win.setInterval = (f, ms) => { win.intervals.push({ f, ms }); return win.intervals.length; };
  win.scrollY = 0;
  win.scrolls = [];
  win.scrollTo = (x, y) => { win.scrolls.push([x, y]); };
  win.poll = async () => { win.intervals[0].f(); await settle(); await settle(); };
  // 展開的 Admiralty 依據:每次重繪都是新的節點(預設收合);測試把某一個設成展開,看重繪後有沒有還原
  win.details = [];
  const mkDetails = () => { win.details = [{ open: false }, { open: false }, { open: false }]; };
  mkDetails();
  const inner = Object.getOwnPropertyDescriptor(win.el, 'innerHTML');
  Object.defineProperty(win.el, 'innerHTML', { get: inner.get, set: (v) => { inner.set(v); mkDetails(); } });
  const qsa = win.el.querySelectorAll;
  win.el.querySelectorAll = (sel) => (sel === 'details.adm' ? win.details : qsa(sel));
  win.docLs = {};
  win.document.visibilityState = 'visible';
  win.document.addEventListener = (t, f) => { win.docLs[t] = f; };
  return win;
}
const LATEST = () => dataAt();
const RS = (over) => ({ schemaVersion: 1, generatedAt: GEN, criticalErrors: ['cisa_kev: timeout'], criticalStale: [], warnings: ['duplicate-id: 2 筆'], ...over });
const liveRoutes = (over) => ({ ...ARCH_ROUTES(), 'data/latest.json': LATEST(), 'data/run-status.json': RS(), ...over });
const ledOf = (win) => (win.el.innerHTML.match(/class="led led-([a-z]+)"/) || [])[1];
const count = (win, url) => win.requests.filter((r) => r[0] === url).length;

test('start:依資料時間與門檻畫燈號;每 5 分鐘輪詢一次(F-1、F-2)', async () => {
  for (const [hours, led] of [[1, 'live'], [18, 'live'], [19, 'stale'], [72, 'stale']]) {
    const win = liveWin(liveRoutes(), { now: GEN_MS + hours * H });
    app.start(win);
    await settle();
    assert.equal(ledOf(win), led, `${hours} 小時`);
    assert.equal(win.el.innerHTML.includes('class="stale-banner"'), led === 'stale');
    assert.deepEqual(win.intervals.map((i) => i.ms), [300000]);
  }
  const noLimit = liveWin(liveRoutes({ 'data/latest.json': dataAt({ staleAfterHours: undefined }) }));
  app.start(noLimit);
  await settle();
  assert.equal(ledOf(noLimit), 'unknown', '資料檔沒帶門檻:不亮 LIVE');
});

test('start:輪詢拿到相同資料 → 不重繪,分頁、封存篩選、捲動位置都不動(AC-F06)', async () => {
  const win = liveWin(liveRoutes(), { hash: '#archive' });
  app.start(win);
  await settle(); await settle();
  press(win, 'arch-prio', (d) => d.archPrio === 'P3');
  win.scrollY = 640;
  const before = { draws: win.draws, html: win.el.innerHTML };
  await win.poll();
  await win.poll();
  assert.equal(count(win, 'data/latest.json'), 3, '有去抓');
  assert.equal(win.draws, before.draws, '沒有重繪');
  assert.equal(win.el.innerHTML, before.html);
  assert.deepEqual(win.scrolls, []);
  assert.equal(count(win, 'data/run-status.json'), 1, '資料沒變就不重抓 run-status');
});

test('start:每個 JSON 請求都是條件式請求(cache: no-cache),資料沒變時伺服器回 304、不重傳本文(M4 第 24 張)', async () => {
  const routes = liveRoutes();
  const win = liveWin(routes, { hash: '#archive' });
  app.start(win);
  await settle(); await settle();
  const NEW = '2026-11-25T08:46:00+08:00';
  routes['data/latest.json'] = dataAt({ generatedAt: NEW });
  routes['data/run-status.json'] = RS({ generatedAt: NEW });
  win.clock = Date.parse(NEW) + H;
  await win.poll();
  await settle(); await settle();
  // 前提:每種請求都各發生兩次——首次載入(含進封存分頁)一次,輪詢換輪後一次
  const counts = {};
  for (const [url] of win.requests) counts[url] = (counts[url] || 0) + 1;
  assert.deepEqual(counts, { 'data/latest.json': 2, 'data/run-status.json': 2, 'data/archive/index.json': 2, 'data/archive/2026-11.json': 2 });
  assert.deepEqual(win.requests.filter((r) => !(r[1] && r[1].cache === 'no-cache')).map((r) => [r[0], r[1] && r[1].cache]), []);
});

test('start:輪詢拿到新資料 → 重繪成新內容,保留分頁、封存篩選與捲動位置(F-1)', async () => {
  const routes = liveRoutes();
  const win = liveWin(routes, { hash: '#archive' });
  app.start(win);
  await settle(); await settle();
  press(win, 'arch-prio', (d) => d.archPrio === 'P3');
  const filtered = cardIds(win.el.innerHTML);
  win.scrollY = 640;
  const NEW = '2026-11-25T08:46:00+08:00';
  routes['data/latest.json'] = dataAt({ generatedAt: NEW, rulesVersion: 'new-rules' });
  routes['data/run-status.json'] = RS({ generatedAt: NEW });
  routes['data/archive/2026-11.json'] = monthFile(...FIX.items.slice(0, 2).map(i => ({ ...i, title: 'updated archive' })));
  win.clock = Date.parse(NEW) + H;
  const draws = win.draws;
  await win.poll();
  await settle(); await settle();
  assert.equal(count(win, 'data/archive/index.json'), 2);
  assert.ok(win.el.innerHTML.includes('updated archive'));
  assert.ok(win.draws > draws);
  assert.ok(win.el.innerHTML.includes('new-rules') && win.el.innerHTML.includes('2026-11-25 08:46'));
  assert.match(win.el.innerHTML, /href="#archive" aria-current="page"/);
  assert.deepEqual(cardIds(win.el.innerHTML), filtered, '篩選保留');
  assert.ok(win.scrolls.length > 0 && win.scrolls.every(([x, y]) => x === 0 && y === 640), '捲動位置還原');
  assert.equal(count(win, 'data/run-status.json'), 2, '新的一輪重抓 run-status');
});

test('封存跨輪：舊請求晚到不能覆蓋新索引或月份', async () => {
  for (const path of ['data/archive/index.json', 'data/archive/2026-11.json']) {
    const routes = liveRoutes();
    const original = routes[path];
    let release;
    routes[path] = () => new Promise(resolve => { release = resolve; });
    const win = liveWin(routes, { hash: '#archive' });
    app.start(win);
    await settle(); await settle();
    routes[path] = original;
    routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
    await win.poll(); await settle();
    const cards = cardIds(win.el.innerHTML);
    assert.ok(cards.length > 0);
    release({ ok: true, json: async () => path.endsWith('index.json') ? { months: [] } : monthFile() });
    await settle(); await settle();
    win.winLs.hashchange();   // 重繪讀回快取,也檢查晚到的回應沒有在背景污染它
    assert.deepEqual(cardIds(win.el.innerHTML), cards);
  }
});

test('start:資料沒變但放到超過門檻 → 輪詢時燈號改成 STALE 並出現橫幅,捲動位置保留(AC-F05)', async () => {
  const win = liveWin(liveRoutes(), { now: GEN_MS + 17 * H });
  app.start(win);
  await settle();
  assert.equal(ledOf(win), 'live');
  win.scrollY = 300;
  win.clock = GEN_MS + 19 * H;
  await win.poll();
  assert.equal(ledOf(win), 'stale');
  assert.match(win.el.innerHTML, /資料已 19 小時沒有更新/);
  assert.deepEqual(win.scrolls, [[0, 300]]);
  const draws = win.draws;
  await win.poll();                                                  // 同一個小時內再輪詢:不重繪
  assert.equal(win.draws, draws);
  win.clock = GEN_MS + 20 * H;
  await win.poll();
  assert.match(win.el.innerHTML, /資料已 20 小時沒有更新/);
});

test('start:輪詢失敗時已顯示的資料留著;連續 2 次才 OFFLINE,成功後恢復(AC-F05)', async () => {
  const routes = liveRoutes();
  const good = routes['data/latest.json'];
  const win = liveWin(routes);
  app.start(win);
  await settle();
  routes['data/latest.json'] = () => Promise.reject(new Error('down'));
  const draws = win.draws;
  await win.poll();
  assert.equal(ledOf(win), 'live', '單次失敗不變燈');
  assert.equal(win.draws, draws);
  await win.poll();
  assert.equal(ledOf(win), 'offline');
  assert.ok(!isError(win.el.innerHTML) && win.el.innerHTML.includes('data-id="fire0"'), '資料還在,不是錯誤畫面');
  await win.poll();
  assert.equal(ledOf(win), 'offline');
  routes['data/latest.json'] = good;
  await win.poll();
  assert.equal(ledOf(win), 'live');
  routes['data/latest.json'] = () => Promise.resolve({ ok: true, json: () => Promise.resolve({ items: 'bad' }) });
  await win.poll(); await win.poll();
  assert.equal(ledOf(win), 'offline', '形狀不對的回應也算輪詢失敗,不取代已顯示的資料');
  assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
});

test('start:瀏覽器離線立刻 OFFLINE;online/offline 事件即時更新燈號(AC-F05)', async () => {
  const win = liveWin(liveRoutes(), { onLine: false });
  app.start(win);
  await settle();
  assert.equal(ledOf(win), 'offline');
  win.navigator.onLine = true;
  win.winLs.online();
  assert.equal(ledOf(win), 'live');
  win.navigator.onLine = false;
  win.winLs.offline();
  assert.equal(ledOf(win), 'offline');
  const noNav = liveWin(liveRoutes());
  delete noNav.navigator;
  app.start(noNav);
  await settle();
  assert.equal(ledOf(noNav), 'live', '沒有 navigator 的環境不當成離線');
});

test('start:run-status 與本輪相同才顯示在來源健康分頁;不同、抓不到、形狀不對都不顯示也不算錯誤(F-4、AC-F08)', async () => {
  const shown = liveWin(liveRoutes(), { hash: '#sources' });
  app.start(shown);
  await settle(); await settle();
  assert.deepEqual(shown.requests.find((r) => r[0] === 'data/run-status.json')[1].cache, 'no-cache');
  assert.ok(shown.el.innerHTML.includes('<section class="run-status">') && shown.el.innerHTML.includes('cisa_kev: timeout'));
  for (const rs of [RS({ generatedAt: '2026-11-23T19:28:00+08:00' }), undefined, null, 'text',
    () => Promise.resolve({ ok: false, status: 404, json: () => Promise.resolve({}) })]) {
    const routes = liveRoutes();
    if (rs === undefined) delete routes['data/run-status.json']; else routes['data/run-status.json'] = rs;
    const win = liveWin(routes, { hash: '#sources' });
    app.start(win);
    await settle(); await settle();
    assert.ok(!win.el.innerHTML.includes('run-status') && !win.el.innerHTML.includes('cisa_kev: timeout'), String(rs));
    assert.ok(!isError(win.el.innerHTML) && win.el.innerHTML.includes('來源健康'), String(rs));
  }
});

test('start:錯誤畫面時輪詢等於自動重試;請求進行中的輪詢不另發請求', async () => {
  const routes = liveRoutes();
  const good = routes['data/latest.json'];
  routes['data/latest.json'] = () => Promise.reject(new Error('down'));
  const win = liveWin(routes);
  app.start(win);
  await settle();
  assert.ok(isError(win.el.innerHTML));
  routes['data/latest.json'] = good;
  await win.poll();
  assert.ok(!isError(win.el.innerHTML));
  assert.equal(ledOf(win), 'live');

  const slow = liveRoutes();
  slow['data/latest.json'] = never;
  const hung = liveWin(slow);
  app.start(hung);
  await settle();
  hung.intervals[0].f(); hung.intervals[0].f();
  await settle();
  assert.equal(count(hung, 'data/latest.json'), 1, '第一次載入還沒回來,輪詢不重發');
});

test('start:輪詢的請求還沒回來時再輪詢,不另發請求', async () => {
  const routes = liveRoutes();
  const win = liveWin(routes);
  app.start(win);
  await settle();
  routes['data/latest.json'] = never;
  win.intervals[0].f(); win.intervals[0].f(); win.intervals[0].f();
  await settle();
  assert.equal(count(win, 'data/latest.json'), 2, '第一次載入 1 個、進行中的輪詢 1 個');
});

test('start:舊一輪的 run-status 晚到,不蓋掉新一輪的(來源健康分頁仍顯示新的)', async () => {
  const NEW = '2026-11-25T08:46:00+08:00';
  const routes = liveRoutes();
  let releaseOld;
  routes['data/run-status.json'] = () => new Promise((r) => { releaseOld = () => r({ ok: true, json: () => Promise.resolve(RS()) }); });
  const win = liveWin(routes, { hash: '#sources' });
  app.start(win);
  await settle();
  routes['data/latest.json'] = dataAt({ generatedAt: NEW });
  routes['data/run-status.json'] = RS({ generatedAt: NEW, criticalErrors: ['twcert: new round'] });
  win.clock = Date.parse(NEW) + H;
  await win.poll();
  assert.ok(win.el.innerHTML.includes('twcert: new round'));
  releaseOld();
  await settle();
  assert.ok(win.el.innerHTML.includes('twcert: new round') && !win.el.innerHTML.includes('cisa_kev: timeout'));
});

test('start:資料沒變的重繪(燈號改變)保留使用者展開的 Admiralty 依據;換了新資料就不還原(卡片順序可能不同)', async () => {
  const routes = liveRoutes();
  const win = liveWin(routes, { now: GEN_MS + 17 * H });
  app.start(win);
  await settle();
  win.details[1].open = true;
  win.clock = GEN_MS + 19 * H;
  await win.poll();
  assert.equal(ledOf(win), 'stale');
  assert.deepEqual(win.details.map((d) => d.open), [false, true, false], '同一份資料:展開狀態還原');
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
  await win.poll();
  assert.deepEqual(win.details.map((d) => d.open), [false, false, false], '新資料:不照舊位置展開');
});

test('start:分頁回到前景、或網路恢復時立刻輪詢,不必等到下一個 5 分鐘', async () => {
  const routes = liveRoutes();
  const good = routes['data/latest.json'];
  const win = liveWin(routes);
  app.start(win);
  await settle();
  win.document.visibilityState = 'hidden';
  win.docLs.visibilitychange();
  await settle();
  assert.equal(count(win, 'data/latest.json'), 1, '轉到背景不抓');
  win.document.visibilityState = 'visible';
  win.docLs.visibilitychange();
  await settle();
  assert.equal(count(win, 'data/latest.json'), 2, '回到前景立刻抓');
  routes['data/latest.json'] = () => Promise.reject(new Error('down'));
  await win.poll(); await win.poll();
  assert.equal(ledOf(win), 'offline');
  routes['data/latest.json'] = good;
  win.winLs.online();
  await settle(); await settle();
  assert.equal(ledOf(win), 'live', '連續失敗造成的 OFFLINE,網路恢復時立刻重抓而解除');
});

// ── 封存分頁的搜尋(M2 第 21 張;SPEC §9.1)──
const SEARCH_ITEMS = [
  { id: 's1', priority: 'P1', confidence: 'confirmed', date: '2026-11-05', title: 'Fortinet FortiOS 遭利用', summary: '攻擊者取得管理權限', cve: 'CVE-2026-1111',
    assets: 'FortiGate 防火牆', tags: ['kev', 'vuln'], sources: [{ name: 'CISA KEV', url: 'https://example.com/k' }], sourceKey: 'cisa_kev', owner: 'Infra', priorityRule: 'R-KEV' },
  { id: 's2', priority: 'P2', confidence: 'credible', date: '2026-11-04', title: '[受害者 已遮蔽#aa11bb] — 遭勒索集團公布', summary: '宣稱竊得資料',
    group: 'LockBit', victimName: '[受害者 已遮蔽#aa11bb]', victimCountry: 'TW', tags: ['ransom'], sources: [{ name: 'RansomLook', url: 'https://example.com/r' }],
    matchedCompanies: [{ id: 'acme', zh: '艾克米電子', en: 'Acme Electronics', sector: 'ems' }] },
  { id: 's3', priority: 'P3', confidence: 'unverified', date: '2026-11-03', title: '一般新聞', summary: '與上面無關', tags: ['news'],
    sources: [{ name: 'iThome', url: 'https://example.com/i' }] },
];
const searchView = (q, over) => archView(archState({ months: { '2026-11': { items: SEARCH_ITEMS } }, q, ...over }));

test('封存搜尋:關鍵字切成詞——不分大小寫、全形視同半形、空白(含全形)分隔、上限 100 字;不是字串就沒有詞', () => {
  assert.deepEqual(app.archTokens('  CVE-2026  Ｆｏｒｔｉnet　防火牆 '), ['cve-2026', 'fortinet', '防火牆']);
  assert.deepEqual(app.archTokens('a\tb\nc\u00a0d'), ['a', 'b', 'c', 'd'], 'Tab、換行、不換行空白也是分隔');
  assert.deepEqual(app.archTokens(''), []);
  assert.deepEqual(app.archTokens('   '), []);
  for (const bad of [null, undefined, 5, {}, ['a']]) assert.deepEqual(app.archTokens(bad), []);
  assert.deepEqual(app.archTokens('a'.repeat(99) + ' bcd'), ['a'.repeat(99)], '第 100 個字是空白,之後的不算');
  assert.equal(app.ARCH_Q_MAX, 100);
});

test('封存搜尋:只列出符合的項目;多個詞要全部符合;與優先序、信心篩選同時生效', () => {
  assert.deepEqual(cardIds(searchView('')), ['s1', 's2', 's3']);
  assert.deepEqual(cardIds(searchView('fortinet')), ['s1']);
  assert.deepEqual(cardIds(searchView('FORTINET 管理權限')), ['s1']);
  assert.deepEqual(cardIds(searchView('fortinet 勒索')), [], '兩個詞分屬不同項目:都不列');
  assert.deepEqual(cardIds(searchView('宣稱 遭')), ['s2']);
  assert.deepEqual(cardIds(searchView('遭', { prio: ['P1'] })), ['s1']);
  assert.deepEqual(cardIds(searchView('遭', { conf: 'credible' })), ['s2']);
  assert.ok(textContent(searchView('遭')).includes('2026-11:顯示 2 筆,共 2 筆'), '筆數是符合的筆數');
});

test('封存搜尋:比對卡片上看得到的欄位(標題、摘要、CVE、受影響產品、集團、監控名單公司中英名、來源名稱、標籤)', () => {
  for (const [q, id] of [['fortios', 's1'], ['管理權限', 's1'], ['cve-2026-1111', 's1'], ['fortigate', 's1'], ['lockbit', 's2'],
    ['艾克米', 's2'], ['acme', 's2'], ['ransomlook', 's2'], ['cisa', 's1'], ['kev', 's1'], ['ithome', 's3'], ['news', 's3']]) {
    assert.deepEqual(cardIds(searchView(q)), [id], q);
  }
});

test('封存搜尋:卡片上看不到的欄位不比對(id、來源代號、負責單位、受害國別、產業代號、來源網址)', () => {
  for (const q of ['s1', 'cisa_kev', 'infra', 'tw', 'ems', 'example.com']) assert.deepEqual(cardIds(searchView(q)), [], q);
});

test('封存搜尋:欄位缺漏或型別不對的項目不會讓搜尋拋例外', () => {
  const odd = [null, 5, {}, { id: 'o1', title: 7, summary: null, tags: 'kev', sources: [null, 'x', { name: 9 }], matchedCompanies: [null, 3, { zh: 1 }] },
    { id: 'o2', title: 'needle', priority: 'P1' }];
  assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items: odd } }, q: 'needle' }))), ['o2']);
  const typed = [{ id: 't1', title: {}, summary: ['needle'], cve: 404 }];
  for (const q of ['object', 'needle', '404']) assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items: typed } }, q }))), [], `不是字串的欄位不比對:${q}`);
  const split = [{ id: 'x1', title: 'abc', summary: 'def', cve: 'ghi' }];
  for (const q of ['cdef', 'fghi', 'abcdef']) assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items: split } }, q }))), [], `一個詞不跨欄位:${q}`);
  assert.deepEqual(cardIds(archView(archState({ months: { '2026-11': { items: split } }, q: 'bc de' }))), ['x1']);
});

test('封存搜尋:沒有符合的項目時有專用訊息(中英);沒下關鍵字時維持原訊息', () => {
  assert.ok(textContent(searchView('不存在的字')).includes('沒有符合搜尋的項目'));
  assert.ok(textContent(archView(archState({ months: { '2026-11': { items: SEARCH_ITEMS } }, q: 'zzz' }), 'en')).includes('No items match the search'));
  assert.ok(textContent(searchView('', { prio: ['P0'] })).includes('這個月份沒有符合條件的項目'));
});

test('封存搜尋:搜尋框有中英的可及名稱與提示;HTML 不帶 value,關鍵字不進 HTML', () => {
  const zh = searchView('');
  assertSafeHtml(zh, VIEW_OPTS);
  assert.ok(zh.includes('<input type="search" class="arch-search" aria-label="搜尋這個月份的封存" placeholder="搜尋:公司、CVE、勒索集團、關鍵字…" maxlength="100" autocomplete="off">'));
  const en = archView(archState({ months: { '2026-11': { items: SEARCH_ITEMS } } }), 'en');
  assert.ok(en.includes('aria-label="Search the selected month"'));
  assert.ok(en.includes('placeholder="Search: company, CVE, ransomware group, keyword…"'));
  const hostile = '"><script>alert(1)</script><img src=x onerror=alert(2)> fortinet';
  const html = searchView(hostile);
  assertSafeHtml(html, VIEW_OPTS);
  assert.ok(!/value=/.test(html.match(/<input[^>]*>/)[0]));
  assert.ok(!html.includes('alert(1)') && !html.includes('onerror'), '關鍵字不出現在 HTML 裡');
  assert.equal(html.replace(/<div class="arch-results">[\s\S]*$/, '').replace(/<p class="arch-count"[^>]*>[^<]*<\/p>/, ''),
    zh.replace(/<div class="arch-results">[\s\S]*$/, '').replace(/<p class="arch-count"[^>]*>[^<]*<\/p>/, ''), '工具列與關鍵字無關');
});

test('封存搜尋:筆數在 aria-live 的段落、卡片在結果區;讀取中、失敗、月份不在索引時沒有搜尋框', () => {
  const html = searchView('fortinet');
  assert.match(html, /<p class="arch-count" aria-live="polite">2026-11:顯示 1 筆,共 1 筆<\/p><div class="arch-results"><article /);
  assert.ok(html.endsWith('</article></div></section>'));
  for (const months of [{}, { '2026-11': { loading: true } }, { '2026-11': { failed: true } }]) {
    assert.ok(!archView(archState({ months })).includes('arch-search'));
  }
  assert.ok(!archView(archState({ month: '2025-01' })).includes('arch-search'));
});

test('封存搜尋:白名單只放寬 input 與固定值的屬性;帶 value 的 input、其他表單元件仍被擋', () => {
  assert.ok(app.ALLOWED_TAGS.includes('input'));
  for (const tag of ['form', 'textarea', 'select', 'option', 'label']) assert.ok(!app.ALLOWED_TAGS.includes(tag), tag);
  assert.deepEqual(findProblems('<input type="search" value="x">', VIEW_OPTS), ['不在白名單的屬性 value']);
  assert.deepEqual(findProblems('<input type="search" formaction="https://example.com/">', VIEW_OPTS), ['不在白名單的屬性 formaction']);
});

test('archiveParts:只回筆數與結果兩段(給打字時局部重畫);月份還沒讀到時回 null', () => {
  const arch = archState({ months: { '2026-11': { items: SEARCH_ITEMS } }, q: 'lockbit' });
  const parts = app.archiveParts('zh', arch);
  assert.equal(parts.count, '2026-11:顯示 1 筆,共 1 筆');
  assert.deepEqual(cardIds(parts.results), ['s2']);
  assertSafeHtml(parts.results, VIEW_OPTS);
  const whole = archView(arch);
  assert.ok(whole.includes('<p class="arch-count" aria-live="polite">' + parts.count + '</p><div class="arch-results">' + parts.results + '</div>'), '與整頁畫出來的相同');
  assert.equal(app.archiveParts('en', arch).count, '2026-11: showing 1 of 1');
  for (const over of [{ months: {} }, { months: { '2026-11': { loading: true } } }, { months: { '2026-11': { failed: true } } }, { index: null }, { indexFailed: true }, { month: '2025-01' },
    { month: '2025-01', months: { '2025-01': { items: SEARCH_ITEMS } } }]) {                    // 不在索引的月份:就算有資料也不畫
    assert.equal(app.archiveParts('zh', archState(over)), null);
  }
});

// start() 的搜尋流程:假 DOM 多了搜尋框與兩個可局部改寫的區塊。整頁重畫(指派 innerHTML)會換掉所有節點;
// 局部重畫只改結果區與筆數,搜尋框與篩選鈕是原來的節點(綁定還在)。
function searchWin(routes, { hash = '#archive' } = {}) {
  let html = '';
  const el = { bound: {}, fullDraws: 0, partial: [], search: null, focused: null, imgScans: [] };
  const buttons = (cls) => [...html.matchAll(new RegExp(`<button type="button" class="${cls}[^"]*"([^>]*)>`, 'g'))].map((m) => {
    const dataset = {};
    for (const [, k, v] of m[1].matchAll(/data-([a-z-]+)="([^"]*)"/g)) dataset[k.replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v;
    const b = { dataset, ls: {}, addEventListener(t, f) { this.ls[t] = f; }, focus() { el.focused = b; win.document.activeElement = b; } };
    (el.bound[cls] = el.bound[cls] || []).push(b);
    return b;
  });
  const splice = (cls, open, close, v) => {
    const at = html.indexOf(open) + open.length, end = close(html, at);
    html = html.slice(0, at) + v + html.slice(end);
    el.partial.push(cls);
    delete el.bound['arch-more'];                                    // 結果區裡的按鈕是新的
  };
  const esc = (v) => String(v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  // 筆數段只接受 textContent、結果區只接受 innerHTML(寫錯屬性在真的瀏覽器不會報錯,這裡要抓得到)
  const region = (cls, open, close, prop) => (html.includes(open) ? Object.defineProperty({ querySelectorAll: (sel) => { if (sel === 'img') el.imgScans.push(cls); return []; } }, prop, {
    set(v) { splice(cls, open, close, prop === 'textContent' ? esc(v) : v); },
  }) : null);
  Object.defineProperty(el, 'innerHTML', {
    get: () => html,
    set(v) {
      html = v; el.fullDraws += 1; el.bound = {};
      if (win.document.activeElement && win.document.activeElement !== win.document.body) win.document.activeElement = win.document.body;   // 節點被換掉,焦點掉回 body
      el.search = /<input type="search" class="arch-search"/.test(html) ? {
        value: '', ls: {}, selection: null, addEventListener(t, f) { this.ls[t] = f; },
        focus() { el.focused = this; win.document.activeElement = this; },
        setSelectionRange(a, b) { this.selection = [a, b]; }, selectionStart: 0, selectionEnd: 0,
      } : null;
    },
  });
  el.querySelectorAll = (sel) => {
    if (sel === 'img') el.imgScans.push('page');
    return sel === 'img' || sel === 'details.adm' ? [] : buttons(sel.replace(/^\./, ''));
  };
  el.querySelector = (sel) => {
    if (sel === '.arch-search') return el.search;
    if (sel === '.arch-results') return region('results', '<div class="arch-results">', (h) => h.lastIndexOf('</div></section>'), 'innerHTML');
    if (sel === '.arch-count') return region('count', '<p class="arch-count" aria-live="polite">', (h, at) => h.indexOf('</p>', at), 'textContent');
    if (sel === '.lang-toggle') return (el.bound['lang-toggle'] || buttons('lang-toggle'))[0] || null;   // 同一次整頁重畫裡是同一顆
    return sel === '.retry' && html.includes('class="retry"') ? buttons('retry')[0] : null;
  };
  const body = {};
  const win = {
    el, requests: [], winLs: {}, location: { hash },
    document: { getElementById: (id) => (id === 'app' ? el : null), body, activeElement: body, documentElement: {} },
    fetch: (url, opts) => { win.requests.push([url, opts]); const r = routes[url]; return r === undefined ? Promise.reject(new Error('404')) : Promise.resolve({ ok: true, json: () => Promise.resolve(r) }); },
    addEventListener: (t, f) => { win.winLs[t] = f; }, scrollTo: () => {},
  };
  return win;
}
const typeIn = (win, text, caret, ev = {}) => { const box = win.el.search; box.value = text; box.selectionStart = box.selectionEnd = caret === undefined ? text.length : caret; box.ls.input(ev); };
const SEARCH_ROUTES = () => ({ ...ARCH_ROUTES(), 'data/archive/2026-11.json': monthFile(...SEARCH_ITEMS),
  'data/archive/2026-10.json': monthFile({ ...SEARCH_ITEMS[0], id: 'old1' }, { ...SEARCH_ITEMS[2], id: 'old3' }) });
async function searchStarted(routes = SEARCH_ROUTES(), opts) {
  const win = searchWin(routes, opts);
  app.start(win);
  await tick(); await tick(); await tick();
  return win;
}

test('start:打字時只改筆數與結果區,不整頁重畫——搜尋框是同一個節點(輸入法組字不被打斷)', async () => {
  const win = await searchStarted();
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1', 's2', 's3']);
  const box = win.el.search, draws = win.el.fullDraws, toolbar = win.el.innerHTML.split('<p class="arch-count"')[0];
  typeIn(win, 'fort');
  assert.equal(win.el.fullDraws, draws, '沒有整頁重畫');
  assert.equal(win.el.search, box);
  assert.deepEqual(win.el.partial, ['count', 'results']);
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
  assert.ok(textContent(win.el.innerHTML).includes('2026-11:顯示 1 筆,共 1 筆'));
  assert.equal(win.el.innerHTML.split('<p class="arch-count"')[0], toolbar, '結果區以外不動');
  assertSafeHtml(win.el.innerHTML, LIVE_OPTS);
  typeIn(win, '');
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1', 's2', 's3']);
  assert.equal(win.el.fullDraws, draws);
});

test('start:惡意的關鍵字不產生可執行內容,也不進 HTML', async () => {
  const win = await searchStarted();
  typeIn(win, '<img src=x onerror=alert(1)> "><script>alert(2)</script>');
  assertSafeHtml(win.el.innerHTML, LIVE_OPTS);
  assert.ok(!win.el.innerHTML.includes('alert(') && !win.el.innerHTML.includes('onerror'));
  assert.deepEqual(cardIds(win.el.innerHTML), []);
});

test('start:搜尋與篩選同時生效;按篩選鈕整頁重畫後,搜尋字串放回新的搜尋框(以 DOM 屬性,不經 HTML)', async () => {
  const win = await searchStarted();
  typeIn(win, '遭');
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1', 's2']);
  const box = win.el.search;
  press(win, 'arch-prio', (d) => d.archPrio === 'P2');             // 篩選鈕在局部重畫後仍可按(節點沒被換掉)
  assert.notEqual(win.el.search, box, '整頁重畫:搜尋框是新的節點');
  assert.equal(win.el.search.value, '遭');
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
  assert.ok(!/<input[^>]*value=/.test(win.el.innerHTML));
  typeIn(win, '遭 fortinet');                                       // 新的搜尋框也綁了事件
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
  typeIn(win, 'lockbit');
  assert.deepEqual(cardIds(win.el.innerHTML), [], 'P2 被取消:lockbit 那筆不列');
});

test('start:搜尋字串改變時「顯示更多」重設為 50 筆;局部重畫後的「顯示更多」可以按', async () => {
  const many = Array.from({ length: 130 }, (_, n) => ({ id: `m${String(n).padStart(3, '0')}`, priority: 'P2', confidence: 'credible',
    title: n < 120 ? 'alpha' : 'beta', date: '2026-11-01' }));
  const win = await searchStarted({ ...SEARCH_ROUTES(), 'data/archive/2026-11.json': monthFile(...many) });
  const n = () => cardIds(win.el.innerHTML).length;
  press(win, 'arch-more');
  assert.equal(n(), 100);
  typeIn(win, 'alpha');
  assert.equal(n(), 50, '上限回到 50');
  assert.ok(textContent(win.el.innerHTML).includes('顯示 50 筆,共 120 筆'));
  press(win, 'arch-more');
  assert.equal(n(), 100);
  assert.equal(win.el.search.value, 'alpha', '按「顯示更多」後字串還在');
  typeIn(win, 'beta');
  assert.equal(n(), 10);
  assert.ok(!win.el.innerHTML.includes('arch-more'));
});

test('start:換月份時搜尋照舊生效;離開封存分頁再回來、切換語言都保留字串', async () => {
  const win = await searchStarted();
  typeIn(win, 'fortinet');
  win.location.hash = '#archive/2026-10'; win.winLs.hashchange();
  await tick(); await tick();
  assert.deepEqual(cardIds(win.el.innerHTML), ['old1']);
  assert.equal(win.el.search.value, 'fortinet');
  win.location.hash = '#p1'; win.winLs.hashchange();
  assert.equal(win.el.search, null);
  win.location.hash = '#archive/2026-11'; win.winLs.hashchange();
  assert.equal(win.el.search.value, 'fortinet');
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
  win.el.querySelector('.lang-toggle').ls.click();
  assert.equal(win.el.search.value, 'fortinet');
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
  assert.ok(win.el.innerHTML.includes('placeholder="Search: company'));
});

test('start:整頁重畫時焦點原本在搜尋框,就放回新的搜尋框並還原游標;原本不在就不搶焦點', async () => {
  const win = await searchStarted();
  win.el.search.focus();
  typeIn(win, 'fortinet', 4);
  win.location.hash = '#archive/2026-10'; win.winLs.hashchange();   // 換月份:整頁重畫(月份還沒讀到,沒有搜尋框)
  assert.equal(win.el.search, null);
  await tick(); await tick();                                       // 月份讀到:搜尋框回來,但焦點已經掉了,不搶
  assert.notEqual(win.document.activeElement, win.el.search);
  press(win, 'arch-conf', (d) => d.archConf === 'all');             // 搜尋框在、但焦點在按鈕上:整頁重畫後不動搜尋框的焦點與游標
  assert.equal(win.el.search.selection, null);
  assert.notEqual(win.el.focused, win.el.search);
  win.el.search.focus();
  win.el.search.selectionStart = 2; win.el.search.selectionEnd = 5;
  win.location.hash = '#archive/2026-11'; win.winLs.hashchange();   // 已讀過的月份:同一次重畫裡搜尋框前後都在
  assert.equal(win.document.activeElement, win.el.search);
  assert.deepEqual(win.el.search.selection, [2, 5]);
  assert.equal(win.el.search.value, 'fortinet');
});

test('start:輸入超過 100 字只取前 100 字', async () => {
  const win = await searchStarted();
  typeIn(win, 'x'.repeat(100) + ' fortinet');
  assert.deepEqual(cardIds(win.el.innerHTML), []);
  press(win, 'arch-conf', (d) => d.archConf === 'all');
  assert.equal(win.el.search.value, 'x'.repeat(100));
});

test('樣式:搜尋框有樣式與鍵盤焦點外框;列印時只有下了關鍵字才印出搜尋框', () => {
  const css = fs.readFileSync(path.join(__dirname, '..', '..', 'docs', 'style.css'), 'utf8');
  assert.match(css, /\.arch-search\s*\{[^}]*\}/);
  assert.match(css, /\.arch-search:focus-visible\s*\{[^}]*outline/);
  const print = css.slice(css.indexOf('@media print'));
  assert.match(print, /\.arch-search:placeholder-shown\s*\{[^}]*display:\s*none/);
});

test('start:輸入法組字期間不篩選(未選定的注音不該讓結果閃成 0 筆);選字完成後才篩', async () => {
  const win = await searchStarted();
  const draws = win.el.fullDraws;
  for (const half of ['ㄌ', 'ㄌㄜ', 'ㄌㄜˋ']) {
    typeIn(win, half, undefined, { isComposing: true });
    assert.deepEqual(cardIds(win.el.innerHTML), ['s1', 's2', 's3'], half);
  }
  assert.deepEqual(win.el.partial, []);
  win.el.search.value = '勒索';
  win.el.search.ls.compositionend({});
  assert.deepEqual(cardIds(win.el.innerHTML), ['s2']);
  assert.equal(win.el.fullDraws, draws);
  typeIn(win, '勒索 x', undefined, { isComposing: false });          // 一般輸入照常即時篩
  assert.deepEqual(cardIds(win.el.innerHTML), []);
});

test('start:打字時只對結果區補「壞圖隱藏」,不對整頁重掛(否則每打一個字,頁面上每張圖多一個監聽)', async () => {
  const win = await searchStarted();
  win.el.imgScans.length = 0;
  typeIn(win, 'a'); typeIn(win, 'ab');
  assert.deepEqual(win.el.imgScans, ['results', 'results']);
});

test('start:輪詢到新資料而整頁重畫時,搜尋字串、焦點與游標都保留,結果仍是篩過的(F-1)', async () => {
  const routes = { ...liveRoutes(), 'data/archive/2026-11.json': monthFile(...SEARCH_ITEMS) };
  const win = searchWin(routes);
  win.clock = GEN_MS + H; win.Date = { now: () => win.clock }; win.navigator = { onLine: true }; win.intervals = [];
  win.setInterval = (f, ms) => { win.intervals.push({ f, ms }); return win.intervals.length; };
  app.start(win);
  await settle(); await settle();
  win.el.search.focus();
  typeIn(win, 'fortinet', 3);
  const NEW = '2026-11-25T08:46:00+08:00', draws = win.el.fullDraws, box = win.el.search;
  routes['data/latest.json'] = dataAt({ generatedAt: NEW, rulesVersion: 'new-rules' });
  routes['data/run-status.json'] = RS({ generatedAt: NEW });
  win.clock = Date.parse(NEW) + H;
  win.intervals[0].f(); await settle(); await settle();
  assert.ok(win.el.fullDraws > draws && win.el.innerHTML.includes('new-rules'), '前提:確實整頁重畫成新資料');
  assert.notEqual(win.el.search, box);
  assert.equal(win.el.search.value, 'fortinet');
  assert.equal(win.document.activeElement, win.el.search);
  assert.deepEqual(win.el.search.selection, [3, 3]);
  assert.deepEqual(cardIds(win.el.innerHTML), ['s1']);
});

// ── 第 25 張:換頁與重繪後的鍵盤焦點 ──────────────────────────────────────────────────
// 把輸出的 HTML 解析成節點的假視窗:querySelector(All) 支援 tag、#id、.class、[attr]、[attr="v"] 的組合;
// 每次 focus() 記進 win.focusLog;document.activeElement 由測試指定(重繪前焦點在哪)。
function domWin(routes, { hash = '#p1' } = {}) {
  const win = { requests: [], winLs: {}, location: { hash }, focusLog: [], scrolls: [], scrollY: 0, intervals: [] };
  let html = '', nodes = [];
  const parse = (src) => [...src.matchAll(/<([a-z][a-z0-9]*)\b([^>]*)>/g)].map(([, tag, raw]) => {
    const attrs = {};
    for (const [, k, v] of raw.matchAll(/([a-zA-Z_:][-a-zA-Z0-9_:]*)(?:="([^"]*)")?/g)) attrs[k] = v === undefined ? '' : v;
    const dataset = {};
    for (const k of Object.keys(attrs)) if (k.startsWith('data-')) dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = attrs[k];
    const node = { tag, attrs, dataset, className: attrs.class || '', ls: {},
      getAttribute: (k) => (k in attrs ? attrs[k] : null),
      addEventListener(t, f) { this.ls[t] = f; },
      focus(opts) { win.focusLog.push({ node, opts }); win.document.activeElement = node; } };
    return node;
  });
  const matches = (n, sel) => {
    const m = sel.match(/^([a-z][a-z0-9]*)?((?:[#.][-\w]+)*)((?:\[[^\]]+\])*)$/);
    if (!m) throw new SyntaxError(`不是合法的選擇器:${sel}`);   // 與真的 DOM 一樣:不合法的選擇器直接拋例外
    if (m[1] && n.tag !== m[1]) return false;
    for (const [, kind, name] of m[2].matchAll(/([#.])([-\w]+)/g)) {
      if (kind === '#' && n.attrs.id !== name) return false;
      if (kind === '.' && !n.className.split(/\s+/).includes(name)) return false;
    }
    for (const [, k, v] of m[3].matchAll(/\[([-\w]+)(?:="([^"]*)")?\]/g)) {
      if (!(k in n.attrs) || (v !== undefined && n.attrs[k] !== v)) return false;
    }
    return true;
  };
  const el = {
    get innerHTML() { return html; },
    set innerHTML(v) { html = v; nodes = parse(v); },
    querySelectorAll: (sel) => nodes.filter((n) => matches(n, sel)),
    querySelector: (sel) => nodes.find((n) => matches(n, sel)) || null,
  };
  win.el = el;
  win.find = (pred) => nodes.find(pred);
  const body = { tag: 'body', attrs: {}, dataset: {}, className: '', getAttribute: () => null };
  win.document = { getElementById: (id) => (id === 'app' ? el : null), documentElement: { lang: 'zh-Hant-TW' }, body, activeElement: body };
  win.fetch = (url, opts) => { win.requests.push([url, opts]); const r = routes[url]; return typeof r === 'function' ? r() : r === undefined ? Promise.reject(new Error('404')) : Promise.resolve({ ok: true, json: () => Promise.resolve(r) }); };
  win.addEventListener = (t, f) => { win.winLs[t] = f; };
  win.scrollTo = (x, y) => { win.scrolls.push([x, y]); };
  win.setInterval = (f, ms) => { win.intervals.push({ f, ms }); return win.intervals.length; };
  return win;
}
const navLink = (win, href) => win.find((n) => n.tag === 'a' && n.className.split(/\s+/).includes('nav-item') && n.getAttribute('href') === href);

test('換頁:在導覽按 Enter 換頁後,焦點落在新的目前導覽項目,不捲動(M4 第 25 張)', async () => {
  const win = domWin(ARCH_ROUTES(), { hash: '#p1' });
  app.start(win);
  await settle();
  const before = navLink(win, '#tw');
  assert.ok(before, '前提:導覽有「臺灣」');
  win.document.activeElement = before;                      // 鍵盤停在導覽的「臺灣」上按 Enter
  win.location.hash = '#tw';
  win.winLs.hashchange();
  const last = win.focusLog.at(-1);
  assert.ok(last, '有移動焦點');
  assert.notEqual(last.node, before, '是重繪後的新節點');
  assert.deepEqual([last.node.getAttribute('href'), last.node.getAttribute('aria-current'), last.opts], ['#tw', 'page', { preventScroll: true }]);
});

test('換頁:焦點本來在 body(上一頁/下一頁)時移到主內容 #view,不捲動', async () => {
  const win = domWin(ARCH_ROUTES(), { hash: '#p1' });
  app.start(win);
  await settle();
  win.document.activeElement = win.document.body;
  win.location.hash = '#tw';
  win.winLs.hashchange();
  const last = win.focusLog.at(-1);
  assert.ok(last, '有移動焦點');
  assert.deepEqual([last.node.tag, last.node.getAttribute('id'), last.opts], ['main', 'view', { preventScroll: true }]);
});

test('換頁:原本有焦點的連結在新頁面不存在時,移到主內容 #view', async () => {
  const win = domWin(ARCH_ROUTES(), { hash: '#archive' });
  app.start(win);
  await settle(); await settle();
  const month = win.find((n) => n.tag === 'a' && /^#archive\/\d{4}-\d{2}$/.test(n.getAttribute('href') || ''));
  assert.ok(month, '前提:封存分頁有月份連結');
  win.document.activeElement = month;
  win.location.hash = '#p1';                                   // 上一頁回到 P0/P1:新頁面沒有月份連結
  win.winLs.hashchange();
  const last = win.focusLog.at(-1);
  assert.deepEqual([last.node.getAttribute('id'), last.opts], ['view', { preventScroll: true }]);
});

const pollOnce = async (win) => { win.intervals[0].f(); await settle(); await settle(); };
const cardLink = (win) => win.find((n) => n.tag === 'a' && /^https?:/.test(n.getAttribute('href') || ''));

test('輪詢拿到新資料:焦點所在的卡片連結這一輪還在 → 放回它,不捲動,捲動位置照樣還原', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const win = domWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  const card = cardLink(win);
  assert.ok(card, '前提:有卡片連結');
  win.document.activeElement = card;
  win.scrollY = 320;
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
  await pollOnce(win);
  const last = win.focusLog.at(-1);
  assert.ok(last, '有放回焦點');
  assert.notEqual(last.node, card, '是重繪後的新節點');
  assert.deepEqual([last.node.getAttribute('href'), last.opts], [card.getAttribute('href'), { preventScroll: true }]);
  assert.deepEqual(win.scrolls.at(-1), [0, 320]);
});

test('輪詢拿到新資料:焦點所在的卡片這一輪不見了 → 不搬動焦點(留在 body)', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const win = domWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  const card = cardLink(win), href = card.getAttribute('href');
  win.document.activeElement = card;
  const gone = (i) => i.url === href || (i.sources || []).some((src) => src && src.url === href);
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00', items: FIX.items.filter((i) => !gone(i)) });
  const before = win.focusLog.length;
  await pollOnce(win);
  assert.ok(!win.find((n) => n.getAttribute('href') === href), '前提:那張卡真的不見了');
  assert.equal(win.focusLog.length, before);
});

test('只有燈號改變的重繪:焦點在封存篩選鈕上 → 放回同 class、同 data-* 的按鈕,不捲動', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const win = domWin(routes, { hash: '#archive' });
  win.clock = GEN_MS + 1 * H;
  win.Date = { now: () => win.clock };
  app.start(win);
  await settle(); await settle();
  const btn = win.find((n) => n.className.split(/\s+/).includes('arch-prio') && n.dataset.archPrio === 'P2');
  assert.ok(btn, '前提:有 P2 篩選鈕');
  win.document.activeElement = btn;
  win.clock = GEN_MS + 30 * H;                                 // 超過 staleAfterHours:資料沒變,燈號變 STALE
  await pollOnce(win);
  assert.ok(win.el.innerHTML.includes('led-stale'), '前提:燈號真的換了而重繪');
  const last = win.focusLog.at(-1);
  assert.ok(last, '有放回焦點');
  assert.deepEqual([last.node.className.split(/\s+/)[0], last.node.dataset, last.opts], ['arch-prio', btn.dataset, { preventScroll: true }]);
  assert.notEqual(last.node, btn);
});

test('焦點工具的容錯:沒有 activeElement、元素不能聚焦、class 不是合法的選擇器時都不出錯,畫面照常繪製', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const cases = {
    '沒有 activeElement': () => undefined,
    '不能聚焦的元素': () => ({ getAttribute: () => null, className: 'arch-prio', dataset: { archPrio: 'P2' } }),
    'class 含選擇器的特殊字元': () => ({ getAttribute: () => null, className: 'weird:class', dataset: {} }),
    'id 含選擇器的特殊字元': () => ({ getAttribute: (k) => (k === 'id' ? 'weird:id' : null), className: '', dataset: {} }),
    '沒有 getAttribute 的節點': () => ({ className: 'x' }),
  };
  for (const [name, active] of Object.entries(cases)) {
    const win = domWin({ ...routes }, { hash: '#archive' });
    app.start(win);
    await settle(); await settle();
    win.document.activeElement = active();
    win.location.hash = '#tw';
    assert.doesNotThrow(() => win.winLs.hashchange(), name);
    assert.ok(win.el.innerHTML.includes('aria-current="page"') && !win.el.innerHTML.includes('class="retry"'), `${name}:有繪製,不是錯誤畫面`);
    win.document.activeElement = active();
    routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
    await pollOnce(win);
    assert.ok(win.el.innerHTML.includes('aria-current="page"') && !win.el.innerHTML.includes('class="retry"'), `${name}:輪詢重繪照常`);
    routes['data/latest.json'] = dataAt({});
  }
});

test('換頁:同一個 href 在導覽與內容都有時,放回同一個位置(內容裡的暗網範圍連結,不是導覽)', async () => {
  const win = domWin(ARCH_ROUTES(), { hash: '#dark-all' });
  app.start(win);
  await settle();
  const isNav = (n) => n.className.split(/\s+/).includes('nav-item');
  const scope = win.find((n) => n.tag === 'a' && n.getAttribute('href') === '#dark' && !isNav(n));
  assert.ok(scope && navLink(win, '#dark'), '前提:導覽與暗網範圍都有 #dark');
  win.document.activeElement = scope;
  win.location.hash = '#dark';
  win.winLs.hashchange();
  const last = win.focusLog.at(-1);
  assert.deepEqual([last.node.getAttribute('href'), isNav(last.node)], ['#dark', false]);
});

test('輪詢:同一個網址出現在多處時,放回同一個位置(第幾個)', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const win = domWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  const hrefs = win.el.querySelectorAll('a[href]').map((n) => n.getAttribute('href'));
  const dup = hrefs.find((h, i) => /^https?:/.test(h) && hrefs.indexOf(h) !== i);
  assert.ok(dup, '前提:有出現兩次以上的網址');
  const second = win.el.querySelectorAll('a[href]').filter((n) => n.getAttribute('href') === dup)[1];
  win.document.activeElement = second;
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
  await pollOnce(win);
  const last = win.focusLog.at(-1);
  assert.equal(last.node, win.el.querySelectorAll('a[href]').filter((n) => n.getAttribute('href') === dup)[1]);
});

test('輪詢:焦點在主內容 #view(換頁退路或「跳到主內容」之後)時,重繪後放回 #view', async () => {
  const routes = { ...ARCH_ROUTES(), 'data/latest.json': dataAt({}) };
  const win = domWin(routes, { hash: '#p1' });
  app.start(win);
  await settle();
  const main = win.find((n) => n.getAttribute('id') === 'view');
  win.document.activeElement = main;
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
  await pollOnce(win);
  const last = win.focusLog.at(-1);
  assert.ok(last, '有放回焦點');
  assert.notEqual(last.node, main);
  assert.deepEqual([last.node.getAttribute('id'), last.opts], ['view', { preventScroll: true }]);
});

test('換頁:新頁面同一個 href 的元素比較少時(總覽的區域磚換到該分頁),放回第一個——導覽項目,不是 #view', async () => {
  const win = domWin(ARCH_ROUTES(), { hash: '#overview' });
  app.start(win);
  await settle();
  const isNav = (n) => n.className.split(/\s+/).includes('nav-item');
  const tile = win.find((n) => n.tag === 'a' && n.getAttribute('href') === '#tw' && !isNav(n));
  assert.ok(tile, '前提:總覽有 #tw 的區域磚');
  win.document.activeElement = tile;
  win.location.hash = '#tw';
  win.winLs.hashchange();
  const last = win.focusLog.at(-1);
  assert.deepEqual([last.node.getAttribute('href'), isNav(last.node)], ['#tw', true]);
});

test('封存的按鈕(onEachClick)放回焦點時照舊會捲到按鈕:「顯示更多」把清單拉長後,有焦點的按鈕不得留在畫面外', async () => {
  const many = Array.from({ length: 120 }, (_, n) => ({ id: `f${String(n).padStart(3, '0')}`, priority: 'P3', title: 't', date: '2026-11-01' }));
  const win = domWin({ ...ARCH_ROUTES(), 'data/archive/2026-11.json': monthFile(...many) }, { hash: '#archive' });
  app.start(win);
  await settle(); await settle();
  const more = win.find((n) => n.className.split(/\s+/).includes('arch-more'));
  assert.ok(more && more.ls.click, '前提:有「顯示更多」');
  more.ls.click();
  const last = win.focusLog.at(-1);
  assert.deepEqual([last.node.className.split(/\s+/)[0], last.opts], ['arch-more', undefined]);
});

test('M4-28 同一瞬間不重繪，舊資料不能取代目前資料，之後仍可更新', async () => {
  const routes = liveRoutes(), win = liveWin(routes);
  app.start(win);
  await settle();
  const before = win.draws;
  assert.ok(win.el.innerHTML.includes('2026-11-24 08:41'));
  for (const stamp of ['2026-11-24T00:41:35Z', '2026-11-24T09:40:00+09:00']) {
    routes['data/latest.json'] = dataAt({ generatedAt: stamp, rulesVersion: 'rejected' });
    await win.poll();
    assert.equal(win.draws, before);
    assert.ok(!win.el.innerHTML.includes('rejected'));
    assert.equal(count(win, 'data/run-status.json'), 1);
  }
  await win.poll();
  assert.equal(ledOf(win), 'offline', '連續兩次收到過舊資料');
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-24T00:42:00Z' });
  await win.poll();
  assert.ok(win.el.innerHTML.includes('2026-11-24 08:42'));
  assert.equal(count(win, 'data/run-status.json'), 2);
});

test('M4-28 拒絕缺少時區、不存在的日期及缺失的時間', async () => {
  const routes = liveRoutes(), win = liveWin(routes);
  app.start(win);
  await settle();
  for (const generatedAt of ['2026-11-25T12:00:00', '2026-11-31T08:00:00Z', 'bad', undefined]) {
    routes['data/latest.json'] = dataAt({ generatedAt });
    await win.poll();
    assert.ok(win.el.innerHTML.includes('2026-11-24 08:41'));
  }
  assert.equal(ledOf(win), 'offline');
  assert.equal(count(win, 'data/run-status.json'), 1);
});

test('M4-29 首次拒絕不完整資料，仍允許重試及合法零筆', async () => {
  const empty = dataAt({ items: [], prioCounts: { P0: 0, P1: 0, P2: 0, P3: 0 },
    confCounts: { confirmed: 0, credible: 0, unverified: 0 }, newCounts: { P0: 0, P1: 0, total: 0 } });
  let response = { items: [], generatedAt: GEN };
  const win = fakeWin(() => ok(response)());
  app.start(win);
  await settle();
  assert.ok(isError(win.el.innerHTML));
  response = empty;
  win.retry.ls.click();
  await settle();
  assert.ok(!isError(win.el.innerHTML));
  assert.ok(win.el.innerHTML.includes('2026-11-24 08:41'));
});

test('M4-29 拒絕各種破損回應，只更新警示，復原後清除', async () => {
  const routes = liveRoutes(), win = liveWin(routes);
  const notice = { textContent: '' }, query = win.el.querySelector;
  win.el.querySelector = (sel) => sel === '.poll-warning' ? notice : query(sel);
  app.start(win);
  await settle();
  assert.match(win.el.innerHTML, /class="poll-warning" role="status"/);
  const good = dataAt({ generatedAt: '2026-11-24T08:42:00+08:00' });
  routes['data/latest.json'] = { items: [] };
  await win.poll();
  assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
  assert.equal(notice.textContent, '更新失敗，仍顯示上次成功載入的資料。');
  routes['data/latest.json'] = LATEST();
  await win.poll();
  assert.equal(notice.textContent, '');
  for (const bad of [{ schemaVersion: 2 }, { rulesVersion: ' ' }, { items: {} },
    { health: null }, { prioCounts: {} }, { confCounts: [] }, { kpis: { ransomLeak: 0 } },
    { kpis: { ...FIX.kpis, semi: -1 } }, { newCounts: { ...FIX.newCounts, total: '3' } }]) {
    routes['data/latest.json'] = { ...good, ...bad };
    const draws = win.draws;
    await win.poll();
    assert.equal(win.draws, draws);
    assert.equal(notice.textContent, '更新失敗，仍顯示上次成功載入的資料。');
    assert.ok(win.el.innerHTML.includes('data-id="fire0"'));
    routes['data/latest.json'] = LATEST();
    await win.poll();
    assert.equal(notice.textContent, '');
  }
  assert.equal(count(win, 'data/run-status.json'), 1);
  routes['data/latest.json'] = good;
  await win.poll();
  assert.ok(win.el.innerHTML.includes('2026-11-24 08:42'));
});

test('M4-32 每個優先序與規則組合都有雙語依據，矛盾或未知組合不補猜測', () => {
  const { priorityRules } = require('../golden/rules-table.json');
  for (const lang of ['zh', 'en']) {
    const seen = new Set();
    for (const { id, priority } of priorityRules) {
      const reason = (p, rule) => app.renderCard(cardItem({ priority: p, priorityRule: rule }), lang)
        .match(/<p class="meta priority-reason">([^<]+)<\/p>/)?.[1];
      const shown = reason(priority, id);
      assert.ok(shown, id);
      assert.equal(CJK.test(shown), lang === 'zh');
      seen.add(shown);
      assert.equal(reason(priority === 'P0' ? 'P1' : 'P0', id), undefined);
      assert.equal(reason(priority, 'constructor'), undefined);
      assert.equal(reason(priority, [id]), undefined);
    }
    assert.equal(seen.size, new Set(priorityRules.map(r => r.id)).size);
  }
  assert.match(card({ priority: 'P2', priorityRule: 'R-TW-RANSOM-CONTEXT' }), /臺灣.*或.*產業/);
  assert.match(card({ priority: 'P1', priorityRule: 'R-COMPANY-VERIFY' }), /尚未獨立確認/);
  assert.match(card({ priority: 'P0', priorityRule: 'R-KEV-RANSOM' }), /勒索軟體利用/);
});

test('M4-32 共用 SOP 不推定邊界暴露、供應鏈入侵或已執行封鎖', () => {
  for (const lang of ['zh', 'en']) {
    const action = code => textContent(app.renderCard(cardItem({ action: code }), lang));
    assert.doesNotMatch(action('T-01'), /對外邊界設備|exposed edge device/);
    assert.match(action('T-01'), /受影響資產|affected assets/);
    assert.match(action('T-05'), /先核實|Verify/);
    for (const code of ['T-04', 'T-06']) assert.match(action(code), /未執行封鎖|no blocking performed/);
    assert.doesNotMatch(action('T-06'), /15 分鐘|15-minute/);
  }
});

test('M4-32 T-05 依現有證據區分監控公司、臺灣勒索標籤與暗網人工複核', () => {
  const cases = [
    [{ matchedCompanies: [{ id: 'example' }], tags: ['darkweb'] }, '監控名單命中', 'Watchlist match'],
    [{ tags: ['ransom', 'taiwan', 'darkweb'] }, '勒索與臺灣標籤', 'Ransomware and Taiwan tags'],
    [{ tags: ['darkweb'] }, '暗網訊號待複核', 'Dark web signal for review'],
  ];
  for (const [fields, zh, en] of cases) {
    assert.ok(card(fields).includes(zh));
    assert.ok(app.renderCard(cardItem(fields), 'en').includes(en));
    assert.ok(!card({ ...fields, action: 'HUNT' }).includes(zh));
  }
  for (const tags of [[], ['ransom'], ['taiwan']]) assert.ok(!card({ tags }).includes('class="sop-basis"'));
  assert.ok(!card({ priority: ['P1'] }).includes('priority-reason'));
  assert.ok(!card({ matchedCompanies: [null, {}] }).includes('class="sop-basis"'));
});

test('M4-32 卡片允許過長且無斷點的摘要與理由換行', () => {
  assert.match(CSS, /(?:^|\})\s*\.card\s*\{[^}]*overflow-wrap:\s*anywhere\s*;/);
});

test('M4-33 逾期來源不列為正常，來源頁區分重播和零筆，其他狀態不覆蓋', () => {
  const data = { ...FIX, health: [
    { key: 'live', status: 'ok', items: 2, staleDays: null },
    { key: 'quiet', status: 'ok', items: 0, staleDays: 6 },
    { key: 'frozen', status: 'ok', items: 2, staleDays: 6 },
    { key: 'down', status: 'error', staleDays: 6 },
  ] };
  for (const lang of ['zh', 'en']) {
    const overview = textContent(app.renderView('overview', data, DUTY, lang));
    const sources = app.renderView('sources', data, DUTY, lang);
    for (const part of lang === 'zh' ? ['正常 1', '資料逾期 2', '失敗 1'] : ['OK 1', 'Stale data 2', 'Error 1']) {
      assert.ok(overview.includes(part), part);
    }
    assert.equal((sources.match(/class="status stale"/g) || []).length, 2);
    assert.equal((sources.match(/class="status ok"/g) || []).length, 1);
    assert.match(sources, lang === 'zh' ? /保留內容未變/ : /Retained content unchanged/);
    assert.match(sources, lang === 'zh' ? /已 6 天無新資料/ : /No new data for 6 days/);
  }
});

test('M4-34 總覽分清本輪卡片與跨輪事件，未核實宣稱另計', () => {
  assert.match(textContent(view('overview')), /本輪顯示的卡片.*歷史.*未核實宣稱另計/);
  assert.match(textContent(app.renderView('overview', FIX, DUTY, 'en')), /cards shown this run.*history.*Unverified claims count separately/);
});

// ── M4 第 43 張:「其餘 KEV」群組的開合(F-17、AC-F15)──────────────────────────────────
// 兩種 <details> 各自一組節點;每次重繪都換成新的、全部收合的
function withGroups(win) {
  const fresh = () => { win.adm = [{ open: false }, { open: false }]; win.rest = [{ open: false }]; };
  fresh();
  const inner = Object.getOwnPropertyDescriptor(win.el, 'innerHTML');
  let html = '';
  Object.defineProperty(win.el, 'innerHTML', {
    get: () => (inner && inner.get ? inner.get() : html),
    set: (v) => { if (inner && inner.set) inner.set(v); else html = v; fresh(); },
  });
  const qsa = win.el.querySelectorAll;
  win.el.querySelectorAll = (sel) => (sel === 'details.adm' ? win.adm : sel === 'details.kev-rest' ? win.rest : qsa ? qsa(sel) : []);
  return win;
}

test('start:列印前也展開「其餘 KEV」群組,列印後只關回原本關著的(AC-F15)', async () => {
  for (const wasOpen of [false, true]) {
    const win = withGroups(fakeWinL7(ok(FIX), { hash: '#p1', storage: memStorage() }));
    app.start(win);
    await tick();
    win.rest[0].open = wasOpen;
    win.adm[1].open = true;
    win.ls.beforeprint();
    assert.deepEqual([win.rest[0].open, ...win.adm.map((d) => d.open)], [true, true, true]);
    win.ls.afterprint();
    assert.deepEqual([win.rest[0].open, ...win.adm.map((d) => d.open)], [wasOpen, false, true]);
  }
});

test('start:切換語言後,使用者展開的「其餘 KEV」群組維持展開;沒展開的不會被打開', async () => {
  for (const wasOpen of [true, false]) {
    const win = withGroups(fakeWinL7(ok(FIX), { hash: '#p1', storage: memStorage() }));
    app.start(win);
    await tick();
    win.rest[0].open = wasOpen;
    win.adm[0].open = true;
    click(win, '.lang-toggle');
    assert.equal(win.rest[0].open, wasOpen);
    assert.deepEqual(win.adm.map((d) => d.open), [true, false], 'Admiralty 依據照舊');
  }
});

test('start:資料沒變的重繪保留「其餘 KEV」群組的展開;換了新資料回到收合', async () => {
  const routes = liveRoutes();
  const win = withGroups(liveWin(routes, { now: GEN_MS + 17 * H }));
  app.start(win);
  await settle();
  win.rest[0].open = true;
  win.clock = GEN_MS + 19 * H;
  await win.poll();
  assert.equal(ledOf(win), 'stale');
  assert.equal(win.rest[0].open, true, '同一份資料:維持展開');
  routes['data/latest.json'] = dataAt({ generatedAt: '2026-11-25T08:46:00+08:00' });
  await win.poll();
  assert.equal(win.rest[0].open, false, '新資料:回到收合');
});

test('重繪:焦點原本在「其餘 KEV」群組的標題,重繪後放回新的標題,不捲動(F-10、F-17)', async () => {
  const old = { id: 'kev-old', priority: 'P1', priorityRule: 'R-KEV', tags: ['kev'], kevDueDate: '2020-01-01', date: '2026-11-01T00:00:00+00:00', title: 'old kev' };
  const win = domWin({ ...ARCH_ROUTES(), 'data/latest.json': dataAt({ items: [old] }) }, { hash: '#p1' });
  app.start(win);
  await settle();
  const isToggle = (n) => n.tag === 'summary' && n.className.split(/\s+/).includes('kev-rest-toggle');
  const before = win.find(isToggle);
  assert.ok(before, '群組標題有可供找回的 class');
  win.document.activeElement = before;
  win.focusLog.length = 0;
  win.winLs.hashchange();
  const after = win.find(isToggle);
  assert.notEqual(after, before, '重繪後是新的節點');
  assert.deepEqual(win.focusLog.map((f) => [f.node === after, f.opts]), [[true, { preventScroll: true }]]);
});
