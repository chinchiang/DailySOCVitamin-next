'use strict';
// 繪製煙霧測試(AC-F01):固定資料繪製頁面並斷言輸出;惡意字串先跳脫才進 DOM;
// 並證明「不跳脫的版本」會讓同一組斷言失敗(測試真的有牙齒)。
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { textContent, findProblems, assertSafeHtml } = require('./harness.js');
const sample = require('./fixtures/render_sample.js');
const hostile = require('./fixtures/hostile.js');

const OPTS = { allowedTags: sample.ALLOWED_TAGS };
const FIXED = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures', 'page.fixture.json'), 'utf8'));
const UNSAFE = sample.createRenderer((v) => String(v == null ? '' : v), (v) => String(v == null ? '' : v));

test('固定資料繪製頁面:結構與文字', () => {
  const html = sample.renderPage(FIXED);
  assertSafeHtml(html, OPTS);
  assert.match(html, /^<!doctype html><html lang="zh-Hant-TW">/);
  const text = textContent(html);
  for (const s of ['臺灣資安威脅情資', '2026-11-02T08:23:00+08:00', 'KEV 新增一筆', '已知遭利用的漏洞', 'TWCERT 通報', 'kev', 'vuln']) {
    assert.ok(text.includes(s), `缺少文字 ${s}`);
  }
  assert.equal((html.match(/<article /g) || []).length, 2);
  assert.match(html, /href="https:\/\/example\.com\/a1"/);
  assert.match(html, /href="\/recent"/);
});

test('空資料也能繪製', () => {
  const html = sample.renderPage({ title: 't', generatedAt: '', items: [] });
  assertSafeHtml(html, OPTS);
  assert.equal((html.match(/<article/g) || []).length, 0);
  assertSafeHtml(sample.renderPage({}), OPTS);
});

function itemWith(field, value) {
  const base = { id: 'i', title: 'T', summary: 'S', url: 'https://example.com/', tags: ['t'] };
  if (field === 'tags') return { ...base, tags: [value] };
  return { ...base, [field]: value };
}
const CONTEXT_FIELDS = { text: ['title', 'summary', 'tags'], attr: ['id', 'title'], url: ['url'] };

test('跳脫:每個惡意字串放進每個欄位,輸出都安全,且文字原樣顯示', () => {
  for (const h of hostile) {
    for (const field of ['id', 'title', 'summary', 'url', 'tags']) {
      const page = { title: h.value, generatedAt: h.value, items: [itemWith(field, h.value)] };
      const html = sample.renderPage(page);
      assert.deepEqual(findProblems(html, OPTS), [], `欄位 ${field},值 ${JSON.stringify(h.value)}`);
      if (field === 'summary' || field === 'title') {
        // 顯示出來的文字就是原字串(被當成資料,沒有被執行或吞掉)
        assert.ok(textContent(html).includes(h.value.replace(/\u0000/g, '\u0000')), `文字被改動:${field} ${JSON.stringify(h.value)}`);
      }
    }
  }
});

test('跳脫:網址欄位的危險協定被改成 #,正常網址保留', () => {
  for (const bad of ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', ' \tjava\tscript:alert(1)', 'java\nscript:alert(1)',
    '&#106;avascript:alert(1)', 'data:text/html,x', 'vbscript:x', '//evil.example/x', 'ftp://x/y', 'foo']) {
    assert.equal(sample.safeUrl(bad), '#', bad);
  }
  for (const good of ['https://example.com/a?b=1&c=2', 'http://example.com/', '/recent', '#top']) {
    assert.equal(sample.safeUrl(good), good);
  }
  assert.equal(sample.safeUrl(' https://example.com/a\n'), 'https://example.com/a');   // 前後空白先清掉再判斷
  assert.equal(sample.safeUrl('\t/recent '), '/recent');
  assert.equal(sample.safeUrl(null), '#');
  assert.equal(sample.safeUrl(undefined), '#');
});

test('跳脫函式處理五個特殊字元與非字串', () => {
  assert.equal(sample.esc('<>&"\''), '&lt;&gt;&amp;&quot;&#39;');
  assert.equal(sample.esc(null), '');
  assert.equal(sample.esc(5), '5');
});

test('未跳脫的版本會讓同一組斷言失敗(AC-F01)', () => {
  let caught = 0;
  let relevant = 0;
  for (const h of hostile) {
    for (const ctx of h.contexts) {
      for (const field of CONTEXT_FIELDS[ctx]) {
        relevant += 1;
        const html = UNSAFE.renderPage({ title: 'T', generatedAt: '', items: [itemWith(field, h.value)] });
        const problems = findProblems(html, OPTS);
        assert.ok(problems.length > 0, `未跳脫卻沒被抓到:欄位 ${field},值 ${JSON.stringify(h.value)}`);
        assert.throws(() => assertSafeHtml(html, OPTS));
        caught += 1;
      }
    }
  }
  assert.equal(caught, relevant);
  assert.ok(relevant >= 30, `語料太少:${relevant}`);
});

test('只跳脫一半也會被抓到:只做文字跳脫、網址不處理', () => {
  const half = sample.createRenderer(sample.esc, (v) => String(v));
  const html = half.renderPage({ title: 'T', generatedAt: '', items: [itemWith('url', 'javascript:alert(1)')] });
  assert.ok(findProblems(html, OPTS).some((p) => /javascript:/.test(p)));
  const noAttr = sample.createRenderer((v) => String(v).replace(/[<>]/g, ''), sample.safeUrl);
  const html2 = noAttr.renderPage({ title: 'T', generatedAt: '', items: [itemWith('title', '" onmouseover="alert(1)')] });
  assert.ok(findProblems(html2, OPTS).some((p) => /onmouseover/.test(p)));
});
