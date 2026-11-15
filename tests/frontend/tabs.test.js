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
