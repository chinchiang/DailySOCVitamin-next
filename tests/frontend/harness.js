'use strict';
// 前端測試座(SPEC §9 F-9、AC-Z02、AC-F01):只用 Node 內建模組,不需要瀏覽器或網路。
// - tokenize():把繪製輸出的 HTML 字串切成標籤、屬性與文字(自己寫的小型切分器,不依賴 DOM 函式庫)。
// - findProblems():依白名單檢查輸出:不明標籤、事件屬性、不安全網址、破壞屬性邊界、沒結束的標籤。
// - textContent():還原瀏覽器會顯示的純文字,用來證明惡意字串「被當成文字顯示」而不是被丟掉或被執行。

const NAMED = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ' };

function decodeEntities(s) {
  return String(s).replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => {
    if (e[0] === '#') {
      const cp = e[1].toLowerCase() === 'x' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10);
      return Number.isFinite(cp) && cp >= 0 && cp <= 0x10ffff ? String.fromCodePoint(cp) : m;
    }
    return Object.prototype.hasOwnProperty.call(NAMED, e.toLowerCase()) ? NAMED[e.toLowerCase()] : m;
  });
}

const RAW_TEXT = new Set(['script', 'style']);

function tokenize(html) {
  const tokens = [];
  let i = 0;
  const n = html.length;
  const isWs = (c) => c === ' ' || c === '\t' || c === '\n' || c === '\r' || c === '\f';
  while (i < n) {
    const lt = html.indexOf('<', i);
    if (lt < 0) { tokens.push({ type: 'text', text: html.slice(i) }); break; }
    if (lt > i) tokens.push({ type: 'text', text: html.slice(i, lt) });
    i = lt;
    if (html.startsWith('<!--', i)) {
      const end = html.indexOf('-->', i + 4);
      if (end < 0) { tokens.push({ type: 'broken', text: html.slice(i) }); break; }
      tokens.push({ type: 'comment', text: html.slice(i + 4, end) });
      i = end + 3;
      continue;
    }
    if (html[i + 1] === '!' || html[i + 1] === '?') {
      const end = html.indexOf('>', i);
      if (end < 0) { tokens.push({ type: 'broken', text: html.slice(i) }); break; }
      tokens.push({ type: 'doctype', text: html.slice(i + 2, end) });
      i = end + 1;
      continue;
    }
    if (html[i + 1] === '/') {
      const end = html.indexOf('>', i);
      if (end < 0) { tokens.push({ type: 'broken', text: html.slice(i) }); break; }
      tokens.push({ type: 'close', name: html.slice(i + 2, end).trim().toLowerCase() });
      i = end + 1;
      continue;
    }
    if (!/[a-z]/i.test(html[i + 1] || '')) {      // 孤立的 "<" 在瀏覽器中當文字
      tokens.push({ type: 'text', text: '<' });
      i += 1;
      continue;
    }
    // 開始標籤
    let j = i + 1;
    while (j < n && !isWs(html[j]) && html[j] !== '/' && html[j] !== '>') j++;
    const name = html.slice(i + 1, j).toLowerCase();
    const attrs = [];
    let closed = false;
    let selfClosing = false;
    while (j < n) {
      while (j < n && isWs(html[j])) j++;
      if (j >= n) break;
      if (html[j] === '>') { closed = true; j++; break; }
      if (html[j] === '/') {
        if (html[j + 1] === '>') { closed = true; selfClosing = true; j += 2; break; }
        j++;
        continue;
      }
      let k = j;
      while (k < n && !isWs(html[k]) && html[k] !== '=' && html[k] !== '>' && !(html[k] === '/' && html[k + 1] === '>')) k++;
      const aname = html.slice(j, k).toLowerCase();
      j = k;
      while (j < n && isWs(html[j])) j++;
      let value = null;
      if (html[j] === '=') {
        j++;
        while (j < n && isWs(html[j])) j++;
        if (html[j] === '"' || html[j] === "'") {
          const q = html[j];
          const end = html.indexOf(q, j + 1);
          if (end < 0) { j = n; break; }
          value = html.slice(j + 1, end);
          j = end + 1;
        } else {
          let e = j;
          while (e < n && !isWs(html[e]) && html[e] !== '>') e++;
          value = html.slice(j, e);
          j = e;
        }
      }
      attrs.push({ name: aname, value, quoted: value !== null && (html[j - 1] === '"' || html[j - 1] === "'") });
    }
    if (!closed) { tokens.push({ type: 'broken', text: html.slice(i) }); break; }
    tokens.push({ type: 'open', name, attrs, selfClosing });
    i = j;
    if (RAW_TEXT.has(name) && !selfClosing) {
      const m = new RegExp('</' + name + '\\s*>', 'i').exec(html.slice(i));
      const end = m ? i + m.index : n;
      if (end > i) tokens.push({ type: 'rawtext', text: html.slice(i, end) });
      i = end;
    }
  }
  return tokens;
}

function textContent(html) {
  return tokenize(html)
    .filter((t) => t.type === 'text')
    .map((t) => decodeEntities(t.text))
    .join('');
}

const URL_ATTRS = new Set(['href', 'src', 'action', 'formaction', 'xlink:href', 'poster', 'data', 'srcset']);
const DEFAULT_ATTRS = new Set(['class', 'id', 'href', 'title', 'lang', 'charset', 'name', 'content', 'rel']);
const DEFAULT_SCHEMES = new Set(['http', 'https']);

function urlProblem(value, schemes) {
  // 瀏覽器解析網址前會移除控制字元與空白,並解開字元參照;這裡照做,避免混淆寫法繞過檢查
  const cleaned = decodeEntities(value).replace(/[\u0000- \u007f-\u009f​-‍﻿]+/g, '');
  const m = /^([a-z][a-z0-9+.-]*):/i.exec(cleaned);
  if (!m) return null;                                   // 相對網址
  return schemes.has(m[1].toLowerCase()) ? null : `不允許的網址協定 ${m[1].toLowerCase()}:`;
}

function findProblems(html, opts = {}) {
  const allowedTags = new Set(opts.allowedTags || []);
  const allowedAttrs = new Set([...DEFAULT_ATTRS, ...(opts.allowedAttrs || [])]);
  const schemes = new Set(opts.allowedSchemes || DEFAULT_SCHEMES);
  const problems = [];
  for (const t of tokenize(html)) {
    if (t.type === 'broken') problems.push(`標籤沒有結束:${t.text.slice(0, 40)}`);
    if (t.type === 'rawtext') problems.push(`含腳本或樣式內容:${t.text.slice(0, 40)}`);
    if (t.type === 'comment' && !opts.allowComments) problems.push('含註解');
    if (t.type === 'open') {
      if (!allowedTags.has(t.name)) problems.push(`不在白名單的標籤 <${t.name}>`);
      for (const a of t.attrs) {
        if (/^on/i.test(a.name)) problems.push(`事件屬性 ${a.name}`);
        else if (!(allowedAttrs.has(a.name) || /^(data|aria)-[a-z0-9-]+$/.test(a.name))) problems.push(`不在白名單的屬性 ${a.name}`);
        if (a.value !== null && !a.quoted) problems.push(`屬性 ${a.name} 的值沒有加引號`);
        if (URL_ATTRS.has(a.name) && a.value !== null) {
          const p = urlProblem(a.value, schemes);
          if (p) problems.push(`${a.name}:${p}`);
        }
      }
    }
  }
  return problems;
}

function assertSafeHtml(html, opts) {
  const problems = findProblems(html, opts);
  if (problems.length) {
    const err = new Error('輸出含不安全內容:\n  - ' + problems.join('\n  - '));
    err.problems = problems;
    throw err;
  }
}

module.exports = { tokenize, textContent, decodeEntities, findProblems, assertSafeHtml };
