'use strict';
// 「P0/P1 情資」頁的 KEV 分段(SPEC §9.2 F-17、AC-F14;M4 第 43 張):只改呈現,不改優先序。

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const app = require('../../docs/app.js');
const { tokenize, textContent, findProblems } = require('./harness.js');

const NOW = '2026-12-30T19:29:55+08:00';
const kev = (id, due, extra) => ({ id, priority: 'P1', priorityRule: 'R-KEV', tags: ['kev', 'vuln'], date: '2026-12-01T00:00:00+00:00',
  title: 't-' + id, kevDueDate: due, ...extra });

test('p1Bucket:R-KEV 以外的規則一律是 other', () => {
  for (const rule of ['R-EXPLOITED-AUTH', 'R-COMPANY-VERIFY', 'R-WATCH-HIT', 'R-KEV-RANSOM', undefined, null, 5]) {
    assert.equal(app.p1Bucket({ priorityRule: rule, kevDueDate: '2020-01-01', tags: ['kev'] }, NOW), 'other', String(rule));
  }
  for (const v of [null, undefined, 'x', 3]) assert.equal(app.p1Bucket(v, NOW), 'other');
});

test('p1Bucket:R-KEV 的期限還沒到(含當天)是 kevOpen,過了是 kevRest', () => {
  assert.equal(app.p1Bucket(kev('a', '2026-12-31'), NOW), 'kevOpen');
  assert.equal(app.p1Bucket(kev('b', '2026-12-30'), NOW), 'kevOpen', '期限就是今天:還沒過');
  assert.equal(app.p1Bucket(kev('c', '2026-12-29'), NOW), 'kevRest');
  assert.equal(app.p1Bucket(kev('d', '2027-01-01'), NOW), 'kevOpen');
});

test('p1Bucket:「今天」是 generatedAt 的臺北日期,不是 UTC 日期', () => {
  // UTC 12-30 17:00 = 臺北 12-31 01:00:期限 12-30 已經過了
  assert.equal(app.p1Bucket(kev('a', '2026-12-30'), '2026-12-30T17:00:00+00:00'), 'kevRest');
  assert.equal(app.p1Bucket(kev('b', '2026-12-31'), '2026-12-30T17:00:00+00:00'), 'kevOpen');
});

test('p1Bucket:本輪新增的 R-KEV 不論期限都是 kevOpen;isNew 必須是 true', () => {
  assert.equal(app.p1Bucket(kev('a', '2020-01-01', { isNew: true }), NOW), 'kevOpen');
  assert.equal(app.p1Bucket(kev('b', '2020-01-01', { isNew: 'true' }), NOW), 'kevRest');
  assert.equal(app.p1Bucket(kev('c', '2020-01-01', { isNew: false }), NOW), 'kevRest');
});

test('p1Bucket:期限缺漏或格式不對、generatedAt 讀不懂時不當成「還沒到」', () => {
  for (const due of [undefined, null, '', '—', '2026/12/31', '20261231', 20261231, ['2026-12-31'], '2026-12-31T00:00:00Z', '9999-99-99', ' 2026-12-31']) {
    assert.equal(app.p1Bucket(kev('x', due), NOW), 'kevRest', JSON.stringify(due));
  }
  for (const now of [undefined, null, '', 'not-a-date', 20261230]) {
    assert.equal(app.p1Bucket(kev('y', '2099-01-01'), now), 'kevRest', JSON.stringify(now));
  }
});

const MIXED = [
  kev('rest-new', '2026-12-10', { date: '2026-12-20T00:00:00+00:00' }),
  { id: 'other-old', priority: 'P1', priorityRule: 'R-EXPLOITED-AUTH', date: '2026-12-11T00:00:00+00:00', title: 'o1' },
  kev('open-old', '2027-01-05', { date: '2026-12-15T00:00:00+00:00' }),
  { id: 'p0', priority: 'P0', priorityRule: 'R-KEV-RANSOM', tags: ['kev'], kevDueDate: '2020-01-01', date: '2026-11-01T00:00:00+00:00', title: 'z' },
  kev('rest-old', '2026-12-01', { date: '2026-11-20T00:00:00+00:00' }),
  { id: 'other-new', priority: 'P1', priorityRule: 'R-COMPANY-VERIFY', date: '2026-12-29T00:00:00+00:00', title: 'o2' },
  kev('open-new', '2026-12-30', { date: '2026-12-29T00:00:00+00:00' }),
  { id: 'p2', priority: 'P2', priorityRule: 'R-EPSS-HIGH', date: '2026-12-30T00:00:00+00:00', title: 'p2' },
];

test('highRisk:P0 → 其他規則的 P1 → 期限未到的 KEV → 其餘 KEV;各段內照舊依日期新到舊', () => {
  const before = JSON.stringify(MIXED);
  assert.deepEqual(app.highRisk(MIXED, NOW).map((i) => i.id),
    ['p0', 'other-new', 'other-old', 'open-new', 'open-old', 'rest-new', 'rest-old']);
  assert.equal(JSON.stringify(MIXED), before, '不得改動輸入');
});

test('highRisk:不給 generatedAt 時不丟例外,張數不變(KEV 都算其餘)', () => {
  assert.deepEqual(app.highRisk(MIXED).map((i) => i.id),
    ['p0', 'other-new', 'other-old', 'open-new', 'rest-new', 'open-old', 'rest-old']);
});

const DUTY = { duty: app.ANALYSTS[0], deputy: app.ANALYSTS[1] };
const page = (items, lang, now = NOW) => app.renderView('p1', { items, generatedAt: now }, DUTY, lang);
// 群組的範圍:<details class="kev-rest"> 到它的 </details>(裡面的 Admiralty 依據也是 details,要數層)
function restRange(html) {
  const start = html.indexOf('<details class="kev-rest">');
  if (start < 0) return null;
  let depth = 0;
  const re = /<details\b|<\/details>/g;
  re.lastIndex = start;
  for (let m = re.exec(html); m; m = re.exec(html)) {
    depth += m[0] === '</details>' ? -1 : 1;
    if (depth === 0) return [start, m.index];
  }
  throw new Error('群組沒有結束');
}

test('P0/P1 頁:其餘 KEV 都收在群組裡,其他兩段在群組之前;P1 標題是總張數', () => {
  const html = page(MIXED, 'zh');
  const [a, b] = restRange(html);
  const at = (id) => html.indexOf('t-' + id);
  for (const id of ['rest-new', 'rest-old']) assert.ok(at(id) > a && at(id) < b, id + ' 應在群組內');
  for (const id of ['open-new', 'open-old']) assert.ok(at(id) > 0 && at(id) < a, id + ' 應在群組之前');
  for (const t of ['o1', 'o2']) assert.ok(html.indexOf('>' + t + '<') > 0 && html.indexOf('>' + t + '<') < a, t);
  assert.ok(html.indexOf('>o1<') < at('open-new'), '其他規則的 P1 在 KEV 之前');
  assert.match(html, /<h2>P1\(6\)<\/h2>/);
  assert.match(html, /<h2>P0\(1\)<\/h2>/);
  assert.equal(html.split('<details class="kev-rest">').length, 2, '群組只有一個,預設收合(沒有 open)');
  assert.deepEqual(findProblems(html, { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target'] }), []);
});

test('P0/P1 頁:群組標題有張數,並寫明期限是 CISA 對美國聯邦機關訂的(中英)', () => {
  const zh = page(MIXED, 'zh'), en = page(MIXED, 'en');
  const summary = (html) => textContent(/<details class="kev-rest"><summary class="kev-rest-toggle">(.*?)<\/summary>/.exec(html)[1]);
  assert.match(summary(zh), /其餘 KEV\(2\)/);
  assert.match(summary(zh), /美國聯邦機關/);
  assert.match(summary(en), /Other KEV \(2\)/);
  assert.match(summary(en), /U\.S\. federal agencies/);
  assert.match(textContent(zh), /期限未到或本輪新增\(2\)/);
  assert.match(textContent(en), /not yet due or new this round \(2\)/);
});

test('P0/P1 頁:沒有其餘 KEV 時不輸出空的群組;沒有期限未到的 KEV 時不輸出那段的標示', () => {
  const noRest = page(MIXED.filter((i) => !/^rest/.test(i.id)), 'zh');
  assert.equal(restRange(noRest), null);
  assert.match(noRest, /<h2>P1\(4\)<\/h2>/);
  const noOpen = page(MIXED.filter((i) => !/^open/.test(i.id)), 'zh');
  assert.doesNotMatch(textContent(noOpen), /期限未到或本輪新增/);
  assert.notEqual(restRange(noOpen), null);
});

test('P0/P1 頁:沒有 P1 時顯示空白訊息;P0 的 KEV 勒索項目不進群組', () => {
  const html = page(MIXED.filter((i) => i.priority !== 'P1'), 'zh');
  assert.match(html, /<h2>P1\(0\)<\/h2><p class="empty">/);
  assert.equal(restRange(html), null);
  assert.ok(html.indexOf('>z<') > 0);
});

test('P0/P1 頁:惡意的標題與期限照樣被跳脫,不破壞群組的結構', () => {
  const bad = [kev('x', '2020-01-01', { title: '</details><script>alert(1)</script>' }),
    kev('y', '"><img src=x onerror=alert(1)>', { title: 'yy' })];
  const html = page(bad, 'zh');
  assert.deepEqual(findProblems(html, { allowedTags: app.ALLOWED_TAGS, allowedAttrs: ['target'] }), []);
  assert.ok(!tokenize(html).some((t) => t.type === 'open' && t.name === 'script'));
  assert.match(html, /其餘 KEV\(2\)/);
});

test('總覽的「最新高風險」:P0 不足時補上的是其他規則的 P1,不是舊 KEV', () => {
  const many = [...MIXED, ...Array.from({ length: 6 }, (_, n) => kev('pad' + n, '2026-12-01', { date: '2026-12-30T0' + n + ':00:00+00:00' }))];
  const html = app.renderView('overview', { items: many, generatedAt: NOW, health: [] }, DUTY, 'zh');
  const latest = html.slice(html.indexOf('<section class="latest">'));
  const order = ['>z<', '>o2<', '>o1<', '>t-open-new<', '>t-open-old<'].map((t) => latest.indexOf(t));
  assert.ok(order.every((p) => p > 0), '前五張是 P0、其他規則的 P1、期限未到的 KEV');
  assert.deepEqual([...order].sort((x, y) => x - y), order);
  assert.equal(latest.indexOf('t-pad'), -1, '舊 KEV 不在前五張');
});

test('線上資料:P0/P1 頁含每一筆 P0/P1,群組外沒有期限已過的 R-KEV', () => {
  const live = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'docs', 'data', 'latest.json'), 'utf8'));
  const html = app.renderView('p1', live, DUTY, 'zh');
  const range = restRange(html);
  const outside = range ? html.slice(0, range[0]) + html.slice(range[1]) : html;
  const p1 = live.items.filter((i) => i.priority === 'P1');
  const rest = p1.filter((i) => app.p1Bucket(i, live.generatedAt) === 'kevRest');
  assert.equal((html.match(/<article\b/g) || []).length, live.items.filter((i) => i.priority === 'P0' || i.priority === 'P1').length);
  assert.equal((outside.match(/<article\b/g) || []).length,
    live.items.filter((i) => i.priority === 'P0').length + p1.length - rest.length);
  assert.equal(range === null, rest.length === 0);
});
