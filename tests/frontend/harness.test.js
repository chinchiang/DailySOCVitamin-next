'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { tokenize, textContent, decodeEntities, findProblems, assertSafeHtml } = require('./harness.js');

const OPTS = { allowedTags: ['p', 'a', 'ul', 'li', 'img'] };

test('decodeEntities 處理具名、十進位、十六進位與未知實體', () => {
  assert.equal(decodeEntities('&lt;b&gt; &amp; &quot;x&quot; &#39;y&#39; &#x41;&#66; &apos;'), '<b> & "x" \'y\' AB \'');
  assert.equal(decodeEntities('&unknown; &#99999999; &#xZZ;'), '&unknown; &#99999999; &#xZZ;');
});

test('tokenize 切出標籤、屬性、文字與註解', () => {
  const t = tokenize('<p class="a b" data-x=1 hidden>hi &amp; bye</p><!-- c --><br/>');
  assert.deepEqual(t.map((x) => x.type), ['open', 'text', 'close', 'comment', 'open']);
  assert.deepEqual(t[0].attrs.map((a) => [a.name, a.value, a.quoted]),
    [['class', 'a b', true], ['data-x', '1', false], ['hidden', null, false]]);
  assert.equal(t[4].selfClosing, true);
});

test('textContent 不含腳本與樣式的內容(瀏覽器不會顯示它們)', () => {
  assert.equal(textContent('a<script>evil()</script><style>p{}</style>b'), 'ab');
});

test('textContent 還原瀏覽器顯示的文字', () => {
  assert.equal(textContent('<p>a &lt;script&gt; &amp; <b>b</b></p>'), 'a <script> & b');
  assert.equal(textContent('1 < 2'), '1 < 2');
});

const SAFE = [
  '<p class="x" title="a &quot;quoted&quot; &lt;b&gt;">hello</p>',
  '<ul><li><a href="https://example.com/a?b=1&amp;c=2">link</a></li></ul>',
  '<a href="/recent">relative</a><a href="#top">anchor</a><a href="foo/bar">rel</a>',
  '<p data-id="1" aria-label="x">ok</p>',
  '<a href="HTTPS://example.com/">upper</a><a href="HtTp://example.com/">mixed</a>',
];
for (const html of SAFE) {
  test(`安全的輸出不被誤判:${html.slice(0, 40)}`, () => {
    assert.deepEqual(findProblems(html, OPTS), []);
    assertSafeHtml(html, OPTS);
  });
}

const UNSAFE = [
  ['不明標籤', '<script>alert(1)</script>', /不在白名單的標籤 <script>/],
  ['腳本內容', '<script>alert(1)</script>', /含腳本或樣式內容/],
  ['大寫標籤', '<SCRIPT>x</SCRIPT>', /<script>/],
  ['iframe', '<iframe src="x"></iframe>', /<iframe>/],
  ['事件屬性', '<p onclick="x()">a</p>', /事件屬性 onclick/],
  ['大寫事件屬性', '<p ONCLICK=x>a</p>', /事件屬性 onclick/],
  ['屬性邊界被打破', '<a title="" onmouseover="alert(1)" href="/">x</a>', /事件屬性 onmouseover/],
  ['單引號邊界被打破', "<a title='' onfocus='x' href='/'>x</a>", /事件屬性 onfocus/],
  ['javascript 網址', '<a href="javascript:alert(1)">x</a>', /javascript:/],
  ['混淆大小寫', '<a href="JaVaScRiPt:alert(1)">x</a>', /javascript:/],
  ['夾空白字元', '<a href="java\tscript:alert(1)">x</a>', /javascript:/],
  ['夾換行', '<a href="java\nscript:alert(1)">x</a>', /javascript:/],
  ['前置空白', '<a href=" javascript:alert(1)">x</a>', /javascript:/],
  ['十進位字元參照', '<a href="&#106;avascript:alert(1)">x</a>', /javascript:/],
  ['十六進位字元參照', '<a href="&#x6A;avascript:alert(1)">x</a>', /javascript:/],
  ['控制字元', '<a href="\u0001javascript:alert(1)">x</a>', /javascript:/],
  ['零寬字元', '<a href="java​script:alert(1)">x</a>', /javascript:/],
  ['data 網址', '<a href="data:text/html,x">x</a>', /data:/],
  ['vbscript 網址', '<a href="vbscript:x">x</a>', /vbscript:/],
  ['img src 也檢查', '<img src="javascript:x">', /src:/],
  ['不在白名單的屬性', '<p style="x">a</p>', /不在白名單的屬性 style/],
  ['未加引號的值', '<p class=a>x</p>', /沒有加引號/],
  ['標籤沒結束', '<p>a</p><a href="x', /標籤沒有結束/],
  ['註解沒結束', '<p>a</p><!-- x', /標籤沒有結束/],
  ['含註解', '<p>a</p><!-- x -->', /含註解/],
];
for (const [name, html, re] of UNSAFE) {
  test(`抓得到不安全輸出:${name}`, () => {
    const problems = findProblems(html, OPTS);
    assert.ok(problems.some((p) => re.test(p)), `預期符合 ${re},實際:${JSON.stringify(problems)}`);
    assert.throws(() => assertSafeHtml(html, OPTS), (e) => Array.isArray(e.problems) && e.problems.length > 0);
  });
}

test('選項:允許的協定、屬性與註解可以放寬', () => {
  assert.deepEqual(findProblems('<a href="mailto:x@example.com">m</a>', { allowedTags: ['a'], allowedSchemes: ['mailto'] }), []);
  assert.deepEqual(findProblems('<p style="x">a</p>', { allowedTags: ['p'], allowedAttrs: ['style'] }), []);
  assert.deepEqual(findProblems('<p>a</p><!-- ok -->', { allowedTags: ['p'], allowComments: true }), []);
  assert.ok(findProblems('<a href="http://x">m</a>', { allowedTags: ['a'], allowedSchemes: ['mailto'] }).length > 0);
});

test('孤立的 < 與空輸入不崩潰', () => {
  assert.deepEqual(findProblems('', OPTS), []);
  assert.deepEqual(findProblems('a < b << c', OPTS), []);
  assert.equal(textContent('a < b'), 'a < b');
});
