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
  for (const h of ['', '#', '#tw', '#dark', '#P1', '#p1 ', '#<script>', 'p1', '#constructor', '#__proto__', undefined, null, 7]) {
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
