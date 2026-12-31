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

  var STATUS_CLASS = { stale: 'stale', ok: 'ok', error: 'err', unconfigured: 'unc', derived: 'der' };
  var STATUS_KEY = { stale: 'statusStale', ok: 'statusOk', error: 'statusError', unconfigured: 'statusUnconfigured', derived: 'statusDerived' };
  var PRIORITY_CLASS = { P0: 'p0', P1: 'p1', P2: 'p2', P3: 'p3' };
  // 確認清單的證據類型(SPEC §5.3)→ 字串表的鍵;表外的值原樣顯示
  var EVIDENCE_TYPE_KEY = { VICTIM_STATEMENT: 'evVictim', REGULATOR: 'evRegulator', LAW_ENFORCEMENT: 'evLaw',
    INDEPENDENT_REPORTING: 'evReporting' };

  function own(map, key) {
    return Object.prototype.hasOwnProperty.call(map, key) ? map[key] : undefined;
  }

  // 分頁表(SPEC §9.1):每一筆自帶 render(kit, data, duty),kit 是 createRenderer 提供、已綁定跳脫函式與當前語言字串表(kit.s)的工具。
  // 加分頁只要加一筆;第一筆是未知 hash 的預設分頁。`navAs` 表示不在導覽列出現、導覽時標示成哪個分頁。
  var VIEWS = [
    { id: 'overview', icon: '⌂', labelKey: 'viewOverview', shortKey: 'shortOverview', render: overviewView },
    { id: 'p1', icon: '!', labelKey: 'viewP1', short: 'P0/P1', badge: true, render: p1View },
    { id: 'tw', iconKey: 'iconTw', labelKey: 'viewTw', shortKey: 'shortTw', render: twView },
    { id: 'ot', icon: 'OT', labelKey: 'viewOt', short: 'OT', render: function (kit, data) { return tagView(kit, data, 'ot'); } },
    { id: 'dark', icon: 'DW', labelKey: 'viewDark', shortKey: 'shortDark', render: function (kit, data) { return darkView(kit, data, false); } },
    { id: 'dark-all', icon: 'DW', labelKey: 'viewDark', shortKey: 'shortDark', navAs: 'dark', render: function (kit, data) { return darkView(kit, data, true); } },
    { id: 'msft', icon: 'MS', labelKey: 'viewMsft', shortKey: 'shortMsft', render: function (kit, data) { return tagView(kit, data, 'msft'); } },
    { id: 'sector', icon: '▦', labelKey: 'viewSector', shortKey: 'shortSector', render: sectorView },
    { id: 'archive', icon: '▤', labelKey: 'viewArchive', shortKey: 'shortArchive', render: archiveView },
    { id: 'sources', icon: '◎', labelKey: 'viewSources', shortKey: 'shortSources', render: sourcesView }
  ];


  function sourceStatus(h) {
    return h.status === 'ok' && Number.isInteger(h.staleDays) && h.staleDays > 0 ? 'stale' : h.status;
  }

  function overviewView(kit, data, duty) {
    var prio = kit.obj(data.prioCounts), conf = kit.obj(data.confCounts), fresh = kit.obj(data.newCounts), health = data.health;
    var high = highRisk(data.items, data.generatedAt), s = kit.s;
    return kit.hero(duty) +
      '<section class="ops"><h2>' + s.opsTitle + '</h2><ul class="tiles">' +
      kit.tile('p0', 'P0', prio.P0) + kit.tile('p1', 'P1', prio.P1) + kit.tile('p2', 'P2', prio.P2) + kit.tile('p3', 'P3', prio.P3) +
      kit.tile('conf-confirmed', s.confConfirmed, conf.confirmed) + kit.tile('conf-credible', s.confCredible, conf.credible) +
      kit.tile('conf-unverified', s.confUnverified, conf.unverified) + kit.tile('new', s.newThisRound, fresh.total) +
      kit.tile('ok', s.statusOk, kit.countStatus(health, 'ok')) + kit.tile('err', s.statusError, kit.countStatus(health, 'error')) +
      kit.tile('stale', s.statusStale, kit.countStatus(health, 'stale')) +
      kit.tile('unc', s.statusUnconfigured, kit.countStatus(health, 'unconfigured')) +
      '</ul></section>' + kpiTiles(kit, data) + zoneTiles(kit, data) + '<section class="latest"><h2>' + s.latestTitle + '</h2>' +
      (high.length ? high.slice(0, OVERVIEW_TOP).map(function (it) { return kit.renderCard(it); }).join('') +
        '<a class="more" href="#p1">' + fmt(s.moreAll, { n: high.length }) + '</a>' : '<p class="empty">' + s.emptyHigh + '</p>') +
      '</section>';
  }

  function windowTitle(s, data) {
    return typeof data.kpiWindowDays === 'number' ? fmt(s.kpiTitle, { n: data.kpiWindowDays }) : s.kpiTitleBare;
  }

  // KPI 磚(§6.8、§5.8;M2 第 07 張):勒索外洩、未核實宣稱,加上名單各群組。群組名稱與鍵一律讀 watchlistMeta(不寫死),
  // 值只認數字(tile 對非數字顯示 —;原型鏈上的鍵取到的是函式或物件,也會顯示 —);class 固定,不取自資料
  function kpiTiles(kit, data) {
    var s = kit.s, kpis = kit.obj(data.kpis);
    var groups = kit.list(data.watchlistMeta).map(kit.obj).filter(function (g) { return typeof g.kpiKey === 'string'; });
    var title = windowTitle(s, data);
    var trend = kit.obj(data.trend), days = kit.list(trend.days), series = kit.obj(trend.series);
    var drawn = [];                                             // 有畫出走勢的 [標籤, 序列],表格用同一批
    var tile = function (label, key) {
      var chart = spark(kit, days, series[key]);
      if (chart) drawn.push([label, series[key]]);
      return kit.tile('kpi', label, kpis[key], chart);
    };
    var tiles = tile(s.kpiRansomLeak, 'ransomLeak') + tile(s.kpiUnverified, 'unverified') +
      groups.map(function (g) { return tile(kit.e(pickByLang(kit.lang, g.en, g.zh, g.kpiKey)), g.kpiKey); }).join('');
    return '<section class="kpis"><h2>' + title + '</h2><p class="muted">' + s.countBasis + '</p><ul class="tiles">' + tiles + '</ul>' +
      (drawn.length ? trendTable(kit, days, drawn) : '<p class="empty">' + s.trendEmpty + '</p>') + '</section>';
  }

  var SPARK_CAP = 5;
  // 走勢的表格檢視(無障礙):一天一列,欄位是有畫出走勢的 KPI;標籤已跳脫,日期與數值已在 spark 檢查過
  function trendTable(kit, days, drawn) {
    var s = kit.s;
    return '<details class="trend-table"><summary>' + s.trendTable + '</summary><table><thead><tr><th>' + s.trendDate + '</th>' +
      drawn.map(function (d) { return '<th>' + d[0] + '</th>'; }).join('') + '</tr></thead><tbody>' +
      days.map(function (day, n) {
        return '<tr><td>' + day + '</td>' + drawn.map(function (d) { return '<td>' + d[1][n] + '</td>'; }).join('') + '</tr>';
      }).join('') + '</tbody></table></details>';
  }

  // 30 天迷你長條(第 08 張決議 W1):白名單不允許 svg 與 style,高度用固定類別 h0～h5(SPARK_CAP 件以上封頂,提示仍寫實數);
  // 所有磚共用同一個刻度。日期與件數只取通過檢查的值,形狀不對就不畫
  var DAY = /^\d{4}-\d{2}-\d{2}$/;
  function spark(kit, days, counts) {
    var s = kit.s;
    var ok = days.length > 0 && days.every(function (d) { return typeof d === 'string' && DAY.test(d); }) &&
      Array.isArray(counts) && counts.length === days.length &&
      counts.every(function (c) { return typeof c === 'number' && c >= 0 && Math.floor(c) === c; });
    if (!ok) return '';                                        // 缺漏或形狀不對:這塊磚不畫走勢
    return '<span class="spark">' + days.map(function (day, n) {
      var c = counts[n];
      // day 已通過 DAY 的 YYYY-MM-DD 檢查、c 是非負整數,不含需要跳脫的字元
      return '<span class="bar h' + Math.min(c, SPARK_CAP) + '" title="' + day + ' · ' +
        (c === 1 ? fmt(s.trendCountOne, { n: c }) : fmt(s.trendCount, { n: c })) + '"></span>';
    }).join('') + '</span>';
  }

  // 分區磚(第 26 張決議 7):臺灣專區筆數、暗網「相關/全部」筆數,點了切到該分頁
  function zoneTiles(kit, data) {
    var zone = function (href, label, value) {
      return '<li class="tile zone"><a href="' + href + '"><span>' + label + '</span> <strong>' + value + '</strong></a></li>';
    };
    var s = kit.s;
    return '<section class="zones"><h2>' + s.zonesTitle + '</h2><ul class="tiles zone-tiles">' +
      zone('#tw', s.viewTw, twItems(data.items).length) +
      zone('#ot', s.viewOt, tagItems(data.items, 'ot').length) +
      zone('#dark', s.viewDark, fmt(s.zoneDarkValue, { rel: darkItems(data.items, false).length, all: darkItems(data.items, true).length })) +
      zone('#msft', s.viewMsft, tagItems(data.items, 'msft').length) +
      zone('#sector', s.viewSector, anyGroupItems(kit, data).length) +
      '</ul></section>';
  }

  // P1 分三段(F-17;M4 第 43 張,只改呈現、不改優先序):其他規則的 P1 → 期限未到或本輪新增的 KEV → 收合的其餘 KEV。
  // high 已由 highRisk 排成這個順序。
  function p1View(kit, data) {
    var s = kit.s, now = data.generatedAt;
    var high = highRisk(data.items, now);
    var p1 = high.filter(function (it) { return it.priority === 'P1'; });
    var cards = function (bucket) {
      return p1.filter(function (it) { return p1Bucket(it, now) === bucket; }).map(function (it) { return kit.renderCard(it); });
    };
    var open = cards('kevOpen'), rest = cards('kevRest');
    var body = cards('other').join('') +
      (open.length ? '<p class="seg-label">' + fmt(s.kevOpenLabel, { n: open.length }) + '</p>' + open.join('') : '') +
      (rest.length ? '<details class="kev-rest"><summary class="kev-rest-toggle">' + fmt(s.kevRestTitle, { n: rest.length }) + '</summary>' + rest.join('') + '</details>' : '');
    return '<p class="notice">' + s.claimNotice + '</p>' + kit.prioSection(high, 'P0') +
      '<section class="prio-list"><h2>P1(' + p1.length + ')</h2>' + (body || '<p class="empty">' + fmt(s.emptyPrio, { prio: 'P1' }) + '</p>') + '</section>';
  }

  function twItems(items) {
    return sortItems(items).filter(isTaiwan);
  }

  // OT/ICS 官方預警與研究資源(M4 第 12 張 D1;沿用舊庫 OT_REFS 的連結與說明,英文版名稱另譯)。
  // source 是對應的來源代號:本輪健康表裡它的狀態是 ok 才標「自動收集」(舊庫寫死旗標,來源停收時會說謊)
  var OT_REFS = [
    { zh: '官方與政府級預警', en: 'Official / government advisories', links: [
      { zh: 'CISA ICS Advisories', source: 'cisa_ics', en: 'CISA ICS Advisories', url: 'https://www.cisa.gov/news-events/ics-advisories',
        descZh: '最權威的 ICS/OT 漏洞預警(PLC/SCADA/HMI),幾乎每日更新', descEn: 'Most authoritative ICS/OT advisories, near-daily' },
      { zh: 'CISA KEV(ICS 交叉比對)', source: 'cisa_kev', en: 'CISA KEV (ICS cross-check)', url: 'https://www.cisa.gov/known-exploited-vulnerabilities-catalog',
        descZh: '已確認遭利用漏洞;與 ICS Advisories 交叉比對定修補優先序', descEn: 'Known-exploited list; cross-check with ICS advisories' },
      { zh: 'CISA ICS 專區', en: 'CISA ICS topic', url: 'https://www.cisa.gov/topics/industrial-control-systems',
        descZh: 'ICS 指導文件、醫療設備建議與最佳實務', descEn: 'ICS guidance, medical-device advisories, best practices' },
      { zh: 'ICS Advisory Project', en: 'ICS Advisory Project', url: 'https://www.icsadvisoryproject.com/',
        descZh: '開源 Dashboard+CSV,含 KEV 關聯分析,適合建立資產漏洞對應', descEn: 'Open dashboard + CSV with KEV correlation' }] },
    { zh: '專業 OT/ICS 威脅研究機構', en: 'OT/ICS threat research', links: [
      { zh: 'Dragos Blog', source: 'research_dragos', en: 'Dragos Blog', url: 'https://www.dragos.com/blog',
        descZh: '工業威脅組織(PIPEDREAM/KAMACITE 等)與勒索對工業影響,常結合 ATT&CK for ICS', descEn: 'Industrial threat groups & ransomware impact analyses' },
      { zh: 'Claroty Team82', source: 'research_team82', en: 'Claroty Team82', url: 'https://claroty.com/team82',
        descZh: '漏洞研究與 CPS 攻擊鏈分析,遠端存取協議濫用/HMI 暴露', descEn: 'Vuln research & CPS attack-chain analysis' },
      { zh: 'Nozomi Networks Labs', source: 'research_nozomi', en: 'Nozomi Networks Labs', url: 'https://www.nozominetworks.com/blog',
        descZh: 'OT/IoT Security Report:協議漏洞、攻擊趨勢與實例', descEn: 'OT/IoT security reports: protocol vulns & trends' },
      { zh: 'SANS ICS(+@SANSICS)', source: 'research_sansics', en: 'SANS ICS (+@SANSICS)', url: 'https://www.sans.org/industrial-control-systems-security/',
        descZh: 'State of ICS/OT Security 年度調查、5 Critical Controls 實務指引', descEn: 'Annual ICS/OT survey & 5 Critical Controls' }] },
    { zh: '產業新聞與專題媒體', en: 'Industry news & features', links: [
      { zh: 'SecurityWeek ICS/OT', source: 'ot_securityweek', en: 'SecurityWeek ICS/OT', url: 'https://www.securityweek.com/category/ics-ot/',
        descZh: '長期追蹤 ICS 漏洞、事件與 ICS Cybersecurity Conference', descEn: 'Long-running ICS vuln & incident coverage' },
      { zh: 'Industrial Cyber', source: 'ot_industrialcyber', en: 'Industrial Cyber', url: 'https://industrialcyber.co/',
        descZh: 'OT/ICS/SCADA 新聞與報告,更新頻率高', descEn: 'High-frequency OT/ICS/SCADA news' },
      { zh: 'Dark Reading ICS/OT', source: 'ot_darkreading', en: 'Dark Reading ICS/OT', url: 'https://www.darkreading.com/ics-ot-security',
        descZh: '實際攻擊案例、國家級威脅與技術分析', descEn: 'Attack cases, nation-state threats, analysis' },
      { zh: 'THN ICS Security 標籤', source: 'news_hackernews', en: 'THN ICS Security label', url: 'https://thehackernews.com/search/label/ICS%20Security',
        descZh: '重大漏洞與事件快訊(經 THN 主 feed 相關性過濾)', descEn: 'Fast ICS coverage (via THN main feed filter)' }] },
    { zh: '框架與知識庫', en: 'Frameworks & knowledge bases', links: [
      { zh: 'MITRE ATT&CK for ICS', en: 'MITRE ATT&CK for ICS', url: 'https://attack.mitre.org/matrices/ics/',
        descZh: 'ICS 專屬戰術/技術矩陣(含 Inhibit Response Function),偵測工程與威脅建模基準', descEn: 'ICS-specific tactics/techniques matrix for detection engineering' }] }
  ];

  function otRefs(kit, data) {
    var en = kit.lang === 'en';
    // 本輪收集成功(ok;降級也是 ok)的來源鍵。error、unconfigured 不算:來源停收時不該還標「自動收集」(D11)
    var healthKeys = kit.list(data.health).map(function (h) { return h && sourceStatus(h) === 'ok' && typeof h.key === 'string' ? h.key : null; });
    return '<section class="ot-refs"><h2>' + kit.s.otRefsTitle + '</h2><p class="note">' + kit.s.otRefsNote + '</p>' + OT_REFS.map(function (g) {
      return '<h3>' + kit.e(en ? g.en : g.zh) + '</h3><ul class="refs">' + g.links.map(function (l) {
        var auto = healthKeys.indexOf(l.source) >= 0 ? '<span class="auto">' + kit.s.otAuto + '</span>' : '';
        return '<li><a href="' + kit.u(l.url) + '" target="_blank" rel="noopener noreferrer">' + kit.e(en ? l.en : l.zh) + '</a>' + auto +
          '<span class="ref-desc">' + kit.e(en ? l.descEn : l.descZh) + '</span></li>';
      }).join('') + '</ul>';
    }).join('') + '</section>';
  }

  // OT/ICS 與微軟專區(M4 第 12 張 D3):以後端的衍生標籤 ot/msft 過濾(hasTag 只認陣列裡的字串)
  function tagItems(items, tag) {
    return sortItems(items).filter(function (it) { return hasTag(it, tag); });
  }

  function tagView(kit, data, tag) {
    var rows = tagItems(data.items, tag), s = kit.s, ot = tag === 'ot';
    var title = ot ? fmt(s.otTitle, { n: rows.length }) : fmt(s.msftTitle, { n: rows.length });
    return (rows.some(isDarkweb) ? '<p class="notice">' + s.claimNotice + '</p>' : '') + (ot ? otRefs(kit, data) : '<section class="msft-note"><h2>' + s.msftNoteTitle + '</h2><p>' + s.msftNoteBody + '</p></section>') +
      '<section class="' + tag + '-list"><h2>' + title + '</h2>' +
      (rows.length ? rows.map(function (it) { return kit.renderCard(it); }).join('') :
        '<p class="empty">' + (ot ? s.emptyOt : s.emptyMsft) + '</p>') + '</section>';
  }

  function twView(kit, data) {
    var rows = twItems(data.items);
    var hasClaims = rows.some(isDarkweb), s = kit.s;           // 含暗網宣稱時也要 leak site 提示
    return (hasClaims ? '<p class="notice">' + s.claimNotice + '</p>' : '') + '<section class="tw-list"><h2>' +
      fmt(s.twTitle, { n: rows.length }) + '</h2>' +
      (rows.length ? rows.map(function (it) { return kit.renderCard(it); }).join('') : '<p class="empty">' + s.emptyTw + '</p>') + '</section>';
  }

  // 群組分頁(§9.1 sector、F-15;第 10 張決議 D1～D8):各群組一段(時間窗、以群組名稱為標籤的 KPI 磚與走勢、監控範圍、清單),
  // 頁尾是共用的勒索面板與監控名單廠商產品漏洞。群組名稱、子產業、公司名全部讀 watchlistMeta,不寫死。
  function metaGroups(kit, data) {
    return kit.list(data.watchlistMeta).map(kit.obj).filter(function (g) { return typeof g.id === 'string' && g.id; });
  }

  // 名單裡的名稱(中文版 zh→en→id,英文版 en→zh→id),已跳脫
  function nameOf(kit, x) {
    return kit.e(pickByLang(kit.lang, x.en, x.zh, x.id));
  }

  // 任一群組清單內的項目(去重,保留 sortItems 順序)
  function anyGroupItems(kit, data) {
    var ids = metaGroups(kit, data).map(function (g) { return g.id; });
    return sortItems(data.items).filter(function (it) {
      return ids.some(function (gid) { return isGroupItem(it, gid); });
    });
  }

  // 群組 id → 子產業 id → 已跳脫的子產業名稱;卡片在命中公司旁標示用
  function subsectorLabels(kit, groups) {
    var byGroup = {};
    groups.forEach(function (g) {
      var subs = {};
      kit.list(g.subsectors).map(kit.obj).forEach(function (x) { if (typeof x.id === 'string') subs[x.id] = nameOf(kit, x); });
      byGroup[g.id] = subs;
    });
    return function (c) {
      var subs = own(byGroup, c.sector);
      return (subs && own(subs, c.sub)) || '';
    };
  }

  function groupScope(kit, g) {
    var s = kit.s, named = function (x) { return nameOf(kit, x); };
    var subs = kit.list(g.subsectors).map(kit.obj).map(named).filter(function (n) { return n; });
    var members = kit.list(g.members).map(kit.obj).map(named).filter(function (n) { return n; });
    return '<div class="scope-box"><h3>' + s.scopeTitle + '</h3>' +
      (subs.length ? '<p>' + s.scopeSubsectors + subs.join(s.listSep) + '</p>' : '') +
      (members.length ? '<p>' + s.scopeMembers + members.join(s.listSep) + '</p>' : '') +
      (typeof g.companies === 'number' ? '<p class="count">' + fmt(s.scopeCount, { n: kit.e(g.companies) }) + '</p>' : '') + '</div>';
  }

  function cardList(kit, rows, opt) {
    return rows.map(function (it) { return kit.renderCard(it, opt); }).join('');
  }

  function cardsOrEmpty(kit, rows, opt, emptyText) {
    return rows.length ? cardList(kit, rows, opt) : '<p class="empty">' + emptyText + '</p>';
  }

  // 勒索面板的「待驗證」段(沿用舊站):信心未核實、或是 leak site 宣稱。卡片上的「待驗證」徽章只看 unverifiedClaim(F-8),
  // 兩者刻意不同:面板分段要把未核實的新聞也放到待驗證,徽章只標宣稱本身
  function isPendingClaim(item) {
    return item.confidence === 'unverified' || item.unverifiedClaim === true;
  }

  function groupSection(kit, data, g, opt) {
    var s = kit.s, name = nameOf(kit, g), rows = groupItems(data.items, g.id), key = typeof g.kpiKey === 'string' ? g.kpiKey : null;
    var kpi = '';
    if (key) {
      var trend = kit.obj(data.trend), days = kit.list(trend.days), counts = own(kit.obj(trend.series), key);
      var chart = spark(kit, days, counts);
      kpi = '<h3>' + windowTitle(s, data) + '</h3><ul class="tiles">' + kit.tile('kpi', name, own(kit.obj(data.kpis), key), chart) + '</ul>' +
        (chart ? trendTable(kit, days, [[name, counts]]) : '');
    }
    return '<section class="group"><h2>' + name + '</h2>' + kpi + groupScope(kit, g) +
      '<h3>' + fmt(s.groupListTitle, { n: rows.length }) + '</h3>' + cardsOrEmpty(kit, rows, opt, s.emptyGroup) + '</section>';
  }

  function sectorView(kit, data) {
    var s = kit.s, groups = metaGroups(kit, data), opt = { sub: subsectorLabels(kit, groups) };
    var ransom = pinRansom(anyGroupItems(kit, data).filter(function (it) {
      return hasTag(it, 'ransom') && (rankOf(it) <= 1 || !!it.claimStatus);
    }));
    var firm = ransom.filter(function (it) { return !isPendingClaim(it); }), pending = ransom.filter(isPendingClaim);
    var vulns = sortItems(data.items).filter(function (it) {
      return hasTag(it, 'vuln') && Array.isArray(it.matchedCompanies) && it.matchedCompanies.length > 0;
    });
    return '<p class="notice">' + s.claimNotice + '</p>' +
      (groups.length ? groups.map(function (g) { return groupSection(kit, data, g, opt); }).join('') : '<p class="empty">' + s.emptyGroups + '</p>') +
      '<section class="ransom-panel"><h2>' + fmt(s.ransomTitle, { n: ransom.length }) + '</h2>' +
      (ransom.length ? cardList(kit, firm, opt) +
        (pending.length ? '<h3 class="pending-head">' + s.ransomPending + '</h3>' + cardList(kit, pending, opt) : '')
        : '<p class="empty">' + s.emptyRansom + '</p>') + '</section>' +
      '<section class="watch-vuln"><h2>' + fmt(s.watchVulnTitle, { n: vulns.length }) + '</h2>' + cardsOrEmpty(kit, vulns, opt, s.emptyWatchVuln) +
      '</section>';
  }

  // 暗網分頁(§6.12):預設只列臺灣或監控名單相關,#dark-all 列全部;以連結切換,可分享、重新整理也保留
  function scopeLink(href, label, on) {
    return '<a class="scope-item' + (on ? ' active' : '') + '" href="' + href + '"' + (on ? ' aria-current="true"' : '') + '>' +
      label + '</a>';
  }

  function darkView(kit, data, all) {
    var related = darkItems(data.items, false), every = darkItems(data.items, true), rows = all ? every : related, s = kit.s;
    var empty = !every.length ? '<p class="empty">' + s.emptyDarkNone + '</p>' :
      '<p class="empty">' + s.emptyDarkRelated + '<a href="#dark-all">' + fmt(s.moreAll, { n: every.length }) + '</a></p>';
    return '<p class="notice">' + s.claimNotice + '</p><nav class="scope" aria-label="' + s.darkScopeLabel + '">' +
      scopeLink('#dark', fmt(s.darkScopeRelated, { n: related.length }), !all) +
      scopeLink('#dark-all', fmt(s.darkScopeAll, { n: every.length }), all) +
      '</nav><section class="dark-list">' + (rows.length ? rows.map(function (it) { return kit.renderCard(it); }).join('') : empty) + '</section>';
  }

  function sourcesView(kit, data) {
    var rows = kit.list(data.health), s = kit.s;
    var head = [s.thSource, s.thTier, s.thStatus, s.thItems, s.thRaw, s.thMs, s.thLast, s.thNotes]
      .map(function (h) { return '<th>' + h + '</th>'; }).join('');
    return '<section class="health"><h2>' + s.healthTitle + '</h2>' + (rows.length ?
      '<table><thead><tr>' + head + '</tr></thead><tbody>' + rows.map(kit.sourceRow).join('') + '</tbody></table>' :
      '<p class="empty">' + s.emptyHealth + '</p>') + '</section>' +
      '<section class="admiralty"><h2>' + s.admiraltyTitle + '</h2><p>' + s.admiralty + '</p></section>';
  }
  // 封存分頁(§9.1、F-3;M2 第 14 張)。封存狀態由 start() 持有並傳進來(決議 Q1～Q4):index 是 archive/index.json,
  // months[月份] 是 {items} / {failed} / {loading};month 是 hash 選的月份(已通過 archiveMonth 檢查),沒有就看索引最新的月份。
  // 月份字串只收 YYYY-MM、筆數只收非負整數,才進網址與畫面
  var ARCH_PRIOS = ['P0', 'P1', 'P2', 'P3'];
  var ARCH_CONFS = [['all', 'archAll'], ['confirmed', 'confConfirmed'], ['credible', 'confCredible'], ['unverified', 'confUnverified']];

  // 索引的月份(畫面與 start() 共用這一處):只收 YYYY-MM、不重複,新到舊
  function indexMonths(index) {
    var seen = {}, months = index && typeof index === 'object' && Array.isArray(index.months) ? index.months : [];
    return months.filter(function (m) {
      if (!m || typeof m !== 'object' || typeof m.month !== 'string' || !MONTH.test(m.month) || own(seen, m.month)) return false;
      seen[m.month] = true;
      return true;
    }).sort(function (a, b) { return a.month < b.month ? 1 : -1; });
  }

  function archiveView(kit, data, duty, arch) {
    var s = kit.s;
    arch = kit.obj(arch);
    var head = '<section class="archive"><h2>' + s.viewArchive + '</h2><p>' + s.archIntro + '</p>';
    if (arch.indexFailed) return head + archError(s, s.archIndexFail, 'index') + '</section>';
    if (!arch.index) return head + '<p class="empty">' + s.archLoading + '</p></section>';
    var months = indexMonths(arch.index);
    if (!months.length) return head + '<p class="empty">' + s.archNone + '</p></section>';
    var month = typeof arch.month === 'string' && MONTH.test(arch.month) ? arch.month : months[0].month;
    var nav = '<nav class="arch-months" aria-label="' + s.archMonths + '">' + months.map(function (m) {
      var on = m.month === month, n = m.count;
      return '<a class="arch-month' + (on ? ' active' : '') + '" href="#archive/' + kit.e(m.month) + '"' + (on ? ' aria-current="page"' : '') +
        '>' + kit.e(m.month) + '<span class="cnt">' + (typeof n === 'number' && n >= 0 && Math.floor(n) === n ? kit.e(n) : '—') + '</span></a>';
    }).join('') + '</nav>';
    return head + nav + archiveMonthSection(kit, arch, month, months) + '</section>';
  }

  function archError(s, message, which) {
    return '<div class="error-box"><p>' + message + '</p><button type="button" class="arch-retry" data-arch-retry="' +
      which + '">' + s.retry + '</button></div>';
  }

  function archiveMonthSection(kit, arch, month, months) {
    var s = kit.s, shown = kit.e(month);
    if (!months.some(function (m) { return m.month === month; })) return '<p class="empty">' + fmt(s.archNotListed, { m: shown }) + '</p>';
    var state = own(kit.obj(arch.months), month);
    if (!state || state.loading) return '<p class="empty">' + fmt(s.archMonthLoading, { m: shown }) + '</p>';
    if (state.failed) return archError(s, fmt(s.archMonthFail, { m: shown }), 'month');
    var prios = kit.list(arch.prio), conf = typeof arch.conf === 'string' ? arch.conf : 'all';
    var parts = archParts(kit, arch, month, state);
    // 筆數與結果區各自一個容器:打字時 start() 只改寫這兩處,搜尋框那個節點不動(輸入法組字不被打斷;第 21 張決議 1)
    return archFilters(s, prios, conf) + archSearchBox(s) +
      '<p class="arch-count" aria-live="polite">' + parts.count + '</p><div class="arch-results">' + parts.results + '</div>';
  }

  // 選定月份經搜尋與篩選後的兩段:筆數那一行的文字、結果區的 HTML(卡片、空訊息、「顯示更多」)
  function archParts(kit, arch, month, state) {
    var s = kit.s;
    var prios = kit.list(arch.prio), conf = typeof arch.conf === 'string' ? arch.conf : 'all', tokens = archTokens(arch.q);
    var allPrios = ARCH_PRIOS.every(function (p) { return prios.indexOf(p) >= 0; });   // 全選時不濾:缺漏或未知的優先序照常列出
    var rows = sortItems(kit.list(state.items).filter(function (it) {
      return it && (allPrios || prios.indexOf(it.priority) >= 0) && (conf === 'all' || it.confidence === conf) && archMatches(it, tokens);
    }));
    var limit = typeof arch.limit === 'number' && arch.limit > 0 ? arch.limit : ARCH_PAGE;
    var page = rows.slice(0, limit);
    return {
      count: fmt(s.archCount, { m: kit.e(month), n: page.length, total: rows.length }),
      results: (page.length ? page.map(function (it) { return kit.renderCard(it); }).join('') :
        '<p class="empty">' + (tokens.length ? s.archNoMatch : s.archEmpty) + '</p>') +
        (rows.length > limit ? '<button type="button" class="arch-more">' + s.archMore + '</button>' : '')
    };
  }

  // 目前該畫的月份與它的讀取結果;索引或月份還沒讀到、讀取失敗、月份不在索引時回 null(那時畫面上沒有搜尋框與結果區)
  function archCurrent(kit, arch) {
    arch = kit.obj(arch);
    if (arch.indexFailed || !arch.index) return null;
    var months = indexMonths(arch.index);
    if (!months.length) return null;
    var month = typeof arch.month === 'string' && MONTH.test(arch.month) ? arch.month : months[0].month;
    if (!months.some(function (m) { return m.month === month; })) return null;
    var state = own(kit.obj(arch.months), month);
    return state && !state.loading && !state.failed ? { month: month, state: state } : null;
  }

  // ── 封存搜尋(§9.1;M2 第 21 張)──
  // 關鍵字切成詞:NFKC(全形英數視同半形)、小寫、空白分隔;只取前 ARCH_Q_MAX 個字。不是字串就沒有詞。
  var ARCH_Q_MAX = 100;
  function archFold(v) {
    var t = String(v);
    return (typeof t.normalize === 'function' ? t.normalize('NFKC') : t).toLowerCase();
  }
  function archTokens(q) {
    if (typeof q !== 'string') return [];
    return archFold(q.slice(0, ARCH_Q_MAX)).split(/\s+/).filter(function (t) { return t; });
  }
  // 只比對卡片上看得到的文字(決議 3):標題、摘要、CVE、受影響產品、集團、監控名單公司的中英名、來源名稱、標籤。
  // id、來源代號、網址、負責單位等不比對——搜得到卻在卡片上找不到那個字,會讓人困惑。
  function archHay(it) {
    var parts = [it.title, it.summary, it.cve, it.assets, it.group];
    (Array.isArray(it.matchedCompanies) ? it.matchedCompanies : []).forEach(function (c) { if (c && typeof c === 'object') parts.push(c.zh, c.en); });
    (Array.isArray(it.sources) ? it.sources : []).forEach(function (x) { if (x && typeof x === 'object') parts.push(x.name); });
    (Array.isArray(it.tags) ? it.tags : []).forEach(function (t) { parts.push(t); });
    return archFold(parts.filter(function (x) { return typeof x === 'string'; }).join('\n'));
  }
  function archMatches(it, tokens) {
    if (!tokens.length) return true;
    var hay = archHay(it);
    return tokens.every(function (t) { return hay.indexOf(t) >= 0; });
  }
  // 搜尋框:屬性值都是固定字串。**不帶 value**——使用者打的字不經 HTML,start() 以 DOM 屬性放回(決議 4)
  function archSearchBox(s) {
    return '<input type="search" class="arch-search" aria-label="' + s.archSearch + '" placeholder="' + s.archSearchHint +
      '" maxlength="' + ARCH_Q_MAX + '" autocomplete="off">';
  }

  // 篩選鈕:值都是固定清單(不取自資料);狀態以 aria-pressed 標示,點擊由 start() 處理
  function archFilters(s, prios, conf) {
    return '<div class="arch-filters"><span class="arch-flabel">' + s.archPrio + '</span>' + ARCH_PRIOS.map(function (p) {
      return '<button type="button" class="arch-prio ' + PRIORITY_CLASS[p] + '" data-arch-prio="' + p + '" aria-pressed="' +
        (prios.indexOf(p) >= 0) + '">' + p + '</button>';
    }).join('') + '<span class="arch-flabel">' + s.archConf + '</span>' + ARCH_CONFS.map(function (c) {
      return '<button type="button" class="arch-conf" data-arch-conf="' + c[0] + '" aria-pressed="' + (conf === c[0]) + '">' +
        s[c[1]] + '</button>';
    }).join('') + '</div>';
  }
  var ARCH_PAGE = 50;

  // 索引裡最新的合法月份;沒有就是 null
  function newestMonth(index) {
    var months = indexMonths(index);
    return months.length ? months[0].month : null;
  }

  function inIndex(index, month) {
    return indexMonths(index).some(function (m) { return m.month === month; });
  }

  var VIEW_IDS = VIEWS.map(function (v) { return v.id; });

  function viewOf(id) {
    return VIEWS[Math.max(0, VIEW_IDS.indexOf(id))];
  }

  function route(hash) {
    var id = typeof hash === 'string' && hash.charAt(0) === '#' ? hash.slice(1) : '';
    if (id.indexOf('archive/') === 0) return 'archive';         // 封存分頁的月份(M2 第 14 張):月份格式另由 archiveMonth 檢查
    return VIEW_IDS.indexOf(id) >= 0 ? id : 'overview';
  }

  // 封存分頁選的月份(`#archive/YYYY-MM`;M2 第 14 張決議 Q1)。格式不對(含全形數字)時回 null,改看索引最新的月份
  var MONTH = /^[0-9]{4}-(0[1-9]|1[0-2])$/;
  function archiveMonth(hash) {
    var m = typeof hash === 'string' ? /^#archive\/(.*)$/.exec(hash) : null;
    return m && MONTH.test(m[1]) ? m[1] : null;
  }

  // 日期先解析成時間再比(實際資料有的帶微秒、時區也可能不同);解析不了的排在同級最後。
  var PRIORITY_RANK = { P0: 0, P1: 1, P2: 2, P3: 3 };

  function rankOf(item) {
    var r = own(PRIORITY_RANK, item.priority);
    return r === undefined ? 4 : r;                            // 未知優先序排最後
  }

  function timeOf(item) {
    var t = Date.parse(item.date);
    return isNaN(t) ? -Infinity : t;
  }

  // 清單排序(第 25、26 張決議):P0 → P3;同級依日期新到舊;同時刻依 id。略過非物件,不改動輸入。
  function sortItems(items) {
    if (!Array.isArray(items)) return [];
    return items.filter(function (it) { return it && typeof it === 'object'; }).sort(function (x, y) {
      var r = rankOf(x) - rankOf(y);
      if (r) return r;
      var tx = timeOf(x), ty = timeOf(y);
      if (tx !== ty) return tx < ty ? 1 : -1;
      var ix = String(x.id), iy = String(y.id);
      return ix < iy ? -1 : ix > iy ? 1 : 0;
    });
  }

  // P1 的分段(F-17;M4 第 43 張):因 R-KEV 成為 P1 的項目佔 P1 的九成,分開呈現,其他規則的 P1 才不被埋住。
  // 'other' = 其他規則;'kevOpen' = R-KEV 且 CISA 期限(kevDueDate)還沒到(含當天)或本輪新增;'kevRest' = 其餘 R-KEV。
  // 「今天」取資料的 generatedAt 換成臺北日期,不讀瀏覽器時鐘;期限或 generatedAt 讀不懂時不當成「還沒到」。
  // 期限是 CISA 對美國聯邦機關訂的,只用來排順序,不表示讀者的單位有這項資產或已逾期(INV-14)。
  var ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
  function p1Bucket(item, generatedAt) {
    if (!item || item.priorityRule !== 'R-KEV') return 'other';
    if (item.isNew === true) return 'kevOpen';
    var iso = taipeiIso(generatedAt), due = item.kevDueDate;
    var known = typeof due === 'string' && ISO_DAY.test(due) && !isNaN(Date.parse(due));
    return iso && known && due >= iso.slice(0, 10) ? 'kevOpen' : 'kevRest';
  }

  var P1_BUCKET_RANK = { other: 1, kevOpen: 2, kevRest: 3 };
  function highRank(item, generatedAt) {
    return rankOf(item) === 0 ? 0 : P1_BUCKET_RANK[p1Bucket(item, generatedAt)];
  }

  // P0/P1 清單;「待驗證」不降級、也不另外前移。順序:P0 → P1 的三段(p1Bucket);各段內維持 sortItems 的順序(穩定排序)。
  function highRisk(items, generatedAt) {
    return sortItems(items).filter(function (it) { return rankOf(it) <= 1; }).sort(function (x, y) {
      return highRank(x, generatedAt) - highRank(y, generatedAt);
    });
  }

  // 臺灣相關(第 26 張決議 1):依後端算好的 assessment.twLevel(SPEC §6.7),「高」或「中」才算。
  // 「低」是 twcert_news 轉載或只有產業別(AC-R21);國別矛盾的項目 twLevel 為「無」,自然排除。
  function isTaiwan(item) {
    var level = item && item.assessment && item.assessment.twLevel;
    return level === '高' || level === '中';                    // 嚴格比對,陣列等不會被轉成字串而誤判 // i18n:資料值
  }

  // 監控名單命中的公司名(中文版 zh→en→id,英文版 en→zh→id)。「相關」判定與卡片顯示共用,兩邊不會不一致。
  function watchHits(item, lang) {
    var m = item && item.matchedCompanies;
    return (Array.isArray(m) ? m : []).map(function (c) {
      return { company: c, name: c ? pickByLang(lang, c.en, c.zh, c.id) : '' };   // 非物件讀不到這些欄位,下一步濾掉
    }).filter(function (h) { return h.name; });
  }

  function watchNames(item, lang) {
    return watchHits(item, lang).map(function (h) { return h.name; });
  }

  function hasTag(item, tag) {
    return Array.isArray(item.tags) && item.tags.indexOf(tag) >= 0;
  }

  function isDarkweb(item) {
    return hasTag(item, 'darkweb');
  }

  // 暗網分頁(§6.12、第 26 張決議 2):只取 darkweb 項目;預設只留監控名單命中或臺灣相關,all 時全部。
  function darkItems(items, all) {
    return sortItems(items).filter(function (it) {
      return isDarkweb(it) && (all || watchNames(it).length > 0 || isTaiwan(it));
    });
  }

  // 群組分頁的群組清單(§9.1 sector、第 10 張決議 D5):命中該群組的公司、或 sectors 含該群組,且不是產品漏洞
  // (產品有漏洞 ≠ 公司遭駭,另列廠商漏洞區)。同一則可屬多個群組。
  function isGroupItem(item, gid) {
    if (hasTag(item, 'vuln')) return false;
    var hit = Array.isArray(item.matchedCompanies) && item.matchedCompanies.some(function (c) { return !!c && c.sector === gid; });
    return hit || (Array.isArray(item.sectors) && item.sectors.indexOf(gid) >= 0);
  }

  // 勒索置頂(F-8):🔥 → 帶 ransom 的 P0/P1 → 其餘。sort 是穩定排序,同一級維持輸入(sortItems)的順序
  function ransomRank(item) {
    if (isFire(item)) return 0;
    return hasTag(item, 'ransom') && rankOf(item) <= 1 ? 1 : 2;
  }

  function pinRansom(rows) {
    return rows.sort(function (x, y) { return ransomRank(x) - ransomRank(y); });
  }

  function groupItems(items, gid) {
    return pinRansom(sortItems(items).filter(function (it) { return isGroupItem(it, gid); }));
  }

  // 🔥 只用於已獨立確認的 P0 勒索事件(F-8)。「勒索事件」看 `ransom` 標籤,不看 `claimGroup`(第 25 張決議)。
  function isFire(item) {
    return !!item && item.priority === 'P0' && item.independentConfirmation === true && hasTag(item, 'ransom');
  }

  // 值班分析師(吉祥物)輪值(F-13、AC-F13):每次載入換下一位,首次造訪隨機起點,副值班是輪值序的下一位。
  // 純屬裝飾。鍵名和舊站不同:兩站同在 chinchiang.github.io 這個 origin,共用 localStorage。
  // 紀錄格式不符或越界時視同首訪;儲存空間不存在或存取拋例外時照常運作(AC-F07)。
  var ANALYSTS = ['sindy', 'neon', 'vita', 'anita', 'ruby', 'yumi', 'elisa'].map(function (id) {
    return { id: id, name: id.toUpperCase() };
  });
  var DUTY_KEY = 'dsvnext_duty_idx';
  // 三種吉祥物圖的 [寬, 高];tests/test_deploy_workflow.py 逐檔核對 docs/assets/ 的實際尺寸
  var MASCOT_SIZE = { avatar: [200, 200], bust: [420, 369], hero: [360, 588] };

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
    'T-01': '針對 KEV 漏洞，24h 內緊急修補或隔離受影響資產',
    'T-02': 'OT 補償控制：zones/conduits 檢視、NDR 規則更新、遠端存取管制；補丁依 OT 維護窗',
    'T-03': '帳號防護：強制重設密碼＋撤銷全部 session/token，調查感染來源',
    'T-04': '建議複核 IOC 後評估郵件、代理伺服器及 DNS 封鎖與下架，本系統未執行封鎖',
    'T-05': '先核實第三方關聯及影響，再視需要檢視互聯通道、跨組織帳號及啟動供應鏈應變',
    'T-05-VERIFY': '公司具名早期訊號：保存證據、聯繫內部窗口、2h 內尋找受害者聲明或獨立佐證；驗證前不得宣告遭入侵',
    'T-06': '建議複核高信心 C2 後評估防火牆及 DNS 封鎖，本系統未執行封鎖，SLA 為 24h',
    'T-07': '暴露面收斂：關閉服務或完成風險核可',
    'T-08': '移交 PSIRT，依 CRA Art.14 通報時限辦理',
    HUNT: 'Threat Hunting / Detection Queue 人工判讀'
  };

  // SOP 英文說明:單一來源是 SPEC.md 附錄 F 的「English」欄,同樣由測試逐字核對
  var SOP_TEXT_EN = {
    'T-01': 'For KEV vulnerabilities, urgently patch or isolate affected assets within 24h',
    'T-02': 'OT compensating controls: review zones/conduits, update NDR rules, restrict remote access; patch per OT maintenance window',
    'T-03': 'Account protection: force reset + revoke all sessions/tokens, investigate infection source',
    'T-04': 'Review indicators before considering email, proxy and DNS blocking or takedown (no blocking performed by this system)',
    'T-05': 'Verify third-party involvement and impact before reviewing interconnections and shared accounts or initiating a supply-chain response',
    'T-05-VERIFY': 'Company-specific early signal: preserve evidence, contact internal owner and seek victim/independent confirmation within 2h; do not claim compromise before verification',
    'T-06': 'Review high-confidence C2 indicators for firewall and DNS blocking (no blocking performed by this system, 24h SLA)',
    'T-07': 'Attack-surface reduction: close service or record risk acceptance',
    'T-08': 'Hand over to PSIRT per CRA Art.14 reporting deadlines',
    HUNT: 'Threat hunting / Detection-queue manual review'
  };

  function sopText(code, lang) {
    return own(lang === 'en' ? SOP_TEXT_EN : SOP_TEXT, code) || '';
  }

  // 信心三重表示(F-7):顏色(class)、圖示、文字;線型由 CSS 依 class 決定。class 只取自這張表。
  var CONFIDENCE = {
    confirmed: { cls: 'confirmed', icon: '✔', labelKey: 'confConfirmed' },
    credible: { cls: 'credible', icon: '◐', labelKey: 'confCredible' },
    unverified: { cls: 'unverified', icon: '?', labelKey: 'confUnverified' }
  };
  var CONFIDENCE_UNKNOWN = { cls: 'unknown', icon: '·', labelKey: 'confUnknown' };
  // 升降級(F-7、§6.9):狀態 → class、箭頭與字串表的鍵。ONGOING、NEW 與表外的值不顯示
  var TREND = { ESCALATED: { cls: 'up', arrow: '▲', labelKey: 'trendUp' }, 'DE-ESCALATED': { cls: 'down', arrow: '▼', labelKey: 'trendDown' } };

  var OVERVIEW_TOP = 5;

  // 介面文字(第 27 張):zh/en 兩張表鍵必須相同(測試核對)。只放固定字串,不放資料;{n} 等佔位由 fmt() 填入。
  // app.js 其他地方的字串字面值不得出現中文(測試掃描原始碼),一律經這兩張表。
  var STR = {
    zh: {
      siteTitle: '臺灣資安威脅情資',
      heroTitle: '敵先我知，敵動我防',
      heroDesc: '七層 OSINT 來源 · P0–P3 雙軌決策 · 暗網雙聚合器監測',
      claimNotice: '提醒:leak site 宣稱不代表事實;標「待驗證」的項目在核實前不應直接觸發處置動作。',
      admiralty: '每張卡的 Admiralty 晶片由兩軸組成:字母 A–F 是來源可靠度,數字 1–6 是資訊可信度;' +
        '滑鼠移到晶片上,或點開晶片,可看這張卡兩軸的書面依據。',
      disclaimer: '免責聲明:leak site 宣稱不代表事實,未核實情資不應直接觸發處置動作。',
      viewOverview: '總覽',
      viewP1: 'P0/P1 情資',
      viewTw: '臺灣專區',
      viewOt: 'OT/ICS 專區',
      viewMsft: '微軟專區',
      viewSector: '監控群組',
      viewDark: '暗網',
      viewSources: '來源健康',
      viewArchive: '封存',
      archIntro: '依月份瀏覽封存的情資,可依優先序與信心篩選;封存每輪以現行規則重判,項目保留 120 天。',
      archMonths: '封存月份',
      archLoading: '封存索引載入中…',
      archIndexFail: '封存索引載入失敗,請重試。',
      archNone: '目前沒有封存。',
      archNotListed: '封存索引裡沒有 {m}。',
      archMonthLoading: '{m} 封存載入中…',
      archMonthFail: '{m} 封存載入失敗,請重試。',
      archCount: '{m}:顯示 {n} 筆,共 {total} 筆',
      archEmpty: '這個月份沒有符合條件的項目。',
      archNoMatch: '這個月份沒有符合搜尋的項目。',
      archSearch: '搜尋這個月份的封存',
      archSearchHint: '搜尋:公司、CVE、勒索集團、關鍵字…',
      archAll: '全部',
      archPrio: '優先序',
      archConf: '信心',
      archMore: '顯示更多',
      iconTw: '台',
      navLabel: '分頁導覽',
      onDuty: '值班 ',
      deputy: '副值班 ',
      navNameCount: '{label},{n} 筆',
      shortOverview: '總覽',
      shortTw: '臺灣',
      shortMsft: '微軟',
      shortSector: '群組',
      shortDark: '暗網',
      shortSources: '來源',
      shortArchive: '封存',
      skip: '跳到主內容',
      langName: '中文',
      langSwitchTo: '切換為中文',
      dataTime: '資料時間 {t}(臺北)',
      rulesVersion: '規則版本 ',
      kevTotal: ' · KEV 目錄共 {n} 筆',
      retry: '重試',
      ledLiveNote: '資料正常更新', ledStaleNote: '資料過期', ledOfflineNote: '連不上站台,顯示的是先前的資料', ledUnknownNote: '無法判斷資料新鮮度',
      pollWarning: '更新失敗，仍顯示上次成功載入的資料。',
      staleBanner: '資料已 {n} 小時沒有更新,內容可能不是最新狀況。',
      rsTitle: '本輪執行狀態', rsErrors: '關鍵來源錯誤', rsStale: '關鍵來源長期沒有新資料', rsWarnings: '警示', rsCalm: '本輪沒有降級或警示',
      loadFailed: '資料載入失敗',
      loadError: '無法載入資料,請稍後重試。',
      opsTitle: '營運概況',
      confConfirmed: '已證實',
      confCredible: '可能',
      confUnverified: '未核實',
      confUnknown: '信心未知',
      newThisRound: '本輪新增',
      trendUp: '升級',
      trendDown: '降級',
      countBasis: '優先序、可信度和新增數依本輪顯示的卡片統計。事件依歷史紀錄合併計件，同一事件可列入多個類別。未核實宣稱另計。',
      kpiTitle: '近 {n} 天事件',
      kpiTitleBare: '近期事件',
      kpiRansomLeak: '勒索/外洩',
      kpiUnverified: '未核實宣稱',
      trendCount: '{n} 件',
      trendCountOne: '{n} 件',
      trendEmpty: '尚無走勢資料',
      trendTable: '以表格檢視',
      trendDate: '日期',
      newBadge: 'NEW 新增',
      statusOk: '正常', statusStale: '資料逾期', unchanged: '保留內容未變',
      statusError: '失敗',
      statusUnconfigured: '未設定',
      statusDerived: '衍生',
      latestTitle: '最新高風險',
      moreAll: '看全部 {n} 筆',
      emptyHigh: '目前沒有 P0 或 P1 情資',
      emptyPrio: '目前沒有 {prio} 情資',
      kevOpenLabel: 'KEV:CISA 修補期限未到或本輪新增({n})',
      kevRestTitle: '其餘 KEV({n})——CISA 對美國聯邦機關訂的修補期限已過;不表示貴單位有這些資產或已逾期',
      zonesTitle: '分區',
      zoneDarkValue: '相關 {rel}/全部 {all}',
      twTitle: '臺灣相關({n})',
      otTitle: 'OT/ICS 專區({n})',
      msftTitle: '微軟專區({n})',
      emptyTw: '目前沒有臺灣相關情資',
      emptyOt: '目前沒有 OT/ICS 情資',
      otRefsTitle: 'OT/ICS 官方預警與研究資源',
      otRefsNote: '✓ 標示者是本站自動收集的情資來源(依本輪來源健康表);其餘供人工查閱或框架參考',
      otAuto: '✓ 自動收集',
      emptyMsft: '目前沒有微軟相關情資',
      epssMeta: '(評分日期 {date} · 模型 {model})',
      epssModelUnavailable: '未取得',
      epssMetaMissing: '(未取得評分資訊)',
      msftNoteTitle: '微軟專區範圍',
      msftNoteBody: '收錄帶 msft 標籤的情資:來源是微軟安全更新指南(MSRC),或標題、摘要命中微軟產品關鍵字(如 Windows、Exchange Server、Azure、Microsoft 365、Active Directory)。CISA ICS 通告的受影響產品含微軟產品時也會帶這個標籤。',
      darkScopeLabel: '暗網範圍',
      darkScopeRelated: '臺灣或監控名單相關({n})',
      darkScopeAll: '全部({n})',
      emptyDarkNone: '目前沒有暗網情資',
      emptyDarkRelated: '目前沒有臺灣或監控名單相關的暗網情資。',
      healthTitle: '來源健康',
      thSource: '來源',
      thTier: '層級',
      thStatus: '狀態',
      thItems: '保留',
      thRaw: '原始',
      thMs: '毫秒',
      thLast: '最後新資料',
      thNotes: '備註',
      emptyHealth: '本輪沒有來源健康資料',
      admiraltyTitle: 'Admiralty 評等',
      truncated: '截斷 {n} 筆',
      stale: '已 {n} 天無新資料',
      kevRansomKnown: '已知被勒索使用',
      unknown: '未知',
      kevAssets: '資產 ',
      kevRansom: ' · 勒索使用:',
      kevDue: ' · 修補期限 ',
      kevAction: '要求行動:',
      'P0/R-KEV-RANSOM': '優先序依據 · KEV 標示已遭勒索軟體利用',
      'P0/R-WATCH-RANSOM-CONFIRMED': '優先序依據 · 監控公司相關的宣稱或事件已獨立確認',
      'P1/R-COMPANY-VERIFY': '優先序依據 · 涉及監控公司的宣稱尚未獨立確認',
      'P1/R-KEV': '優先序依據 · 列入已知遭利用漏洞清單（KEV）',
      'P1/R-EXPLOITED-AUTH': '優先序依據 · 來源標記漏洞已遭利用',
      'P1/R-WATCH-HIT': '優先序依據 · 事件命中監控公司，信心為已證實或可能',
      'P2/R-WATCH-VULN': '優先序依據 · 漏洞涉及監控公司，未據此認定受害',
      'P3/R-UNVERIFIED': '優先序依據 · 資訊尚未核實',
      'P2/R-EPSS-HIGH': '優先序依據 · EPSS 達高風險門檻',
      'P2/R-CVSS-EDGE': '優先序依據 · CVSS 達重大門檻且文字命中邊界設備關鍵字',
      'P2/R-TVN-CRITICAL': '優先序依據 · 臺灣 CERT 漏洞通告的 CVSS 達重大門檻',
      'P2/R-OT-ADVISORY': '優先序依據 · 具 OT 標籤，信心已證實且來源層級符合規則',
      'P2/R-TW-RANSOM-CONTEXT': '優先序依據 · 勒索或外洩訊號涉及臺灣內容或監控產業',
      'P3/R-RESEARCH': '優先序依據 · 未命中前列規則，列入研究追蹤',
      admRel: '來源可靠度 ',
      admCred: '資訊可信度 ',
      corroboration: ' · 佐證 ',
      sourcesLbl: '來源 {n}:',
      listSep: '、',
      sopWatch: '監控名單命中', sopRansomTw: '勒索與臺灣標籤', sopDark: '暗網訊號待複核',
      actionLbl: '處置 ',
      watchLbl: '監控名單:',
      watchWithSub: '{name}（{sub}）',
      scopeTitle: '監控範圍',
      scopeSubsectors: '子產業:',
      scopeMembers: '公司:',
      scopeCount: '共 {n} 家',
      groupListTitle: '相關情資({n})',
      emptyGroup: '目前沒有此群組的相關情資',
      emptyGroups: '監控名單沒有群組',
      ransomTitle: '勒索面板({n})',
      ransomPending: '待驗證宣稱',
      emptyRansom: '目前沒有監控群組的勒索事件',
      watchVulnTitle: '監控名單廠商產品漏洞({n})',
      emptyWatchVuln: '目前沒有監控名單廠商的產品漏洞',
      retractedLbl: '確認已撤回({dates})',
      retractedOtherLbl: '另有 {n} 筆確認已撤回({dates})',
      confirmedLbl: '獨立確認:',
      evidenceLbl: '證據 {n}',
      confirmedByLbl: '登錄者 ',
      evVictim: '受害者聲明',
      evRegulator: '主管機關',
      evLaw: '執法機關',
      evReporting: '獨立報導',
      pending: '待驗證',
      fireLabel: '已獨立確認的勒索事件',
      twHigh: '高', twMedium: '中', twLow: '低',
      twOldKeyword: '內文含臺灣關鍵字',
      twRelevance: '臺灣相關性（{level}）',
      twLegacyNote: '舊資料未區分文字關鍵字與標籤',
      dateLbl: ' · 日期 '
    },
    en: {
      siteTitle: 'Taiwan Cyber Threat Intelligence',
      heroTitle: 'Know first. Defend on contact.',
      heroDesc: 'Seven OSINT source tiers · P0–P3 dual-track triage · Two dark-web aggregators',
      claimNotice: 'Note: leak-site claims are not facts; items marked “Pending verification” must not directly trigger ' +
        'response actions before they are verified.',
      admiralty: 'Each card has an Admiralty chip with two axes: the letter A–F is source reliability and the digit 1–6 is ' +
        'information credibility. Hover over the chip or open it to see the written basis for both axes.',
      disclaimer: 'Disclaimer: leak-site claims are not facts; unverified intelligence must not directly trigger response actions.',
      viewOverview: 'Overview',
      viewP1: 'P0/P1 intel',
      viewTw: 'Taiwan',
      viewOt: 'OT/ICS',
      viewMsft: 'Microsoft',
      viewSector: 'Watch groups',
      viewDark: 'Dark web',
      viewSources: 'Source health',
      viewArchive: 'Archive',
      archIntro: 'Browse archived intel by month and filter by priority and confidence. The archive is re-judged with the current rules every round; items are kept for 120 days.',
      archMonths: 'Archive months',
      archLoading: 'Loading the archive index…',
      archIndexFail: 'Could not load the archive index. Please retry.',
      archNone: 'No archive yet.',
      archNotListed: '{m} is not in the archive index.',
      archMonthLoading: 'Loading the {m} archive…',
      archMonthFail: 'Could not load the {m} archive. Please retry.',
      archCount: '{m}: showing {n} of {total}',
      archEmpty: 'No matching items in this month.',
      archNoMatch: 'No items match the search in this month.',
      archSearch: 'Search the selected month',
      archSearchHint: 'Search: company, CVE, ransomware group, keyword…',
      archAll: 'All',
      archPrio: 'Priority',
      archConf: 'Confidence',
      archMore: 'Show more',
      iconTw: 'TW',
      navLabel: 'Tab navigation',
      onDuty: 'On duty ',
      deputy: 'Deputy ',
      navNameCount: '{label}, {n} items',
      shortOverview: 'Overview',
      shortTw: 'Taiwan',
      shortMsft: 'MSFT',
      shortSector: 'Groups',
      shortDark: 'Dark web',
      shortSources: 'Sources',
      shortArchive: 'Archive',
      skip: 'Skip to main content',
      langName: 'EN',
      langSwitchTo: 'EN, switch to English',
      dataTime: 'Data as of {t} (Taipei, UTC+8)',
      rulesVersion: 'Rules version ',
      kevTotal: ' · KEV catalog: {n} entries',
      retry: 'Retry',
      ledLiveNote: 'Data is current', ledStaleNote: 'Data is out of date', ledOfflineNote: 'Cannot reach the site, showing earlier data', ledUnknownNote: 'Freshness unknown',
      pollWarning: 'Update failed. Showing the last successfully loaded data.',
      staleBanner: 'Data has not been updated for {n} hours and may be out of date.',
      rsTitle: 'This round', rsErrors: 'Critical source errors', rsStale: 'Critical sources with no new data', rsWarnings: 'Warnings', rsCalm: 'No degradation or warnings this round',
      loadFailed: 'Data failed to load',
      loadError: 'Could not load data. Please try again later.',
      opsTitle: 'Operations',
      confConfirmed: 'Confirmed',
      confCredible: 'Probable',
      confUnverified: 'Unverified',
      confUnknown: 'Confidence unknown',
      newThisRound: 'New this run',
      trendUp: 'Escalated',
      trendDown: 'De-escalated',
      countBasis: 'Priority, confidence and new counts cover cards shown this run. Related reports in the history count as one incident, which can appear in multiple categories. Unverified claims count separately.',
      kpiTitle: 'Incidents, last {n} days',
      kpiTitleBare: 'Recent incidents',
      kpiRansomLeak: 'Ransomware / leak',
      kpiUnverified: 'Unverified claims',
      trendCount: '{n} incidents',
      trendCountOne: '{n} incident',
      trendEmpty: 'No trend data yet',
      trendTable: 'View as table',
      trendDate: 'Date',
      newBadge: 'NEW',
      statusOk: 'OK', statusStale: 'Stale data', unchanged: 'Retained content unchanged',
      statusError: 'Error',
      statusUnconfigured: 'Not configured',
      statusDerived: 'Derived',
      latestTitle: 'Latest high-risk',
      moreAll: 'View all {n}',
      emptyHigh: 'No P0 or P1 intel right now',
      emptyPrio: 'No {prio} intel right now',
      kevOpenLabel: 'KEV: CISA remediation date not yet due or new this round ({n})',
      kevRestTitle: 'Other KEV ({n}) — past the remediation date CISA sets for U.S. federal agencies; this does not mean your organisation has these assets or is overdue',
      zonesTitle: 'Zones',
      zoneDarkValue: 'Relevant {rel} / All {all}',
      twTitle: 'Taiwan-related ({n})',
      otTitle: 'OT/ICS ({n})',
      msftTitle: 'Microsoft ({n})',
      emptyTw: 'No Taiwan-related intel right now',
      emptyOt: 'No OT/ICS intel right now',
      otRefsTitle: 'OT/ICS Official Advisories and Research Resources',
      otRefsNote: '✓ = ingested automatically by this site (per this round’s source health table); the rest are manual references or frameworks',
      otAuto: '✓ auto-ingested',
      emptyMsft: 'No Microsoft-related intel right now',
      epssMeta: ' (score date {date} · model {model})',
      epssModelUnavailable: 'unavailable',
      epssMetaMissing: ' (scoring details unavailable)',
      msftNoteTitle: 'Microsoft zone scope',
      msftNoteBody: 'Intel tagged msft: items from the Microsoft Security Update Guide (MSRC), or whose title or summary mentions a Microsoft product keyword (e.g. Windows, Exchange Server, Azure, Microsoft 365, Active Directory). CISA ICS advisories whose affected products include Microsoft products carry the tag too.',
      darkScopeLabel: 'Dark-web scope',
      darkScopeRelated: 'Taiwan / watchlist ({n})',
      darkScopeAll: 'All ({n})',
      emptyDarkNone: 'No dark-web intel right now',
      emptyDarkRelated: 'No Taiwan- or watchlist-related dark-web intel right now. ',
      healthTitle: 'Source health',
      thSource: 'Source',
      thTier: 'Tier',
      thStatus: 'Status',
      thItems: 'Kept',
      thRaw: 'Raw',
      thMs: 'ms',
      thLast: 'Last new data',
      thNotes: 'Notes',
      emptyHealth: 'No source health data this run',
      admiraltyTitle: 'Admiralty rating',
      truncated: 'Truncated {n}',
      stale: 'No new data for {n} days',
      kevRansomKnown: 'Known ransomware use',
      unknown: 'Unknown',
      kevAssets: 'Asset ',
      kevRansom: ' · Ransomware use: ',
      kevDue: ' · Due ',
      kevAction: 'Required action: ',
      'P0/R-KEV-RANSOM': 'Priority basis · KEV reports ransomware use',
      'P0/R-WATCH-RANSOM-CONFIRMED': 'Priority basis · Independently confirmed claim or incident involving a monitored company',
      'P1/R-COMPANY-VERIFY': 'Priority basis · Claim involving a monitored company awaits independent confirmation',
      'P1/R-KEV': 'Priority basis · Listed in the Known Exploited Vulnerabilities catalog',
      'P1/R-EXPLOITED-AUTH': 'Priority basis · Source reports vulnerability exploitation',
      'P1/R-WATCH-HIT': 'Priority basis · Incident matching a monitored company with confirmed or probable confidence',
      'P2/R-WATCH-VULN': 'Priority basis · Vulnerability matches a monitored company without establishing compromise',
      'P3/R-UNVERIFIED': 'Priority basis · Information remains unverified',
      'P2/R-EPSS-HIGH': 'Priority basis · EPSS meets the high-risk threshold',
      'P2/R-CVSS-EDGE': 'Priority basis · Critical CVSS score and an edge keyword in the text',
      'P2/R-TVN-CRITICAL': 'Priority basis · Taiwan CERT vulnerability advisory with a critical CVSS score',
      'P2/R-OT-ADVISORY': 'Priority basis · Confirmed OT item in an eligible source tier',
      'P2/R-TW-RANSOM-CONTEXT': 'Priority basis · Ransomware or leak signal with Taiwan context or a monitored sector',
      'P3/R-RESEARCH': 'Priority basis · No earlier rule matched. Track for research.',
      admRel: 'Source reliability ',
      admCred: 'Information credibility ',
      corroboration: ' · Corroboration ',
      sourcesLbl: 'Sources {n}: ',
      listSep: ', ',
      sopWatch: 'Watchlist match', sopRansomTw: 'Ransomware and Taiwan tags', sopDark: 'Dark web signal for review',
      actionLbl: 'Action ',
      watchLbl: 'Watchlist: ',
      watchWithSub: '{name} ({sub})',
      scopeTitle: 'Coverage',
      scopeSubsectors: 'Subsectors: ',
      scopeMembers: 'Companies: ',
      scopeCount: '{n} companies',
      groupListTitle: 'Related intel ({n})',
      emptyGroup: 'No intel for this group right now',
      emptyGroups: 'The watchlist has no groups',
      ransomTitle: 'Ransomware panel ({n})',
      ransomPending: 'Pending verification claims',
      emptyRansom: 'No ransomware incidents in the watch groups right now',
      watchVulnTitle: 'Watchlist vendor product vulnerabilities ({n})',
      emptyWatchVuln: 'No watchlist vendor product vulnerabilities right now',
      retractedLbl: 'Confirmation retracted ({dates})',
      retractedOtherLbl: '{n} other confirmation(s) retracted ({dates})',
      confirmedLbl: 'Independent confirmation: ',
      evidenceLbl: 'Evidence {n}',
      confirmedByLbl: 'Recorded by ',
      evVictim: 'Victim statement',
      evRegulator: 'Regulator',
      evLaw: 'Law enforcement',
      evReporting: 'Independent reporting',
      pending: 'Pending verification',
      fireLabel: 'Independently confirmed ransomware incident',
      twHigh: 'High', twMedium: 'Medium', twLow: 'Low',
      twOldKeyword: 'Content mentions Taiwan keywords',
      twRelevance: 'Taiwan relevance ({level})',
      twLegacyNote: 'Legacy data does not distinguish a keyword match from a tag',
      dateLbl: ' · Date '
    }
  };

  // 語言設定(F-6、F-11):存在 localStorage;鍵名和舊站不同(兩站同 origin)。不合法或存取拋例外時一律中文。
  var LANG_KEY = 'dsvnext_lang';

  function readLang(storage) {
    try {
      var v = storage.getItem(LANG_KEY);
      return v === 'en' ? 'en' : 'zh';
    } catch (err) {
      return 'zh';
    }
  }

  function saveLang(storage, lang) {
    if (lang !== 'zh' && lang !== 'en') return;
    try { storage.setItem(LANG_KEY, lang); } catch (err) { /* 沒有儲存空間也能切換,只是不會記住 */ }
  }

  // 依語言取資料欄位:英文版 en→zh,中文版 zh→en,兩者都缺時用 fallback
  function pickByLang(lang, enVal, zhVal, fallback) {
    return (lang === 'en' ? enVal || zhVal : zhVal || enVal) || fallback;
  }

  function htmlLang(lang) {
    return lang === 'en' ? 'en' : 'zh-Hant-TW';
  }

  // 把 {n}、{prio} 等佔位換成值;值由呼叫端先跳脫或為數字。範本都是固定字串,呼叫端一定給齊佔位。
  function fmt(template, vars) {
    return template.replace(/\{(\w+)\}/g, function (m, k) { return String(vars[k]); });
  }

  // 資料時間一律以臺北時間的日期顯示;解析不了的不原樣顯示。
  // 沒帶時區的日期時間(確認清單的人工欄位)視為臺北時間,與收集端一致(SPEC §5.3);純日期照 Date.parse 當 UTC
  var NAIVE_DATETIME = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?$/;

  function taipeiIso(value) {
    if (typeof value === 'string' && NAIVE_DATETIME.test(value)) value = value.replace(' ', 'T') + '+08:00';  // Safari 不認空白分隔
    var t = typeof value === 'string' ? Date.parse(value) : NaN;   // 數字會被當年份解析,只接受字串
    var d = new Date(t + 8 * 3600 * 1000);
    return isNaN(d.getTime()) ? null : d.toISOString();           // 解析不了(NaN)或加 8 小時後超出範圍
  }

  function taipeiDate(value) {
    var iso = taipeiIso(value);
    return iso ? iso.slice(0, 10) : '—';
  }

  // 頁首資料時間(F-6):臺北時間到分鐘
  function taipeiDateTime(value) {
    var iso = taipeiIso(value);
    return iso ? iso.slice(0, 10) + ' ' + iso.slice(11, 16) : '—';
  }

  // 新鮮度燈號(F-2、AC-F05;M3 第 07 張):門檻讀資料檔的 staleAfterHours(收集端取自 params.siteStaleHours,與站台看門狗同源)。
  // 「超過」才算過期,剛好等於門檻仍是 live(與看門狗相同)。判斷不了(門檻或時間缺漏、解析不了)回 unknown,不亮 LIVE。
  // offline 由呼叫端決定(瀏覽器離線或連續輪詢失敗),優先於其他狀態。ageHours 無條件捨去、不為負;時間解析不了時是 null。
  // 燈號的字樣(LIVE／STALE／OFFLINE)是規格用語,兩種語言相同;說明文字在字串表
  var LED = { live: { icon: '●', word: 'LIVE', note: 'ledLiveNote' }, stale: { icon: '▲', word: 'STALE', note: 'ledStaleNote' },
    offline: { icon: '✕', word: 'OFFLINE', note: 'ledOfflineNote' }, unknown: { icon: '○', word: '—', note: 'ledUnknownNote' } };
  // 輪次必須是有時區的時間。Date.parse 會將 11/31 正規化成 12/01，另核對日曆日期。
  function roundTime(stamp) {
    if (typeof stamp !== 'string' ||
        !/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})$/i.test(stamp)) return NaN;
    var ms = Date.parse(stamp);
    if (isNaN(ms)) return NaN;
    var day = stamp.slice(0, 10);
    return new Date(day + 'T00:00:00Z').toISOString().slice(0, 10) === day ? ms : NaN;
  }

  function freshness(data, nowMs, offline) {
    var d = data && typeof data === 'object' ? data : {};
    var at = roundTime(d.generatedAt);
    var age = isNaN(at) || at - nowMs > 3600000 ? null : Math.max(0, nowMs - at);
    var ageHours = age === null ? null : Math.floor(age / 3600000);
    var limit = d.staleAfterHours;
    if (offline) return { led: 'offline', ageHours: ageHours };
    if (age === null || typeof limit !== 'number' || !(limit > 0)) return { led: 'unknown', ageHours: ageHours };
    return { led: age > limit * 3600000 ? 'stale' : 'live', ageHours: ageHours };
  }

  // 繪製器:e 是跳脫函式、checkUrl 是網址的協定過濾(測試會換成不做事的版本,證明測試有牙齒)。每種語言各組一份,
  // 對外的函式最後都可多帶 lang('zh' | 'en',預設 'zh')。
  function createRenderer(e, checkUrl) {
    // 網址一律先過濾協定、再跳脫:合法的 http(s) 網址可能含引號,只過濾協定會讓它跳出 href 屬性(M4 第 21 張)
    function u(v) { return e(checkUrl(v)); }
    function list(v) { return Array.isArray(v) ? v : []; }
    function num(v) { return typeof v === 'number' ? v : 0; }            // JSON 不會產生 NaN/Infinity
    function obj(v) { return v && typeof v === 'object' ? v : {}; }

    // 缺值(null、undefined、空字串)顯示 —,不留空殼(AC-F02);0 照樣顯示
    function orDash(v) { return v == null || v === '' ? '—' : e(v); }

    // 吉祥物圖:路徑取自固定名單(ANALYSTS),寬高取自 MASCOT_SIZE,版面不會因載入而跳動(F-13)
    function mascotImg(analyst, kind, opt) {
      var size = MASCOT_SIZE[kind];
      return '<img' + (opt.cls ? ' class="' + opt.cls + '"' : '') + ' src="assets/' + e(analyst.id) + '-' + kind + '.webp" alt="' +
        (opt.decorative ? '' : e(analyst.name)) + '" width="' + size[0] + '" height="' + size[1] + '"' +
        (opt.lazy ? ' loading="lazy"' : '') + ' decoding="async">';
    }

    // 計數缺漏顯示 —,不把「沒有資料」說成 0(AC-F02)
    // `extra`:接在數值後面的附加標記(例如 KPI 走勢),呼叫端負責它已安全
    function tile(cls, label, value, extra) {
      return '<li class="tile ' + cls + '"><span>' + label + '</span> <strong>' + (typeof value === 'number' ? e(value) : '—') +
        '</strong>' + (extra || '') + '</li>';
    }

    function countStatus(rows, status) {
      if (!Array.isArray(rows)) return null;                   // 沒有健康表:顯示 —
      return rows.filter(function (h) { return h && sourceStatus(h) === status; }).length;
    }

    function make(lang) {
      var s = STR[lang];

      // ── 卡片(第 25 張 S5;F-7、F-8、§5.6)──
      // EPSS 百分比(D12):低值不能被四捨五入成看起來像 0 的「0.0%」
      function epssPercent(p) {
        var pct = p * 100;
        if (pct >= 1) return pct.toFixed(1) + '%';
        if (pct > 0 && pct < 0.01) return '&lt;0.01%';                // 會插進 HTML,小於號先跳脫
        return pct.toFixed(2) + '%';
      }

      // 弱點行(M4 第 12 張 D6、D7;F-7):CVE · CVSS · EPSS(評分日期 · 模型)
      function vulnMeta(it) {
        var parts = [];
        if (typeof it.cve === 'string' && it.cve) parts.push(e(it.cve));
        if (typeof it.cvss === 'number' && it.cvss >= 0 && it.cvss <= 10) parts.push('CVSS ' + it.cvss.toFixed(1));
        if (typeof it.epss === 'number' && it.epss >= 0 && it.epss <= 1) {        // NaN 比較都是 false;沒查到就沒有這個欄位,不當成 0
          var meta = it.epssMeta, tail = s.epssMetaMissing;
          if (meta && typeof meta === 'object' && !Array.isArray(meta)) {
            var model = meta.modelVersion === '未取得' ? s.epssModelUnavailable : orDash(meta.modelVersion);   // i18n:資料值
            tail = fmt(s.epssMeta, { date: orDash(meta.scoreDate), model: model });
          }
          parts.push('EPSS ' + epssPercent(it.epss) + tail);
        }
        return parts.length ? '<p class="meta vuln">' + parts.join(' · ') + '</p>' : '';
      }

      function kevMeta(it) {
        if (list(it.tags).indexOf('kev') < 0) return '';
        var ransom = it.kevRansom === true ? s.kevRansomKnown : s.unknown;   // Unknown 不等於「未被勒索使用」(AC-R02)
        return '<p class="meta">' + s.kevAssets + orDash(it.assets) + s.kevRansom + ransom + s.kevDue + orDash(it.kevDueDate) + '</p>' +
          '<p class="action">' + s.kevAction + orDash(it.kevRequiredAction) + '</p>';
      }

      function admiraltyChip(it) {
        var basis = it.admiraltyBasis && typeof it.admiraltyBasis === 'object' ? it.admiraltyBasis : null;
        if (!basis) return it.admiralty ? '<span class="adm">Admiralty ' + e(it.admiralty) + '</span>' : '';
        var relLine = s.admRel + e(basis.rel) + ':' + e(pickByLang(lang, basis.relEn, basis.relZh));
        var credLine = s.admCred + e(basis.cred) + ':' + e(pickByLang(lang, basis.credEn, basis.credZh));
        // 桌面 hover 由 summary 的 title 顯示兩軸依據(原生提示);手機與鍵盤點擊 summary 展開(F-7)
        return '<details class="adm"><summary title="' + relLine + '\n' + credLine + '">Admiralty ' + e(it.admiralty) + '</summary>' +
          '<p>' + relLine + '</p><p>' + credLine + '</p></details>';
      }

      function sourcesLine(it) {
        var src = list(it.sources).filter(function (x) { return x && typeof x === 'object'; });
        var corr = it.corroboration;
        var corrText = Number.isInteger(corr) && corr >= 2 ? s.corroboration + e(corr) : '';   // 單一來源的 1 不顯示;2 與 admiralty.py 的佐證門檻(corroboration >= 2)同值
        if (!src.length) return '';
        return '<p class="sources">' + fmt(s.sourcesLbl, { n: src.length }) + src.map(function (x) {
          return '<a href="' + u(x.url) + '" target="_blank" rel="noopener noreferrer">' + e(x.name) + '</a>';
        }).join(s.listSep) + corrText + '</p>';
      }

      // 只解釋判定端給出的優先序與規則組合，未知或不相符時保留原始代號。
      function priorityLine(it) {
        if (typeof it.priority !== 'string' || !own(PRIORITY_CLASS, it.priority) || typeof it.priorityRule !== 'string') return '';
        var reason = own(s, it.priority + '/' + it.priorityRule);
        return reason ? '<p class="meta priority-reason">' + e(reason) + '</p>' : '';
      }

      function actionLine(it) {
        var parts = [];
        if (it.action) {
          // §6.6 第 5、7 列共用 T-05。只標出卡片已有的證據，不推論受害事實。
          if (it.action === 'T-05') {
            var basis = watchHits(it, lang).length ? s.sopWatch :
              hasTag(it, 'ransom') && hasTag(it, 'taiwan') ? s.sopRansomTw :
              hasTag(it, 'darkweb') ? s.sopDark : '';
            if (basis) parts.push('<span class="sop-basis">' + e(basis) + '</span>');
          }
          var sop = sopText(it.action, lang);
          parts.push(s.actionLbl + '<strong>' + e(it.action) + '</strong>' + (sop ? ' ' + e(sop) : ''));
        }
        if (it.owner) parts.push('Owner ' + e(it.owner));
        if (it.sla) parts.push('SLA ' + e(it.sla));
        return parts.length ? '<p class="action">' + parts.join(' · ') + '</p>' : '';
      }

      // 主清單與封存共用後端判定。舊版第 4、6 列文字相同，無法從舊說明辨別命中原因。
      function taiwanLine(it) {
        var a = obj(it.assessment);
        var level = a.twLevel === STR.zh.twHigh ? s.twHigh : a.twLevel === STR.zh.twMedium ? s.twMedium :
          a.twLevel === STR.zh.twLow ? s.twLow : '';
        var note = lang === 'en' ? a.twNoteEn : a.twNoteZh;
        if (!level || typeof note !== 'string' || !note.trim()) return '';
        if (note === STR.zh.twOldKeyword || note === STR.en.twOldKeyword) note = s.twLegacyNote;
        return '<p class="meta tw-relevance">' + fmt(s.twRelevance, { level: level }) +
          ' · ' + e(note) + '</p>';
      }

      // 監控名單命中(第 26 張決議 6):公司身分由 matchedCompanies 呈現(暗網受害者名稱已遮蔽,不嘗試還原)
      function watchLine(it, opt) {
        var sub = typeof opt.sub === 'function' ? opt.sub : null;          // 群組分頁:命中公司旁標子產業(第 10 張決議 D2)
        var shown = watchHits(it, lang).map(function (h) {
          var name = e(h.name), label = sub ? sub(h.company) : '';
          return label ? fmt(s.watchWithSub, { name: name, sub: label }) : name;
        });
        return shown.length ? '<p class="watch">' + s.watchLbl + shown.join(s.listSep) + '</p>' : '';
      }

      // 確認清單的證據(AC-R05):只取 §10.4 白名單導出的四個欄位,每筆一行
      function confirmationLines(it) {
        return list(it.confirmationSources).filter(function (x) { return x && typeof x === 'object'; }).map(function (x) {
          var key = own(EVIDENCE_TYPE_KEY, x.type);
          var parts = [key ? s[key] : e(x.type)];   // i18n:資料值(表外的類型原樣顯示)
          var links = list(x.urls).map(function (url, i) {
            return '<a href="' + u(url) + '" target="_blank" rel="noopener noreferrer">' + fmt(s.evidenceLbl, { n: i + 1 }) + '</a>';
          });
          if (links.length) parts.push(links.join(s.listSep));
          parts.push(e(taipeiDate(x.confirmedAt)));
          if (typeof x.confirmedBy === 'string' && x.confirmedBy) parts.push(s.confirmedByLbl + e(x.confirmedBy));
          return '<p class="confirmed">' + s.confirmedLbl + parts.join(' · ') + '</p>';
        }).join('');
      }

      // 撤回紀錄依 §10.4 對不到是哪一筆確認;卡片上同時有確認證據時寫明是「另有 N 筆」,避免誤以為眼前的證據已撤回
      function retractionLine(it, hasConfirmed) {
        var r = list(it.confirmationRetractions);
        if (!r.length) return '';
        var dates = r.map(function (x) { return e(taipeiDate(x && x.retractedAt)); }).join(s.listSep);
        return '<p class="retracted">' + (hasConfirmed ? fmt(s.retractedOtherLbl, { n: r.length, dates: dates }) :
          fmt(s.retractedLbl, { dates: dates })) + '</p>';
      }

      // 升降級的前後值:優先序有變就顯示優先序,否則顯示信心。只取自固定的表;任一邊不在表裡回空字串(不顯示資料原文)
      function trendPair(tr) {
        var from = own(PRIORITY_CLASS, tr.fromPriority) && tr.fromPriority, to = own(PRIORITY_CLASS, tr.toPriority) && tr.toPriority;
        if (!from || !to) return '';
        if (from !== to) return from + '→' + to;
        var fromConf = own(CONFIDENCE, tr.fromConfidence), toConf = own(CONFIDENCE, tr.toConfidence);
        return fromConf && toConf ? s[fromConf.labelKey] + '→' + s[toConf.labelKey] : '';
      }

      function trendBadge(it) {
        var fresh = it.isNew === true ? ' <span class="new-badge">' + s.newBadge + '</span>' : '';   // 流量旗標(§6.9),只認布林 true
        var trend = own(TREND, it.transitionStatus);
        if (!trend) return fresh;
        var pair = trendPair(obj(it.transition));
        return fresh + ' <span class="trend ' + trend.cls + '"><span aria-hidden="true">' + trend.arrow + '</span> ' +
          s[trend.labelKey] + (pair ? ' ' + pair : '') + '</span>';
      }

      // `opt.sub`(可選):群組分頁傳入的子產業查表;其他分頁不傳
      function renderCard(it, opt) {
        opt = obj(opt);
        it = it && typeof it === 'object' ? it : {};
        var conf = own(CONFIDENCE, it.confidence) || CONFIDENCE_UNKNOWN;
        var pending = it.unverifiedClaim === true;
        var confirmed = confirmationLines(it);
        var badge = pending ? ' <span class="pending">' + s.pending + '</span>' :
          isFire(it) ? ' <span class="fire" aria-label="' + s.fireLabel + '">🔥</span>' : '';
        return '<article class="card ' + (own(PRIORITY_CLASS, it.priority) || 'p9') + ' conf-' + conf.cls + '" data-id="' + e(it.id) + '">' +
          '<h3><span class="prio">' + e(it.priority) + '</span> <span class="rule">' + e(it.priorityRule) + '</span>' + badge + trendBadge(it) +
          ' <a href="' + u(it.url) + '" target="_blank" rel="noopener noreferrer">' + e(it.title) + '</a></h3>' +
          '<div class="meta"><span class="conf conf-' + conf.cls + '"><span class="conf-icon" aria-hidden="true">' + conf.icon +
          '</span>' + s[conf.labelKey] + '</span> ' + admiraltyChip(it) + s.dateLbl + e(taipeiDate(it.date)) + '</div>' +
          priorityLine(it) + watchLine(it, opt) + taiwanLine(it) + '<p class="summary">' + e(it.summary) + '</p>' + vulnMeta(it) + kevMeta(it) + sourcesLine(it) + actionLine(it) + confirmed + retractionLine(it, confirmed !== '') +
          '</article>';
      }

      // ── 分頁工具(第 25 張 S6)──
      function hero(duty) {
        var onDuty = duty.duty, deputy = duty.deputy;
        return '<section class="hero">' + mascotImg(onDuty, 'hero', { cls: 'hero-art' }) +
          '<div class="hero-text"><p class="kicker">AI SOC ANALYST · ' + e(onDuty.name) + '</p><h2>' + s.heroTitle + '</h2><p>' +
          s.heroDesc + '</p><span class="deputy">' + mascotImg(deputy, 'avatar', { decorative: true, lazy: true }) +
          s.deputy + e(deputy.name) + '</span></div></section>';
      }

      function prioSection(items, prio) {
        var rows = items.filter(function (it) { return it.priority === prio; });
        return '<section class="prio-list"><h2>' + prio + '(' + rows.length + ')</h2>' +
          (rows.length ? rows.map(function (it) { return renderCard(it); }).join('') : '<p class="empty">' + fmt(s.emptyPrio, { prio: prio }) + '</p>') + '</section>';
      }

      function sourceRow(h) {
        h = obj(h);
        var status = sourceStatus(h);
        var cls = own(STATUS_CLASS, status) || 'unk';
        var statusKey = own(STATUS_KEY, status);
        var notes = [h.error, h.degraded].filter(function (x) { return x; }).map(e);
        if (num(h.truncated) > 0) notes.push(fmt(s.truncated, { n: e(h.truncated) }));
        if (status === 'stale') {
          notes.push(fmt(s.stale, { n: e(h.staleDays) }));
          if (num(h.items) > 0) notes.push(s.unchanged);
        }
        var name = pickByLang(lang, h.name_en, h.name_zh, h.key);   // 備註照資料原文(F-6)
        return '<tr><td>' + orDash(name) + '</td><td>' + orDash(h.tier) + '</td><td class="status ' + cls + '">' +
          (statusKey ? s[statusKey] : orDash(h.status)) + '</td><td>' + orDash(h.items) + '</td><td>' + orDash(h.raw) + '</td><td>' +
          orDash(h.ms) + '</td><td>' + e(taipeiDate(h.lastData)) + '</td><td>' + (notes.length ? notes.join(' ; ') : '—') + '</td></tr>';
      }

      // 分頁本體掛在 VIEWS 上;這裡提供已綁定跳脫函式與字串表的工具,未跳脫的 renderer 也就畫出未跳脫的分頁(測試有牙齒)
      var kit = { e: e, u: u, s: s, lang: lang, list: list, obj: obj, orDash: orDash, renderCard: renderCard, tile: tile,
        countStatus: countStatus, hero: hero, prioSection: prioSection, sourceRow: sourceRow };

      function renderView(viewId, data, duty, arch) {
        return viewOf(viewId).render(kit, obj(data), duty, arch);
      }

      // ── 外框(第 25 張 S7):側欄、手機頁首、資料時間、頁尾免責聲明(F-14)──
      function viewLabel(v) { return s[v.labelKey]; }
      function viewIcon(v) { return v.iconKey ? s[v.iconKey] : v.icon; }

      // 導覽項目(AC-F12):aria-label 是完整名稱(P0/P1 另含筆數);畫面上桌面顯示完整名稱、手機底部導覽顯示短名稱
      function navItem(v, current, badge) {
        var on = v.id === current, count = v.badge && badge ? badge : 0;
        var name = count ? fmt(s.navNameCount, { label: viewLabel(v), n: count }) : viewLabel(v);
        return '<a class="nav-item' + (on ? ' active' : '') + '" href="#' + v.id + '"' + (on ? ' aria-current="page"' : '') +
          ' aria-label="' + name + '"><span class="nav-icon" aria-hidden="true">' + viewIcon(v) + '</span><span class="nav-label">' +
          viewLabel(v) + '</span><span class="nav-short" aria-hidden="true">' + (v.shortKey ? s[v.shortKey] : v.short) + '</span>' +
          (count ? '<span class="nav-badge" aria-hidden="true">' + count + '</span>' : '') + '</a>';
      }

      // 語言切換鈕顯示另一種語言(讓看不懂目前語言的人也找得到)
      function langToggle() {
        var other = lang === 'en' ? 'zh' : 'en';
        return '<button type="button" class="lang-toggle" lang="' + htmlLang(other) + '" aria-label="' +
          STR[other].langSwitchTo + '">' + STR[other].langName + '</button>';
      }

      // 外框:側欄、手機頁首、頁首(topInner)、主內容(mainInner)、頁尾免責聲明。資料載入失敗時也保留(AC-F03、F-14)。
      function frame(viewId, duty, badge, topInner, mainInner) {
        var current = viewOf(viewId), onDuty = duty.duty;
        return '<div class="layout"><a class="skip" href="#view">' + s.skip + '</a><aside class="side">' + mascotImg(onDuty, 'bust', { cls: 'side-bust', lazy: true }) +
          '<p class="side-name">' + s.onDuty + e(onDuty.name) +
          '</p><nav class="side-nav" aria-label="' + s.navLabel + '">' +
          VIEWS.filter(function (v) { return !v.navAs; }).map(function (v) { return navItem(v, current.navAs || current.id, badge); })
            .join('') + '</nav></aside>' +
          '<div class="content"><header class="mobile-head">' + mascotImg(onDuty, 'avatar', {}) +
          '<span class="mpt-icon" aria-hidden="true">' + viewIcon(current) +
          '</span><span class="mpt-name">' + viewLabel(current) + '</span></header>' +
          '<header class="top"><h1>' + s.siteTitle + '</h1>' + langToggle() + topInner + '</header>' +
          '<main id="view" tabindex="-1">' + mainInner(current.id) + '</main>' +
          '<footer class="disclaimer"><p>' + s.disclaimer + '</p></footer></div></div>';
      }

      // 燈號:文字加各自的圖示,不只靠顏色(比照 F-7);不在表裡的狀態一律當成 unknown
      function ledHtml(live) {
        var name = own(LED, live.led) ? live.led : 'unknown', led = LED[name];
        return ' <span class="led led-' + name + '" role="status"><span class="led-icon" aria-hidden="true">' + led.icon + '</span>' +
          led.word + ' · ' + s[led.note] + '</span>';
      }

      // 過期時的頁首橫幅(L2-14):每個分頁都看得到。不帶 role=alert:整頁重繪(切分頁、篩選)時讀屏軟體會每次重唸
      function staleBanner(live) {
        return live.led === 'stale' && typeof live.ageHours === 'number' ?
          '<div class="stale-banner"><p>' + fmt(s.staleBanner, { n: e(live.ageHours) }) + '</p></div>' : '';
      }

      // run-status(F-4、AC-F08、INV-30):只有 generatedAt 與本輪 latest.json 相同才採用;不同、缺漏或形狀不對就整段不顯示
      function runStatusSection(rs, generatedAt) {
        rs = obj(rs);
        if (typeof generatedAt !== 'string' || rs.generatedAt !== generatedAt) return '';
        // 三個清單都要是非空字串的陣列;看不懂就整段不顯示,不得落到「本輪沒有降級或警示」
        var lists = [rs.criticalErrors, rs.criticalStale, rs.warnings];
        var wellFormed = lists.every(function (rows) {
          return Array.isArray(rows) && rows.every(function (x) { return typeof x === 'string' && x; });
        });
        if (!wellFormed) return '';
        function block(title, rows) {
          return rows.length ? '<h3>' + title + '</h3><ul>' + rows.map(function (x) { return '<li>' + e(x) + '</li>'; }).join('') + '</ul>' : '';
        }
        var body = block(s.rsErrors, rs.criticalErrors) + block(s.rsStale, rs.criticalStale) + block(s.rsWarnings, rs.warnings);
        return '<section class="run-status"><h2>' + s.rsTitle + '</h2>' + (body || '<p class="empty">' + s.rsCalm + '</p>') + '</section>';
      }

      // live(可省略):{ led, ageHours, runStatus };start() 每次繪製都會帶,單獨呼叫時不帶就不畫燈號與 run-status
      function renderShell(viewId, data, duty, arch, live) {
        data = obj(data);
        live = live && typeof live === 'object' ? live : null;
        return frame(viewId, duty, highRisk(data.items).length,
          '<p class="generated">' + fmt(s.dataTime, { t: e(taipeiDateTime(data.generatedAt)) }) + (live ? ledHtml(live) : '') +
          '</p><p class="meta">' + s.rulesVersion + e(data.rulesVersion) +
          fmt(s.kevTotal, { n: e(data.kevCatalogTotal) }) + '</p>' + (live ? staleBanner(live) : '') +
          (live ? '<div class="poll-warning" role="status"></div>' : ''),
          function (id) {
            return renderView(id, data, duty, arch) + (live && id === 'sources' ? runStatusSection(live.runStatus, data.generatedAt) : '');
          });
      }

      // 載入失敗:頁首顯示錯誤與重試鍵,主內容只說載入失敗,不繪製需要資料的區塊(AC-F03)
      // 封存分頁不依賴主資料(第 14 張決議 Q3;F-3 只隱藏依賴主資料的區塊):照常畫出
      function renderError(message, viewId, duty, arch) {
        return frame(viewId, duty, 0,
          '<div class="error-banner" role="alert"><p>' + e(message) + '</p><button type="button" class="retry">' + s.retry +
          '</button></div>',
          function (id) { return id === 'archive' ? renderView(id, {}, duty, arch) : '<p class="empty">' + s.loadFailed + '</p>'; });
      }

      function archiveParts(arch) {
        var cur = archCurrent(kit, arch);
        return cur ? archParts(kit, kit.obj(arch), cur.month, cur.state) : null;
      }

      return { renderError: renderError, renderCard: renderCard, renderView: renderView, renderShell: renderShell, archiveParts: archiveParts, kit: kit };
    }

    var byLang = { zh: make('zh'), en: make('en') };
    function pick(lang) { return own(byLang, lang) || byLang.zh; }

    return {
      renderCard: function (it, lang) { return pick(lang).renderCard(it); },
      renderView: function (viewId, data, duty, lang, arch) { return pick(lang).renderView(viewId, data, duty, arch); },
      renderShell: function (viewId, data, duty, lang, arch, live) { return pick(lang).renderShell(viewId, data, duty, arch, live); },
      renderError: function (message, viewId, duty, lang, arch) { return pick(lang).renderError(message, viewId, duty, arch); },
      kit: byLang.zh.kit,
      archiveParts: function (lang, arch) { return pick(lang).archiveParts(arch); },
      kitFor: function (lang) { return pick(lang).kit; }
    };
  }

  var renderer = createRenderer(esc, safeUrl);

  // 圖片(吉祥物)載入失敗時隱藏,版面不壞(F-13、AC-F13)。已經失敗的快取圖不會再觸發 error,所以先檢查一次。
  function hideBrokenImages(root) {
    Array.prototype.forEach.call(root.querySelectorAll('img'), function (img) {
      var hide = function () { img.hidden = true; };
      if (img.complete && img.naturalWidth === 0) hide();
      else img.addEventListener('error', hide);
    });
  }

  function safeStorage(win) {
    try { return win.localStorage; } catch (err) { return null; }   // Safari 封鎖時連讀取屬性都會拋例外
  }

  var FETCH_TIMEOUT_MS = 15000;                                  // 等回應開始的時限(第 06 張決議 Q1)
  var BODY_TIMEOUT_MS = 60000;                                   // 回應開始後讀完本文的時限
  var POLL_MS = 300000;                                          // F-1:每 5 分鐘重抓一次
  var POLL_FAILS_OFFLINE = 2;                                    // 連續幾次輪詢失敗才算 OFFLINE(第 07 張決議 Q2)

  // 載入流程:輪值每次載入只算一次;hash 切換只重繪,不重抓資料、不換值班;
  // 載入失敗顯示錯誤橫幅與重試鍵,沒有資料時切分頁不繪製空殼(AC-F03)。
  function start(win) {
    if (!win || !win.document || typeof win.fetch !== 'function') return;
    var target = win.document.getElementById('app');
    if (!target) return;
    var storage = safeStorage(win);
    var duty = rotateDuty(storage, Math.random);
    var lang = readLang(storage);
    var data = null;
    var failed = false;
    var refreshingArchiveHash = null;
    // 封存分頁的狀態(M2 第 14 張):成功讀到的索引與月份留在頁面裡;失敗不留(F-3),重試或下次進來會重新請求
    var arch = { index: null, indexFailed: false, indexLoading: false, month: null, months: {}, prio: ARCH_PRIOS.slice(),
      conf: 'all', limit: ARCH_PAGE, shown: null, q: '' };

    // <html lang> 跟著介面語言,讀屏軟體才會用對的語音
    function applyLang() {
      var root = win.document.documentElement;
      if (root) root.lang = htmlLang(lang);
    }

    function on(sel, handler) {
      var node = target.querySelector(sel);
      if (node) node.addEventListener('click', handler);
    }

    // 重繪前後的鍵盤焦點(M4 第 25 張):整頁以 innerHTML 換掉,原本有焦點的節點會消失、焦點掉到 body。
    // 重繪前記下它是哪個連結(href)或哪顆按鈕(第一個 class 與 data-*),重繪後放回同一個;一律不捲動(F-1 保留捲動位置)
    function keyOf(node) {
      if (!node || typeof node.getAttribute !== 'function') return null;
      var id = node.getAttribute('id'), href = node.getAttribute('href'), cls = typeof node.className === 'string' ? node.className.split(/\s+/)[0] : '';
      if (id && /^[A-Za-z][-\w]*$/.test(id)) return { id: id };    // 主內容 #view(換頁退路、跳到主內容之後)沒有 href 也沒有 class
      // 同一個 href 可能出現好幾次(導覽與內容的暗網範圍、多張卡引用同一個網址):記住是第幾個,放回同一個位置
      if (href) return { href: href, nth: Math.max(0, sameHref(href).indexOf(node)) };
      // 只收合法的 class 名稱:含選擇器特殊字元(如 `:`)的拿去 querySelectorAll 會拋例外,整頁重繪跟著壞掉
      return /^[A-Za-z][-\w]*$/.test(cls) ? { cls: cls, data: JSON.stringify(node.dataset || {}) } : null;
    }
    function focusKey() { return keyOf(win.document && win.document.activeElement); }
    function sameHref(href) {
      return Array.prototype.filter.call(target.querySelectorAll('a[href]'), function (n) { return n.getAttribute('href') === href; });
    }
    function findByKey(key) {
      if (!key) return null;
      if (key.id) return target.querySelector('#' + key.id);
      if (key.href) {
        var links = sameHref(key.href);
        return links[key.nth] || links[0] || null;             // 新頁面沒有那麼多個(例如總覽的區域磚換到該分頁):取第一個
      }
      return Array.prototype.filter.call(target.querySelectorAll('.' + key.cls), function (n) {
        return JSON.stringify(n.dataset || {}) === key.data;
      })[0] || null;
    }
    // `fallback`:找不到同一個元素時改放的位置(換頁用 '#view';輪詢不給——找不到就不搬動)。
    // `scroll`:換頁與重繪不捲動(F-1);使用者剛按的按鈕(onEachClick)照舊讓瀏覽器捲到它,有焦點的按鈕才不會留在畫面外
    function restoreFocus(key, fallback, scroll) {
      var node = findByKey(key) || (fallback ? target.querySelector(fallback) : null);
      if (!node || typeof node.focus !== 'function') return;
      if (scroll) node.focus(); else node.focus({ preventScroll: true });
    }
    function renderKeepingFocus(fallback) {
      var key = focusKey();
      render();
      restoreFocus(key, fallback);
    }

    // 綁定同一類按鈕的點擊;重繪後把焦點放回同一顆按鈕(同 class、同 data-*),鍵盤操作不會被丟回頁首
    function onEachClick(sel, handler) {
      Array.prototype.forEach.call(target.querySelectorAll(sel), function (node) {
        node.addEventListener('click', function () {
          var key = { cls: sel.replace(/^\./, ''), data: JSON.stringify(node.dataset || {}) };
          handler(node.dataset || {});
          restoreFocus(key, null, true);
        });
      });
    }

    // ── 新鮮度與輪詢(F-1、F-2、F-4;M3 第 07 張)──
    // 離線:瀏覽器回報離線,或連續 POLL_FAILS_OFFLINE 次輪詢失敗。輪詢失敗時已顯示的資料留著,更新警示與燈號。
    var runStatus = null, pollFails = 0, drawn = '';
    function nowMs() { return win.Date && typeof win.Date.now === 'function' ? win.Date.now() : Date.now(); }
    function isOffline() { return Boolean(win.navigator && win.navigator.onLine === false) || pollFails >= POLL_FAILS_OFFLINE; }
    function liveNow() {
      var live = freshness(data, nowMs(), isOffline());
      live.runStatus = runStatus;
      return live;
    }
    // 畫面上與新鮮度有關的部分只有燈號與過期橫幅的時數;這個鍵沒變就不必重繪(AC-F06)
    // 使用者會自己開合的兩種 <details>:Admiralty 依據、「其餘 KEV」群組(F-17)。重繪會換成新的、收合的節點,
    // 所以重繪前記下每一種各個位置的開合,重繪後照原位置展開回去。兩種分開查:互不影響彼此的位置。
    var KEEP_OPEN = ['details.adm', 'details.kev-rest'];
    function detailsOf(sel) { return Array.prototype.slice.call(target.querySelectorAll(sel) || []); }
    function openStates() {
      return KEEP_OPEN.map(function (sel) { return detailsOf(sel).map(function (d) { return d.open; }); });
    }
    function restoreOpen(states) {
      states.forEach(function (opened, k) {
        detailsOf(KEEP_OPEN[k]).forEach(function (d, i) { if (opened[i]) d.open = true; });
      });
    }
    function statusKey(live) { return live.led + (live.led === 'stale' ? ':' + live.ageHours : ''); }
    // 重繪但保留捲動位置(分頁在 hash、封存篩選在 arch,本來就不受重繪影響)。
    // sameData:資料沒變(只是燈號或 run-status 變了)時,卡片順序不變,把使用者展開的 Admiralty 依據照原位置展開回去;
    // 換了新資料就不還原(同一個位置可能是別張卡)
    function redraw(sameData) {
      var y = win.scrollY || 0;
      var opened = sameData ? openStates() : [];
      renderKeepingFocus(null);                                   // 找不到同一個元素就不搬動(讀到一半不被帶走)
      restoreOpen(opened);
      if (typeof win.scrollTo === 'function') win.scrollTo(0, y);
    }
    // 首次失敗直接更新狀態文字，不重建卡片或移動焦點。換頁與切換語言時也要還原。
    function pollWarning() {
      var box = target.querySelector('.poll-warning');
      var message = pollFails ? STR[lang].pollWarning : '';
      if (box && box.textContent !== message) box.textContent = message;
    }
    function refreshLed() {
      if (failed || !data) return;
      if (statusKey(liveNow()) !== drawn) redraw(true);
    }
    // 網路恢復、分頁回到前景:先更新燈號,再立刻輪詢一次(不必等到下一個間隔)
    function wake() { refreshLed(); poll(); }
    // run-status:抓到就留著,要不要顯示由繪製端比對 generatedAt 決定(AC-F08);抓不到就當作沒有,不算錯誤。
    // 等待期間主資料又換了一輪時不採用:舊一輪的回應晚到,不得蓋掉新一輪的
    function fetchRunStatus() {
      var round = data.generatedAt;
      getJson('data/run-status.json').then(function (rs) {
        if (data.generatedAt !== round) return;
        runStatus = rs;
        if (route(win.location && win.location.hash) === 'sources') redraw(true);
      }).catch(function () { /* 沒有 run-status 也能運作 */ });
    }
    // 輪詢:相同資料不重繪;新資料重繪並重抓 run-status;錯誤畫面時等於自動重試;請求進行中不另發
    function poll() {
      if (loading) return;
      if (failed || !data) { load(); return; }
      loading = true;
      fetchLatest()
        .then(function (d) {
          var delta = roundTime(d.generatedAt) - roundTime(data.generatedAt);
          if (delta < 0) throw new Error('older round');
          pollFails = 0;
          return delta > 0 ? d : null;
        })
        .catch(function () { pollFails += 1; return null; })
        .then(function (fresh) {
          loading = false;
          pollWarning();
          if (!fresh) { refreshLed(); return; }
          refreshingArchiveHash = onArchiveView() && arch.index ? win.location.hash : null;
          arch = Object.assign({}, arch, { index: null, indexFailed: false, indexLoading: false, months: {} });
          data = fresh;
          redraw(false);
          fetchRunStatus();
        });
    }

    function render() {
      var hash = win.location && win.location.hash, view = route(hash);
      if (view === 'archive') prepareArchive(archiveMonth(hash));
      // 換輪時保留上一輪完整畫面,直到目前月份能一次重繪,避免載入中畫面移走焦點與捲動位置。
      if (refreshingArchiveHash && refreshingArchiveHash === hash &&
          (arch.indexLoading || (arch.months[arch.shown] && arch.months[arch.shown].loading))) return;
      refreshingArchiveHash = null;
      var live = liveNow();
      drawn = statusKey(live);
      var oldBox = target.querySelector('.arch-search'), doc = win.document;
      var caret = oldBox && doc && doc.activeElement === oldBox ? [oldBox.selectionStart, oldBox.selectionEnd] : null;
      target.innerHTML = failed ? renderer.renderError(STR[lang].loadError, view, duty, lang, arch) :
        renderer.renderShell(view, data, duty, lang, arch, live);
      pollWarning();
      hideBrokenImages(target);
      centerCurrentNav();
      on('.retry', load);                                       // 只有錯誤畫面有重試鍵
      onEachClick('.arch-retry', function () { forgetArchiveFailures(); render(); });
      onEachClick('.arch-prio', function (d) {                         // 多選;全部取消時回到全選(不會變成空清單)
        var i = arch.prio.indexOf(d.archPrio);
        if (i >= 0) arch.prio.splice(i, 1); else if (ARCH_PRIOS.indexOf(d.archPrio) >= 0) arch.prio.push(d.archPrio);
        if (!arch.prio.length) arch.prio = ARCH_PRIOS.slice();
        render();
      });
      onEachClick('.arch-conf', function (d) {
        if (ARCH_CONFS.some(function (c) { return c[0] === d.archConf; })) arch.conf = d.archConf;
        render();
      });
      bindArchMore();
      bindArchSearch(caret);
      on('.lang-toggle', toggleLang);
      on('.skip', skipToMain);
    }

    // 手機底部導覽放不下時(M4 第 12 張 D8、D10),把目前分頁捲到導覽列中間。
    // 只改導覽列自己的 scrollLeft:scrollIntoView 會連整頁一起捲,破壞重繪保留捲動位置(F-1)
    function centerCurrentNav() {
      var nav = target.querySelector('.side-nav'), cur = target.querySelector('.nav-item[aria-current="page"]');
      if (!nav || !cur || !(nav.scrollWidth > nav.clientWidth)) return;
      nav.scrollLeft = cur.offsetLeft - (nav.clientWidth - cur.offsetWidth) / 2;
    }

    function bindArchMore() { onEachClick('.arch-more', function () { arch.limit += ARCH_PAGE; render(); }); }

    // 封存搜尋框(M2 第 21 張):整頁重畫後的搜尋框是新的節點——以 DOM 屬性放回字串(不經 HTML);重畫前焦點在搜尋框就放回去並還原游標。
    // 打字時不整頁重畫:只改寫筆數與結果區,搜尋框是同一個節點,輸入法組字不被打斷。
    function bindArchSearch(caret) {
      var box = target.querySelector('.arch-search');
      if (!box) return;
      box.value = arch.q;
      function apply() {
        arch.q = String(box.value == null ? '' : box.value).slice(0, ARCH_Q_MAX);
        arch.limit = ARCH_PAGE;
        var parts = renderer.archiveParts(lang, arch), count = target.querySelector('.arch-count'), results = target.querySelector('.arch-results');
        if (!parts || !count || !results) return;
        count.textContent = parts.count;                         // 筆數是純文字(月份已通過 YYYY-MM 檢查),不經 HTML
        results.innerHTML = parts.results;                       // 與整頁重畫同一個繪製器的輸出(資料欄位皆已跳脫;關鍵字不在其中)
        hideBrokenImages(results);                              // 只處理換上去的卡片;對整頁重掛會讓每張圖累積監聽
        bindArchMore();
      }
      // 輸入法組字期間不篩:未選定的注音符號會讓結果閃成 0 筆(讀屏軟體也會跟著念)。選字完成後補篩一次——
      // 各瀏覽器 compositionend 與最後一個 input 的先後不一,兩個事件都接
      box.addEventListener('input', function (ev) { if (!(ev && ev.isComposing)) apply(); });
      box.addEventListener('compositionend', apply);
      if (caret) {
        if (typeof box.focus === 'function') box.focus();
        if (typeof box.setSelectionRange === 'function') { try { box.setSelectionRange(caret[0], caret[1]); } catch (err) { /* 有些瀏覽器的 search 欄位不支援 */ } }
      }
    }

    // 切換語言:記住設定(拋例外就只是不記住)、hash 不動(分頁與暗網範圍保留)、捲動位置還原、不重抓資料
    // 重繪後還原使用者展開過的 Admiralty 晶片(同一分頁、同一份資料,卡片順序不變),並把焦點放回切換鈕
    function toggleLang() {
      var y = win.scrollY || 0;
      var opened = openStates();
      lang = lang === 'en' ? 'zh' : 'en';
      saveLang(storage, lang);
      applyLang();
      render();
      restoreOpen(opened);
      var toggle = target.querySelector('.lang-toggle');
      if (toggle && typeof toggle.focus === 'function') toggle.focus();
      if (typeof win.scrollTo === 'function') win.scrollTo(0, y);
    }

    // 跳到主內容:用一般的 href="#view" 會觸發 hashchange 被當成未知分頁,所以攔下來改成移動焦點
    function skipToMain(ev) {
      if (ev && typeof ev.preventDefault === 'function') ev.preventDefault();
      var main = target.querySelector('#view');
      if (main && typeof main.focus === 'function') main.focus();
    }

    // ── 封存(M2 第 14 張)──
    // 請求掛住(不回應也不斷線)時算失敗,畫面才會出現錯誤與重試(AC-F03、AC-F04)。時限分兩段:
    // 等回應開始最多 FETCH_TIMEOUT_MS;回應開始後,讀完本文另有 BODY_TIMEOUT_MS(慢但有在傳的大檔不該被切掉)。
    // 到期時中斷請求(有 AbortController 的話);逾時後才回來的結果不採用。沒有 setTimeout 的環境不設時限。
    function getJson(url) {
      // 條件式請求(M4 第 24 張):每次都向伺服器確認(新鮮度與 no-store 相同,不吃 max-age 的舊快取),
      // 資料沒變時伺服器回 304、不重傳本文——輪詢一天 288 次、資料只換兩輪
      var opts = { cache: 'no-cache' };
      var ctl = typeof win.AbortController === 'function' ? new win.AbortController() : null;
      if (ctl) opts.signal = ctl.signal;
      var timed = typeof win.setTimeout === 'function';
      var timer = null, expire;
      var limit = new Promise(function (resolve, reject) { expire = reject; });
      function disarm() {
        if (timer !== null && typeof win.clearTimeout === 'function') win.clearTimeout(timer);
        timer = null;
      }
      function arm(ms) {
        disarm();
        var mine = timer = win.setTimeout(function () {
          if (mine !== timer) return;                             // 已經換成下一段或已結束
          if (ctl) ctl.abort();
          expire(new Error('timeout'));
        }, ms);
      }
      if (timed) arm(FETCH_TIMEOUT_MS);
      var req = win.fetch(url, opts).then(function (res) {
        if (timed) arm(BODY_TIMEOUT_MS);
        if (!res.ok) throw new Error('HTTP ' + res.status);
        return res.json();
      });
      if (!timed) return req;
      return Promise.race([req, limit]).then(function (d) { disarm(); return d; }, function (err) { disarm(); throw err; });
    }

    function onArchiveView() { return route(win.location && win.location.hash) === 'archive'; }

    // 繪製前呼叫:記下選的月份(換月份時「顯示更多」重設),需要時開始抓索引或月份(先標成讀取中,結果回來再重繪)
    function prepareArchive(month) {
      arch.month = month;
      if (!arch.index) {
        if (!arch.indexFailed && !arch.indexLoading) fetchIndex();
        return;
      }
      var m = month || newestMonth(arch.index);
      if (m !== arch.shown) { arch.shown = m; arch.limit = ARCH_PAGE; }
      if (m && !own(arch.months, m) && inIndex(arch.index, m)) fetchMonth(m);
    }

    // 失敗不快取(F-3):重試、或離開再回到封存分頁時清掉失敗紀錄,下次繪製重新請求
    function forgetArchiveFailures() {
      arch.indexFailed = false;
      Object.keys(arch.months).forEach(function (m) { if (arch.months[m].failed) delete arch.months[m]; });
    }

    function fetchIndex() {
      var cache = arch;
      cache.indexLoading = true;
      getJson('data/archive/index.json').then(function (d) {
        if (!d || typeof d !== 'object' || !Array.isArray(d.months)) throw new Error('bad index shape');   // 形狀不對也是失敗,不快取(F-3)
        cache.index = d;
      }).catch(function () { cache.indexFailed = true; })
        .then(function () { cache.indexLoading = false; if (cache === arch && onArchiveView()) render(); });
    }

    function fetchMonth(m) {
      var cache = arch;
      cache.months[m] = { loading: true };
      getJson('data/archive/' + m + '.json').then(function (d) {
        var items = d && typeof d === 'object' ? d.items : null;
        if (!items || typeof items !== 'object' || Array.isArray(items)) throw new Error('bad month shape');   // 同上(F-3)
        cache.months[m] = { items: Object.keys(items).map(function (k) { return items[k]; }) };
      }).catch(function () { cache.months[m] = { failed: true }; })
        .then(function () { if (cache === arch && onArchiveView()) render(); });
    }

    // v1 的核心欄位以 pipeline.build_latest 為準。單張卡片仍由繪製端個別容錯。
    function validCounts(counts, required) {
      return counts && typeof counts === 'object' && !Array.isArray(counts) &&
        required.every(function (key) { return Object.prototype.hasOwnProperty.call(counts, key); }) &&
        Object.keys(counts).every(function (key) { return Number.isSafeInteger(counts[key]) && counts[key] >= 0; });
    }
    function validLatest(d) {
      return d && d.schemaVersion === 1 && !isNaN(roundTime(d.generatedAt)) &&
        typeof d.rulesVersion === 'string' && d.rulesVersion.trim().length > 0 &&
        Array.isArray(d.items) && Array.isArray(d.health) &&
        validCounts(d.prioCounts, ['P0', 'P1', 'P2', 'P3']) &&
        validCounts(d.confCounts, ['confirmed', 'credible', 'unverified']) &&
        validCounts(d.newCounts, ['P0', 'P1', 'total']) &&
        validCounts(d.kpis, ['ransomLeak', 'unverified']);
    }

    // 請求進行中再按重試不多發請求(決議 Q3)。
    var loading = false;
    function fetchLatest() {
      return getJson('data/latest.json').then(function (d) {
        if (!validLatest(d)) throw new Error('bad latest shape');
        return d;
      });
    }
    function load() {
      if (loading) return;
      loading = true;
      fetchLatest()
        .then(function (d) {
          data = d; failed = false; pollFails = 0;
        })
        .catch(function () { failed = true; })
        .then(function () {
          loading = false;
          if (!failed) fetchRunStatus();
          try { render(); } catch (err) {                         // 資料到了但畫不出來:退回錯誤畫面,仍可重試
            if (failed) throw err;
            if (win.console && typeof win.console.error === 'function') win.console.error(err);   // 原因留在主控台
            failed = true;
            render();
          }
        });
    }

    // 列印(AC-F11、AC-F15):Admiralty 依據與「其餘 KEV」群組收在 <details> 裡,列印前全部展開,列印後只關回原本關著的
    var openedForPrint = [];
    function beforePrint() {
      openedForPrint = KEEP_OPEN.reduce(function (all, sel) { return all.concat(detailsOf(sel)); }, []).filter(function (d) { return !d.open; });
      openedForPrint.forEach(function (d) { d.open = true; });
    }
    function afterPrint() {
      openedForPrint.forEach(function (d) { d.open = false; });
      openedForPrint = [];
    }

    if (typeof win.addEventListener === 'function') {
      win.addEventListener('hashchange', function () {
        if (!data && !failed) return;                             // 還在載入:等結果再畫
        if (!onArchiveView()) forgetArchiveFailures();                // 離開封存分頁:回來時重抓失敗的部分
        renderKeepingFocus('#view');                                  // 上一頁/下一頁(焦點本來不在連結上)時移到主內容
        if (typeof win.scrollTo === 'function') win.scrollTo(0, 0);
      });
      win.addEventListener('online', wake);
      win.addEventListener('offline', refreshLed);
      win.addEventListener('beforeprint', beforePrint);
      win.addEventListener('afterprint', afterPrint);
    }
    if (typeof win.setInterval === 'function') win.setInterval(poll, POLL_MS);
    if (typeof win.document.addEventListener === 'function') {      // 背景分頁的計時器會被凍結或延後:回到前景時補一次
      win.document.addEventListener('visibilitychange', function () { if (win.document.visibilityState === 'visible') wake(); });
    }
    applyLang();
    load();
  }

  return {
    esc: esc, safeUrl: safeUrl, route: route, archiveMonth: archiveMonth, archTokens: archTokens, ARCH_Q_MAX: ARCH_Q_MAX, archiveParts: renderer.archiveParts, highRisk: highRisk, p1Bucket: p1Bucket, sortItems: sortItems, isTaiwan: isTaiwan, darkItems: darkItems, groupItems: groupItems, watchNames: watchNames, isFire: isFire, ANALYSTS: ANALYSTS, rotateDuty: rotateDuty, SOP_TEXT: SOP_TEXT, SOP_TEXT_EN: SOP_TEXT_EN, sopText: sopText, createRenderer: createRenderer,
    renderCard: renderer.renderCard, renderView: renderer.renderView, kit: renderer.kit, kitFor: renderer.kitFor, VIEWS: VIEWS, STR: STR, readLang: readLang, taipeiDateTime: taipeiDateTime, saveLang: saveLang, renderShell: renderer.renderShell, renderError: renderer.renderError, start: start, freshness: freshness,
    ALLOWED_TAGS: ['header', 'h1', 'h2', 'h3', 'p', 'main', 'section', 'ul', 'li', 'strong', 'table', 'thead',
      'tbody', 'tr', 'th', 'td', 'article', 'a', 'span', 'details', 'summary', 'div', 'img', 'aside', 'nav', 'footer', 'button',
      'input']                                               // input 只有封存搜尋框一處(M2 第 21 張),屬性值都是固定字串、不帶 value
  };
});
