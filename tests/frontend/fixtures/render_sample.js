'use strict';
// 測試座的示範繪製器:顯示「資料進 DOM 前一律先跳脫」的寫法(SPEC F-9)。
// 這不是站台正式程式;日後 docs/ 的前端程式用同一座測試座驗證,規則相同。
// createRenderer(esc, safeUrl) 讓測試能換成「不跳脫」的版本,證明測試座抓得到。

function esc(value) {
  return String(value == null ? '' : value).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

// 只放行 http(s) 絕對網址與站內路徑;其餘(javascript:、data:、混淆寫法)一律預設拒絕,改成 "#"。
// 空白與控制字元先移除:瀏覽器解析網址前也會這麼做,混淆寫法才不會繞過檢查
function safeUrl(value) {
  const cleaned = String(value == null ? '' : value).replace(/[\u0000- \u007f-\u009f​-‍﻿]+/g, '');
  if (/^https?:\/\/[^/]/i.test(cleaned)) return cleaned;
  if (/^(\/(?!\/)|#)/.test(cleaned)) return cleaned;
  return '#';
}

function createRenderer(escFn, urlFn) {
  const card = (it) => `<article class="card" data-id="${escFn(it.id)}">` +
    `<h3><a href="${escFn(urlFn(it.url))}" title="${escFn(it.title)}">${escFn(it.title)}</a></h3>` +
    `<p class="summary">${escFn(it.summary)}</p>` +
    `<ul class="tags">${(it.tags || []).map((t) => `<li>${escFn(t)}</li>`).join('')}</ul></article>`;
  const cards = (items) => `<section class="cards">${(items || []).map(card).join('')}</section>`;
  const page = (data) => `<!doctype html><html lang="zh-Hant-TW"><head><meta charset="utf-8">` +
    `<title>${escFn(data.title)}</title></head><body><header><h1>${escFn(data.title)}</h1>` +
    `<p class="generated">${escFn(data.generatedAt)}</p></header><main>${cards(data.items)}</main></body></html>`;
  return { renderCards: cards, renderPage: page };
}

const ALLOWED_TAGS = ['html', 'head', 'meta', 'title', 'body', 'header', 'h1', 'h3', 'main', 'section',
  'article', 'a', 'p', 'ul', 'li'];

module.exports = { esc, safeUrl, createRenderer, ALLOWED_TAGS, ...createRenderer(esc, safeUrl) };
