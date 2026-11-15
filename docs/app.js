/* 臺灣資安威脅情資儀表板 — 追蹤彈前端(SPEC §9 F-9)。
 * 原生 JS、無框架、無建置步驟。所有來自資料的字串進入 DOM 前一律先跳脫(esc / safeUrl);
 * class 屬性只取固定對照表的值,不使用資料欄位。
 * 同一份檔案可在瀏覽器載入,也可被 Node 的測試座 require(tests/frontend)。
 */
(function (root, factory) {
  'use strict';
  var api = factory();
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  } else {
    root.DailySOC = api;
    api.start(root);
  }
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  var ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) { return ESC[c]; });
  }

  // 只放行 http(s) 絕對網址與站內路徑;其餘(javascript:、data:、混淆寫法)一律預設拒絕,改成 "#"。
  // 空白與控制字元先移除:瀏覽器解析網址前也會這麼做,混淆寫法才不會繞過檢查。
  function safeUrl(value) {
    var cleaned = String(value == null ? '' : value).replace(/[\u0000-\u0020\u007f-\u009f\u200b-\u200d\ufeff]+/g, '');
    if (/^https?:\/\/[^/]/i.test(cleaned)) return cleaned;
    if (/^(\/(?!\/)|#)/.test(cleaned)) return cleaned;
    return '#';
  }

  var STATUS_CLASS = { ok: 'ok', error: 'err', unconfigured: 'unc', derived: 'der' };
  var STATUS_TEXT = { ok: '正常', error: '失敗', unconfigured: '未設定', derived: '衍生' };
  var PRIORITY_CLASS = { P0: 'p0', P1: 'p1', P2: 'p2', P3: 'p3' };

  function own(map, key) {
    return Object.prototype.hasOwnProperty.call(map, key) ? map[key] : undefined;
  }

  // 本張的分頁;`tw`、`dark` 由第 26 張加入。未知或格式不符的 hash 一律回總覽。
  var VIEW_IDS = ['overview', 'p1', 'sources'];

  function route(hash) {
    var id = typeof hash === 'string' && hash.charAt(0) === '#' ? hash.slice(1) : '';
    return VIEW_IDS.indexOf(id) >= 0 ? id : 'overview';
  }

  // P0/P1 列表的排序(第 25 張決議):P0 → P1;同級依日期新到舊;同時刻依 id。
  // 日期先解析成時間再比(實際資料有的帶微秒、時區也可能不同);解析不了的排在同級最後。
  // 「待驗證」不降級、也不另外前移。不改動輸入。
  var HIGH_RISK_RANK = { P0: 0, P1: 1 };

  function timeOf(item) {
    var t = Date.parse(item.date);
    return isNaN(t) ? -Infinity : t;
  }

  function highRisk(items) {
    if (!Array.isArray(items)) return [];
    return items.filter(function (it) {
      return it && typeof it === 'object' && own(HIGH_RISK_RANK, it.priority) !== undefined;
    }).sort(function (x, y) {
      var r = HIGH_RISK_RANK[x.priority] - HIGH_RISK_RANK[y.priority];
      if (r) return r;
      var tx = timeOf(x), ty = timeOf(y);
      if (tx !== ty) return tx < ty ? 1 : -1;
      var ix = String(x.id), iy = String(y.id);
      return ix < iy ? -1 : ix > iy ? 1 : 0;
    });
  }

  // 🔥 只用於已獨立確認的 P0 勒索事件(F-8)。「勒索事件」看 `ransom` 標籤,不看 `claimGroup`(第 25 張決議)。
  function isFire(item) {
    return !!item && item.priority === 'P0' && item.independentConfirmation === true &&
      Array.isArray(item.tags) && item.tags.indexOf('ransom') >= 0;
  }

  // 值班分析師(吉祥物)輪值(F-13、AC-F13):每次載入換下一位,首次造訪隨機起點,副值班是輪值序的下一位。
  // 純屬裝飾。鍵名和舊站不同:兩站同在 chinchiang.github.io 這個 origin,共用 localStorage。
  // 紀錄格式不符或越界時視同首訪;儲存空間不存在或存取拋例外時照常運作(AC-F07)。
  var ANALYSTS = ['sindy', 'neon', 'vita', 'anita', 'ruby', 'yumi', 'elisa'].map(function (id) {
    return { id: id, name: id.toUpperCase() };
  });
  var DUTY_KEY = 'dsvnext_duty_idx';

  function readDutyIndex(storage) {
    try {
      var v = storage.getItem(DUTY_KEY);           // Storage 只回傳字串或 null;regex 會擋掉 null
      return /^[0-9]$/.test(v) && +v < ANALYSTS.length ? +v : null;
    } catch (err) {
      return null;
    }
  }

  function rotateDuty(storage, rand) {
    var n = ANALYSTS.length;
    var prev = readDutyIndex(storage);
    var idx = prev === null ? Math.floor(rand() * n) : (prev + 1) % n;
    idx = idx >= 0 ? Math.min(idx, n - 1) : 0;                 // 也擋下 NaN
    try { storage.setItem(DUTY_KEY, String(idx)); } catch (err) { /* 沒有儲存空間也能運作 */ }
    return { duty: ANALYSTS[idx], deputy: ANALYSTS[(idx + 1) % n] };
  }

  // SOP 處置代號的說明文字(第 25 張決議 Q6)。單一來源是 SPEC.md 附錄 F 的「中文」欄,
  // tests/frontend/tabs.test.js 逐字核對;改附錄 F 時這張表要跟著改。Owner 與 SLA 由資料帶來,不在這裡。
  var SOP_TEXT = {
    'T-01': '緊急變更：24h 內修補或隔離對外邊界設備，不排入一般補丁週期',
    'T-02': 'OT 補償控制：zones/conduits 檢視、NDR 規則更新、遠端存取管制；補丁依 OT 維護窗',
    'T-03': '帳號防護：強制重設密碼＋撤銷全部 session/token，調查感染來源',
    'T-04': '三通道預先封鎖（Email/Proxy/DNS）＋啟動 takedown',
    'T-05': '第三方 IR：檢視互聯通道與跨組織帳號，啟動供應鏈應變',
    'T-05-VERIFY': '公司具名早期訊號：保存證據、聯繫內部窗口、2h 內尋找受害者聲明或獨立佐證；驗證前不得宣告遭入侵',
    'T-06': '高信心 C2 自動封鎖（FW/DNS），15 分鐘級（文字中的「15 分鐘級」是日後接上自動化後的目標，目前 SLA 為 24h）',
    'T-07': '暴露面收斂：關閉服務或完成風險核可',
    'T-08': '移交 PSIRT，依 CRA Art.14 通報時限辦理',
    HUNT: 'Threat Hunting / Detection Queue 人工判讀'
  };

  function sopText(code) {
    return own(SOP_TEXT, code) || '';
  }

  // 信心三重表示(F-7):顏色(class)、圖示、文字;線型由 CSS 依 class 決定。class 只取自這張表。
  var CONFIDENCE = {
    confirmed: { cls: 'confirmed', icon: '✔', label: '已證實' },
    credible: { cls: 'credible', icon: '◐', label: '可能' },
    unverified: { cls: 'unverified', icon: '?', label: '未核實' }
  };
  var CONFIDENCE_UNKNOWN = { cls: 'unknown', icon: '·', label: '信心未知' };

  // 資料時間一律以臺北時間的日期顯示;解析不了的不原樣顯示。
  function taipeiDate(value) {
    var t = Date.parse(value);
    return isNaN(t) ? '—' : new Date(t + 8 * 3600 * 1000).toISOString().slice(0, 10);
  }

  function createRenderer(e, u) {
    function list(v) { return Array.isArray(v) ? v : []; }

    // ── 卡片(第 25 張 S5;F-7、F-8、§5.6)──
    function kevMeta(it) {
      if (list(it.tags).indexOf('kev') < 0) return '';
      var ransom = it.kevRansom === true ? '已知被勒索使用' : '未知';   // Unknown 不等於「未被勒索使用」(AC-R02)
      return '<p class="meta">資產 ' + e(it.assets) + ' · 勒索使用:' + ransom + ' · 修補期限 ' + e(it.kevDueDate || '—') + '</p>' +
        '<p class="action">要求行動:' + e(it.kevRequiredAction) + '</p>';
    }

    function admiraltyChip(it) {
      var b = it.admiraltyBasis && typeof it.admiraltyBasis === 'object' ? it.admiraltyBasis : null;
      if (!b) return it.admiralty ? '<span class="adm">Admiralty ' + e(it.admiralty) + '</span>' : '';
      return '<details class="adm"><summary>Admiralty ' + e(it.admiralty) + '</summary>' +
        '<p>來源可靠度 ' + e(b.rel) + ':' + e(b.relZh) + '</p><p>資訊可信度 ' + e(b.cred) + ':' + e(b.credZh) + '</p></details>';
    }

    function sourcesLine(it) {
      var src = list(it.sources).filter(function (x) { return x && typeof x === 'object'; });
      var corr = it.corroboration;
      var corrText = typeof corr === 'number' && corr >= 1 && Math.floor(corr) === corr ? ' · 佐證 ' + e(corr) : '';
      return '<p class="sources">來源 ' + src.length + ':' + src.map(function (x) {
        return '<a href="' + u(x.url) + '" target="_blank" rel="noopener noreferrer">' + e(x.name) + '</a>';
      }).join('、') + corrText + '</p>';
    }

    function actionLine(it) {
      if (!it.action && !it.owner && !it.sla) return '';
      var sop = sopText(it.action);
      return '<p class="action">處置 <strong>' + e(it.action) + '</strong>' + (sop ? ' ' + e(sop) : '') +
        ' · Owner ' + e(it.owner) + ' · SLA ' + e(it.sla) + '</p>';
    }

    function retractionLine(it) {
      var r = list(it.confirmationRetractions);
      if (!r.length) return '';
      return '<p class="retracted">確認已撤回(' + r.map(function (x) {
        return e(taipeiDate(x && x.retractedAt));
      }).join('、') + ')</p>';
    }

    function renderCard(it) {
      it = it && typeof it === 'object' ? it : {};
      var conf = own(CONFIDENCE, it.confidence) || CONFIDENCE_UNKNOWN;
      var pending = it.unverifiedClaim === true;
      var badge = pending ? ' <span class="pending">待驗證</span>' :
        isFire(it) ? ' <span class="fire" aria-label="已獨立確認的勒索事件">🔥</span>' : '';
      return '<article class="card ' + (own(PRIORITY_CLASS, it.priority) || 'p9') + ' conf-' + conf.cls + '" data-id="' + e(it.id) + '">' +
        '<h3><span class="prio">' + e(it.priority) + '</span> <span class="rule">' + e(it.priorityRule) + '</span>' + badge +
        ' <a href="' + u(it.url) + '" target="_blank" rel="noopener noreferrer">' + e(it.title) + '</a></h3>' +
        '<div class="meta"><span class="conf conf-' + conf.cls + '"><span class="conf-icon" aria-hidden="true">' + conf.icon +
        '</span>' + conf.label + '</span> ' + admiraltyChip(it) + ' · 日期 ' + e(taipeiDate(it.date)) + '</div>' +
        '<p class="summary">' + e(it.summary) + '</p>' + kevMeta(it) + sourcesLine(it) + actionLine(it) + retractionLine(it) +
        '</article>';
    }

    function counts(prio) {
      var p = prio && typeof prio === 'object' ? prio : {};
      return '<section class="counts"><ul>' + ['P0', 'P1', 'P2', 'P3'].map(function (k) {
        return '<li class="' + PRIORITY_CLASS[k] + '">' + k + ' <strong>' + e(p[k] == null ? 0 : p[k]) + '</strong></li>';
      }).join('') + '</ul></section>';
    }

    function healthRow(h) {
      h = h && typeof h === 'object' ? h : {};
      var cls = own(STATUS_CLASS, h.status) || 'unk';
      var text = own(STATUS_TEXT, h.status);
      var note = [h.error, h.degraded].filter(function (x) { return x; }).join(' ; ');
      return '<tr><td>' + e(h.name_zh || h.key) + '</td><td class="status ' + cls + '">' + e(text || h.status) +
        '</td><td>' + e(h.items) + '</td><td>' + e(h.raw) + '</td><td>' + e(h.ms) + '</td><td>' + e(note) + '</td></tr>';
    }

    function health(rows) {
      return '<section class="health"><h2>來源健康</h2><table><thead><tr><th>來源</th><th>狀態</th><th>保留</th>' +
        '<th>原始</th><th>毫秒</th><th>備註</th></tr></thead><tbody>' + list(rows).map(healthRow).join('') +
        '</tbody></table></section>';
    }

    function card(it) {
      it = it && typeof it === 'object' ? it : {};
      var cls = own(PRIORITY_CLASS, it.priority) || 'p9';
      var ransom = it.kevRansom === true ? '已知被勒索使用' : '未知';   // Unknown 不等於「未被勒索使用」
      return '<article class="card ' + cls + '" data-id="' + e(it.id) + '">' +
        '<h3><span class="prio">' + e(it.priority) + '</span> <a href="' + u(it.url) +
        '" target="_blank" rel="noopener noreferrer">' + e(it.title) + '</a></h3>' +
        '<p class="meta">日期 ' + e(String(it.date == null ? '' : it.date).slice(0, 10)) + ' · 資產 ' + e(it.assets) +
        ' · 規則 ' + e(it.priorityRule) + ' · 勒索使用:' + ransom + ' · 修補期限 ' + e(it.kevDueDate || '—') + '</p>' +
        '<p class="summary">' + e(it.summary) + '</p>' +
        '<p class="action">要求行動:' + e(it.kevRequiredAction) + '</p></article>';
    }

    function renderApp(data) {
      data = data && typeof data === 'object' ? data : {};
      return '<header><h1>臺灣資安威脅情資</h1><p class="generated">資料時間(臺北):' + e(data.generatedAt) +
        '</p><p class="meta">規則版本 ' + e(data.rulesVersion) + ' · 結構版本 ' + e(data.schemaVersion) +
        ' · KEV 目錄共 ' + e(data.kevCatalogTotal) + ' 筆</p></header><main>' + counts(data.prioCounts) +
        health(data.health) + '<section class="cards"><h2>項目(' + e(list(data.items).length) + ')</h2>' +
        list(data.items).map(card).join('') + '</section></main>';
    }

    function renderError(message) {
      return '<main><p class="error">' + e(message) + '</p></main>';
    }

    return { renderApp: renderApp, renderError: renderError, renderCard: renderCard };
  }

  var renderer = createRenderer(esc, safeUrl);

  function start(win) {
    if (!win || !win.document || typeof win.fetch !== 'function') return;
    var target = win.document.getElementById('app');
    if (!target) return;
    win.fetch('data/latest.json', { cache: 'no-store' })
      .then(function (res) {
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      })
      .then(function (data) { target.innerHTML = renderer.renderApp(data); })
      .catch(function () { target.innerHTML = renderer.renderError('無法載入資料,請稍後重試。'); });
  }

  return {
    esc: esc, safeUrl: safeUrl, route: route, highRisk: highRisk, isFire: isFire, ANALYSTS: ANALYSTS, rotateDuty: rotateDuty, SOP_TEXT: SOP_TEXT, sopText: sopText, createRenderer: createRenderer,
    renderApp: renderer.renderApp, renderCard: renderer.renderCard, renderError: renderer.renderError, start: start,
    ALLOWED_TAGS: ['header', 'h1', 'h2', 'h3', 'p', 'main', 'section', 'ul', 'li', 'strong', 'table', 'thead',
      'tbody', 'tr', 'th', 'td', 'article', 'a', 'span', 'details', 'summary', 'div']
  };
});
