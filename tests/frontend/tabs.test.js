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
