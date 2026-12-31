# DailySOCVitamin 重製規格書（SPEC）

| 項目 | 內容 |
|---|---|
| 文件版本 | 0.8.2（草案；**2026-12-31 修訂（M4 第 40 張，做法 A）**：經相關性過濾的新聞來源另看原始 feed 有沒有變，活著但沒有相關新聞不算逾期——§4.3 S-10、§5.1 `source-diagnostics.json`、附錄 B、附錄 E（新增 `params.sourceQuietDaysByCategory`，`rulesVersion` 2026-12-31b）、AC-S16～AC-S18。**2026-12-31 修訂（M4 第 44 張，做法 A）**：月封存檔的大小每輪量測並在超過門檻時警示——§5.1 `source-diagnostics.json`、§11 `data-quality`、§14、§15.2、附錄 B、附錄 E（新增 `params.archiveMonthWarnBytes`，`rulesVersion` 2026-12-31）、AC-O11～AC-O13。**2026-12-31 修訂（M4 第 43 張，做法 A）**：§9.1 `p1`、F-17、AC-F14、AC-F15（P1 的 KEV 分段呈現，不改優先序）。**2026-12-30 修訂**：§5.1 `source-diagnostics.json` 增加抓取去向的紀錄（M4 第 42 張第一階段，只記錄不拒絕）；對照現況更正 §5.1／§6.6／附錄 F（`collector/sop.json` 尚未實作）、§5.3（補 `schemaVersion`、`rulesVersion`）、§5.4（健康列實際欄位）、§10.2（平台防護的現況）、§14、§15.2（封存規模的實測）。**2026-12-29 修訂（M4 第 39 張）：儲存庫改為公開**——§0 決議 3／N-2／N-6、§3.1、§3.5、§5.1、§5.6、§10.2、§11（移除 `repo-visibility`、Actions 用量只量測）、INV-40、INV-43、AC-P06（撤銷）、AC-G11、AC-O09、§15；版本號待 M4 驗收時一併升版。**M3 有條件完成**(`reports/m3-acceptance.md`):§11 告警、看門狗與 Actions 用量實測；§9.2 前端新鮮度與降級；§5.9 來源帳自動欄位；§7.4 固定 Node 22 與部署前重驗前端；§3、F-16 內容安全政策；附錄 E 門檻收進 `params`(`2026-11-27`)；§9.1 封存搜尋；§15.1 AC-O01 隨先制簡報移到 M5、M3 列加註狀態；未完成的人工項目見該報告 §5。0.8.1:新增 §15.4 舊庫退場與切換；**M2 完成**:§5.1、§5.7 月封存與歷史檔(含 `idAliases`)、來源新鮮度併入歷史；§6.8 KPI 事件分類與走勢；§6.9 升降級與 `NEW`；§5.8 可設定的監控名單與 KPI 群組(`watchlistMeta`)、§9.1 群組分頁與封存分頁；§6.5.1 KEV 勒索旗標翻轉(`kevRansomFlip`)；§6.10 跨來源去重(`mergedIds`、`incidentMergeDays`)；§6.11 監控名單廠商漏洞的延續(`carryDays`)；§6.1 宣稱 id 正規化與遷移；§6.13 回放工具完整版與說明內文的 `KPI 差異`(AC-C09)；§7.1 第 2 步封存與歷史的個資清理；§10.1 檢查 6 暗網網址白名單、§10.3 暗網網址採白名單；附錄 E 同步為現行黃金檔 `2026-11-20a` 並以測試鎖住；§15.1 M2、M3 列加註已於較早階段完成或延後的項目。以下為 0.7.x 的修訂摘要:已納入 §0 決議；§10.3 個資遮蔽時機與受害者名稱處理修訂；§10.2 管理員旁路模式改為 `pull_request`；§6.3 雙聚合器比對容差定量並列入附錄 E `params`；§4.2 T6 核心新聞的視窗與上限定量；§4.2 TWCERT 兩頻道的視窗、上限與公告頁欄位去向；確認清單診斷檔改名 `state/confirmation-diagnostics.json`，M1 的來源新鮮度暫存 `state/source-freshness.json`；§10.3 未命中監控名單的暗網項目簡介不落地，遮罩目標的上限寫明為「不直接顯示」；§10.1 檢查 3 的同形字母與 URL／CSS 跳脫改為必做，檢查 4 的確認清單 `match` 已知鍵與短字串比對規則；§3.4、§7.4 發布改由收集 job 在資料 PR 合併後以 `workflow_dispatch` 觸發；外部存活回報由收集 job 移到發布 job，與 §11 一致；§7.4、§10.2 提交拆成獨立的提交 job，只有它持寫入權限；F-13 改為保留值班分析師（吉祥物）輪值並寫明輪值規則，新增 AC-F13；§15.1 M3 列的 AC-A09、AC-A11 屬判定層，歸回 M1，M3 只留 AC-A10、AC-A12，M1 列註明兩者的拆分） |
| 撰寫日期 | 2026-11-01 |
| 依據 | 既有實作 `DailySOCVitamin`（本機快照：最後資料 `generatedAt` = 2026-10-19T19:32:17+08:00） |
| 用語 | 「必須」＝強制；「不得」＝禁止；「應」＝強烈建議；「可」＝可選 |
| 專有名詞 | 首次出現以中文為主、英文置於括號或反引號內；識別字、檔名、欄位名一律用反引號 |

> **本規格的可信度分級**
> - **A 級（已對照原始碼逐行核對）**：第 4–7 章中的判定規則、Admiralty 評鑑、KPI 計算、升降級、封存與歷史、收集流程順序、常數。
> - **B 級（依 README、術語表、工作流程整理，未逐行核對實作）**：先制簡報、前端互動細節。這幾章只規範**外部可觀察行為**與驗收條件，內部演算法請重製前另行盤點 `preempt.py`。（來源帳的自動欄位計算已於 M3 第 10 張盤點原 `pcs._update_source_ledger` 後定案，見 §5.9。）
> - **C 級（§0 決議帶來的新設計，既有實作沒有）**：單庫與拆庫接縫（§3.5）、公開守門（§10.1）、私有欄位白名單（§10.4）、可設定的監控名單與 KPI 群組（§5.8、§6.8）、來源帳拆檔（§5.9）、規則變更紀律（§6.13）。這些是設計決議，建議動工前各做一次小型原型驗證。
> - 各章標題旁以【A】、【B】或【C】標示。

---

## 0. 決議紀錄（範圍已定案的事項）

| # | 問題 | 決議 | 影響章節 |
|---|---|---|---|
| 1 | 服務對象 | **通用臺灣 SOC**：監控名單、KPI 群組、處置對映皆為組態；預設資料集仍是電子五哥＋半導體＋電子製造，但規格不內建任何單一企業 | §1、§5.8、§6.6、§6.8 |
| 2 | 實驗 II 與 PCS | **都不納入**：AI 每日日報、機械查核、PCS 引擎、企業資產脈絡、CRA／NIS2 時鐘全部移出，另立專案；僅保留接縫（§8.3） | §8、§9、§12、§13、§15 |
| 3 | 儲存與託管 | 沿用 GitHub Actions＋Pages＋git 內 JSON；**單一儲存庫**放所有程式、規則、狀態與工作流程，**由工作流程直接部署 Pages**（artifact 只含 `docs/`）。**儲存庫自 2026-12 起公開**（擁有者 2026-12-29 裁示，M4 第 39 張；原決議是私有庫），站台仍只發布通過守門的 `docs/` | §3.5、§5.1、§7.4、§10、§11 |
| 4 | 後端相依 | **維持零第三方相依**（僅 Python 標準函式庫）；HTTP 抓取、feed 解析、日期處理自寫並以測試鎖住 | §3.3、§12.5、§13.12 |
| 5 | 公開站台的混合邊界 | 已由第 3 題吸收 | — |
| 6 | 規則變更裁定 | **PR 附回放驗收與還原方式**；擁有者可自行合併，不要求第二人核准 | §6.13、§12.5、§13.13 |
| 7 | 使用規模 | **小型：內部 SOC 數十人**；Pages 靜態站台足夠，無 SLA，新鮮度目標 18 小時 | §14 |
| N-1 | 原始碼公開與授權 | **不公開程式，只公開站台**：收集器、判定規則實作、確認流程、測試、工作流程都不出現在站台之外。站台本身（方法論頁、卡片上的 `priorityRule` 與 `admiraltyBasis`）仍會揭露判定概要，屬刻意透明，不算機密 | §1.2、§3.5、§10 |
| N-2 | 私有輸入取得方式 | **無跨庫憑證**：收集器與人工輸入（確認清單、來源帳人工欄位）同在一個儲存庫。儲存庫公開後這些輸入在庫內可讀，只是不上站台（§3.5）。（曾討論的「部署金鑰」只在日後拆庫時才會出現，見 §3.5 的接縫） | §3.5、§4.3、§10.2 |
| N-3 | 撤回原因是否公開 | **只公開「已撤回」狀態與時間，原因不公開**；原因只留在私有的確認清單供稽核 | §10.4 |
| N-4 | Actions 用量 | **每月 ≤ 3,000 分鐘（Pro 額度）**，M3 起每月實測；超過 80% 時提醒 | §11、§14 |
| N-6 | 是否需要獨立發布庫 | **先單庫、直接部署 Pages，保留日後拆庫的接縫**：發布抽象為「發布器」，現行實作是 Pages artifact；日後若方案或需求改變，可新增別的發布器實作而不動收集層與判定層（儲存庫公開後，接縫的用途改為「把人工輸入移到私有庫」，§3.5） | §3.5、§7.4、§10 |
| N-7 | 受害者名稱的遮蔽方式與時機 | **受害者名稱整個換成帶短雜湊的遮罩**，不只遮蔽夾帶的個資；**判定在記憶體用原始名稱完成，遮蔽只發生在寫檔出口**。代價：落地檔案與公開站台看不到未命中監控名單的暗網受害者名稱；隔輪只能做完全相符比對（見 §10.3） | §6.3、§7.1、§10.3、§12 |
| N-8 | 管理員對 `main` 規則集的旁路模式 | **`pull_request`**（只能在 PR 上旁路）。直推、強制推送、刪除 `main` 連管理員都被擋；平台故障（如 Actions 被帳務封鎖、`test` 無法回報）時，以**一個 PR** 旁路必要檢查後合併，旁路會記錄在 `rulesets/rule-suites`。不採 `always`（可直推、手滑也成功）、不採「無旁路」（平台故障時逼人停用整份規則集）、不採 `exempt`（規則不執行且不留紀錄）。需改寫 `main` 歷史時，暫時停用規則集、事後恢復。探針實測見 `reports/evidence/l02-pull-request-bypass-probe.md` | §10.2、INV-45 |
| D-1 | 規則 8（未核實→P3）先於規則 9（EPSS≥0.5→P2） | **保留現行順序**。實測 5,694 筆封存中 945 筆未核實項目沒有任何一筆 EPSS≥0.5（它們是勒索宣稱、無 CVE），順序目前無實際影響；理由是 EPSS 描述的是 CVE 而非宣稱本身，不得替不可信的來源背書 | §6.5 |
| D-2 | SOP 處置代號 | **為 IOC 類補觸發 `T-04`／`T-06`**（其餘 `T-03`、`T-07`、`T-08` 為保留代號）。ThreatFox 彙總卡新增 `iocStats`，高信心 C2 數量大於 0 時指派 `T-06`，其餘 IOC 類指派 `T-04`。本系統只給處置建議與責任歸屬，**不執行阻擋** | §4.2、§6.6、附錄 F |
| D-3 | 資訊可信度 5 | **國別矛盾自動評 5**：來源標受害者在臺灣、內文明寫中國企業、無臺灣關鍵字、未命中監控名單、且無獨立確認時，資訊可信度評 5（`confidence = unverified`，落 `R-UNVERIFIED`）。6 仍只保留給 F6 | §6.4.2、§13.2 |
| D-4 | 先制簡報與每月人工評鑑 | **只做先制簡報**（M5 排入範圍）；**每月人工評鑑不實作**，移出範圍。品質把關改靠回放驗收與固定資料測試 | §8.1、§8.2、§8.3、§10、§11、§15 |
| D-5 | 外部存活監控 | **healthchecks.io**（check 的 period 12h、grace 4h），以 secret `HEALTHCHECK_PING_URL` 設定，部署完成後回報；維持「應」 | §4.3、§11、§13.10 |
| D-6 | `T-04`、`T-06` 的 Owner 與 SLA | `T-04` ＝ SOC → IT 基礎架構／24h；`T-06` ＝ SOC L2（Detection Queue）／**24h**（前端字典的「15 分鐘級」改為日後自動化後的目標，因為本系統不執行阻擋） | §6.6、附錄 E、附錄 F |
| D-7 | ThreatFox「高信心 C2」定義 | **`threat_type = botnet_cc` 且 `confidence_level ≥ 75`**。已對照官方 API 文件：`confidence_level` 為 0–100 整數，文件未定義各等級意義，門檻為本專案決議 | §4.2、附錄 E |
| D-8 | 保留代號 | **照預設**：`T-03` 休眠（有觸發條件、目前無來源設定 `credential` 標籤）、`T-07`／`T-08` 保留且任何輸入下都不得指派 | §6.6、附錄 F |
| V-1 | 審查發現：IOC 彙總卡的 `assessment.action` 與 `T-04`／`T-06` 矛盾 | **§6.7 加例外列**：處置代號為 `T-04` 或 `T-06` 時，建議行動為「建議納入日報」，不動優先序。並順帶修正 `twLevel`：改用「未與內文矛盾的國別」，使被判國別矛盾的項目不再顯示臺灣相關性「高」 | §6.7、附錄 E |
| V-2 | 審查發現：回放差異報告欄位不足 | **列出判定層全部輸出欄位**（`priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`、`transitionStatus`）加 KPI 差異；§13.11 預期差異同步補齊 | §6.13、§13.11 |
| V-3 | 審查發現：黃金檔涵蓋範圍小於 §6.13 的適用範圍 | **擴充黃金檔涵蓋判定層所有規則表**：新增 `assessment`、`kpiClassification`、`transition`、`confirmation`；每列附探針（`probe`），支援黃金檔驅動測試（`AC-C05`） | §6.13、附錄 E、§13.13 |

---

## 1. 目的、範圍與使用者

### 1.1 目的

為**臺灣的資安監控中心（SOC）**提供每日兩次的公開情資預警：自動蒐集公開來源、分級、評鑑可信度，並發布為公開的靜態儀表板（`TLP:CLEAR`）。**監控名單、KPI 群組與處置對映皆為組態**；預設資料集聚焦臺灣電子產業（電子五哥、半導體、電子製造）。規格不內建任何單一企業，也不含企業專屬分析（見 §0、§8.3）。

### 1.2 核心價值主張（所有設計取捨以此為準）

1. **不亂喊遭駭**：勒索集團的宣稱、媒體轉述的宣稱，在獨立確認前只是「未核實宣稱」，不是「公司遭駭事件」。
2. **P0 有稽核軌跡**：除「已知勒索利用的 KEV」外，任何升 P0 的路徑都必須有人工登錄的獨立證據。
3. **失敗不靜默**：來源失敗、長期無新資料、格式異常都必須可見，不得以綠燈掩蓋漏收。
4. **公開／非公開有硬邊界**：站台不得出現私有狀態、確認清單的非公開欄位、原始碼與任何非 `TLP:CLEAR` 內容；邊界以「發布前守門＋部署 artifact 只含 `docs/`」落實（§3.5、§10）。站台的方法論頁與卡片上的規則代號、Admiralty 理由是刻意的透明度，不屬機密。

### 1.3 使用者

| 角色 | 需求 |
|---|---|
| SOC 分析師（一般讀者） | 看今日 P0／P1、臺灣相關、OT、暗網宣稱、微軟專區，每則附可信度與處置建議 |
| CSIRT／CTI 分析師 | 登錄獨立確認、複查待驗證宣稱（2 小時）、審視判定依據 |
| 資安主管 | 看各監控群組的 KPI 走勢、先制簡報（選用） |
| 系統維運者 | 看來源健康、收集失敗與資料品質告警、規則漂移告警 |

### 1.4 非目標

- 不做企業內部資產管理（CMDB／ASM）；沒有資產證據時，不得宣稱企業已有或逾期的資產。
- 不自動做法律通報決定（CRA、NIS2 僅提供時鐘與提示）。
- 不提供使用者帳號、個人化設定或後端 API；站台為純靜態。
- 不爬取需登入、付費或違反服務條款的來源。
- 不對 JavaScript 動態渲染且無 API 的頁面做變通（例如 `msrc.microsoft.com`、`my.f5.com`）。
- **不含**企業專屬日報（AI 排程產出、`TLP:AMBER`）、機械查核與 P1 排序規則版本機制（原「實驗 II」）。
- **不含**先制預警引擎（原 PCS）：TU×ER×BI 三軸、S0–S3 訊號階段、CRA／NIS2 法定時鐘、企業脈絡（CPE／SBOM）、追蹤列生命週期。
- **不含** OSV／GHSA 供應鏈查詢（依賴企業 SBOM 脈絡）、Shadowserver、X 帳號監控（原本即未實作）。
- **不含**每月人工評鑑（分層抽樣、人工標註、精確率與召回率估算）；品質把關改靠回放驗收（§13.11）與固定資料測試（決議 D-4）。

---

## 2. 名詞定義【A】

| 名詞 | 定義 |
|---|---|
| 情資項目（item） | 一輪收集後儀表板上的一筆資料（一張卡），可能是漏洞、通告、新聞或宣稱 |
| 來源（source） | 提供項目的單一管道，以 `sourceKey` 識別；同一平台不同管道算不同來源（如 TWCERT/CC 的 `twcert` 與 `twcert_news`） |
| 來源層級（tier） | T1 官方權威、T2 廠商通告、T3 暴露面／掃描、T4 OT 專屬、T5 勒索／外洩、T6 新聞／研究、T7 社群／未驗證 |
| 關鍵來源 | `cisa_kev`、`twcert`、`ransomware_live`、`ransomlook`、`nvd`、`epss`；其錯誤或長期無新資料即構成資料品質問題 |
| 監控名單（watchlist） | 本系統關注的臺灣企業清單（電子五哥＋18 家半導體＋18 家電子製造），含別名、網域、簡稱 |
| 宣稱（claim） | 勒索集團聲稱某受害者遭其入侵的主張，尚未獨立確認 |
| leak-site 宣稱 | 集團在外洩網站貼出、經勒索聚合器觀測到的宣稱 |
| 媒體轉述宣稱 | 新聞報導集團宣稱的內容，且標題無受害者證實措辭 |
| 雙聚合器交叉 | 同一宣稱同時出現在 Ransomware.live 與 RansomLook；**只證明貼文存在，不構成獨立確認**（同溯源） |
| 獨立確認 | 與集團貼文**非同溯源**的證據：受害者官方聲明、主管／執法機關公告、非同溯源的獨立採訪報導 |
| 確認清單 | 分析師登錄獨立確認的檔案（`collector/confirmed_incidents.json`），是宣稱升 P0 的唯一路徑 |
| 受害歸屬 | 判定項目的受害公司：只歸給標題本身點名的公司（或標題以產業別描述受害者時，摘要點名的公司） |
| 遭害事件（incident） | 項目所述的具名對象遭勒索、外洩或入侵，而非僅被提及 |
| 全球優先序（Global 優先序） | P0–P3；表示全球情資嚴重度，**不表示本企業存在或暴露該資產** |
| 規則（rule） | 單條判定條件，以 `R-` 代號識別 |
| Admiralty 評鑑 | 來源可靠度（A–F）× 資訊可信度（1–6），依北約 AJP-2.1／STANAG 2511 |
| 信心分級 | 由資訊可信度導出：已證實（`confirmed`）、可能（`credible`）、未核實（`unverified`） |
| 升降級 | 相較上一輪的 `ESCALATED`／`DE-ESCALATED`／`ONGOING`，另有 `NEW` |
| 封存（archive） | 各月份累積的項目紀錄，每輪以現行規則重判 |
| 歷史（history） | 30 日 KPI 走勢資料，記錄遭害事件與受害公司；與封存不同 |
| TLP | 資訊共享分級（Traffic Light Protocol）；公開站台只能是 `CLEAR` |
| 發布樹 | 通過公開守門、將被部署成站台的 `docs/` 完整樹；發布的最小單位，也是日後拆庫的接縫（§3.5） |
| KPI 群組 | 監控名單中的一個分組（如電子五哥），每組對應一項 KPI；由組態定義，不寫死（§5.8） |

---

## 3. 系統脈絡與架構【A／B／C】

### 3.1 元件

```
【單一儲存庫（公開）】
  排程器（GitHub Actions，臺北 08:23 / 19:23）
   └ 收集器 ── 判定層（純函式）── 發布層
        ├ 先制簡報（M5）
        └ 輸出 → docs/data/*.json、state/*（提交到本庫）
  輸入：確認清單、來源帳（人工欄位）、監控名單
  公開守門（全套檢查）──→ 發布器（現行實作：Pages artifact，只含 docs/）
                              │
                              ▼
                     GitHub Pages ──→ 公開靜態站台
看門狗與告警：同在本庫，以公開站台的 generatedAt 量測「產出」而非「流程」
人工 ──→ 本庫（監控名單、確認清單、規則與程式）
```

### 3.2 模組責任

| 模組 | 責任 | 備註 |
|---|---|---|
| 收集層 | 每個來源一個收集函式：抓取 → 標準化為項目 → 回報健康狀態 | 失敗隔離，見 §4.1 |
| 判定層 | 純函式：輸入（項目＋判定脈絡），輸出（標籤、Admiralty、優先序、處置、評估） | 不得有 I/O、不得讀時鐘（時間由脈絡傳入） |
| 狀態層 | 封存、歷史、上一輪、KEV 勒索旗標快照、確認清單、來源帳（source ledger）、診斷檔 | 皆為本庫內的 JSON 檔（庫內公開、不上站台） |
| 發布層 | 寫出公開 JSON、通過公開守門（§10.1）、提交與部署 | |
| 呈現層 | 只讀公開 JSON 的靜態前端 | |

**判定脈絡（RunContext）**必須在「所有來源收集與健康狀態皆已完成」之後、第一次判定之前建立，內含：本輪時間、監控名單（單一份）、確認清單與撤回清單、id 別名表、來源健康狀態、來源帳。同一輪只能有一份監控名單，收集器預先過濾與判定必須共用同一物件。

### 3.3 技術約束（已決議，見 §0）

- 後端：Python 3.12，**僅標準函式庫、零第三方相依**（決議 4）。必須自寫並以單元測試與惡意輸入測試鎖住的元件：HTTP 抓取（逾時、重試與退避、大小上限、同源認證重新導向、瀏覽器標頭與子程序備援）、feed 解析（RSS／Atom／RDF、非法字元修復、DTD 拒絕、正規式備援）、日期解析（RFC 2822、ISO 8601、時區縮寫、AM／PM、無時區來源的指定時區）、HTML 轉文字、整輪與逐來源的時間預算。
- 不使用 `requirements.txt`、`pyproject.toml` 等相依宣告；Dependabot 只管 GitHub Actions 版本。測試用 `unittest`；前端測試只用 Node 內建模組。
- 前端：原生 HTML／CSS／JS，無框架、無建置步驟；Node 22 僅用於語法檢查與繪製煙霧測試。會跑前端測試的工作流程（PR 驗證、收集、部署）都以 `actions/setup-node` 固定 Node 22,不用執行機內建的版本。
- 儲存：本庫內的 JSON 檔（§3.5）。
- 託管：GitHub Actions（排程、驗證、發布）與 GitHub Pages（站台，來源為 GitHub Actions 的 artifact），都在同一個儲存庫。（M0 當時驗證過「私有庫能發布公開的 Pages」；儲存庫公開後這個前提不再需要。）

### 3.4 排程

| 項目 | 值 |
|---|---|
| 收集排程 | cron `23 0 * * *` 與 `23 11 * * *`（UTC）＝ 臺北 08:23、19:23（避開整點） |
| 實際延遲 | 觸發延遲不受保證（晨間中位約 46 分、夜間約 8 分，偶達 1–2 小時以上）；儀表板一律以資料內 `generatedAt` 為準，不得以排程時間顯示「最後更新」 |
| 單輪時限 | 整輪 9 分鐘（`RUN_BUDGET_SEC = 540`）；每個來源另有各自的時間預算（明列者照表；關鍵來源預設 120 秒；其餘非關鍵來源——新聞、研究、鏡像類——30 秒,M4 第 01 張：它們正常不到 1 秒,五個同時卡到底不得吃光整輪；因為一次抓取最多用剩餘預算的一半,30 秒實際上是主網址最多 15 秒、第二個網址最多 7.5 秒,主網址超過 15 秒才回應時該來源這一輪記為失敗）；抓取用掉整輪預算的一半以上時,`run-status` 留一則 `fetch-slow` 警示（從這一輪開始到抓取結束用了幾秒、最慢的三個來源；它不觸發告警單）；**由抓取底層強制**：每次連線嘗試前檢查剩餘時間，單次逾時不超過剩餘（最短 5 秒），用完即停止重試（原因：抓取的時間額度用盡），不影響其他來源；一次抓取最多用掉來源剩餘預算的一半，主網址不回應時備援網址仍有時間。這是嘗試之間的檢查，不是牆上時鐘的硬上限：慢慢滴資料或一連串重新導向的單次嘗試仍可超過。整輪超過即截止並標示降級 |
| 作業逾時 | 收集 job 40 分鐘；提交 job 45 分鐘；收集流程的告警 job 5 分鐘；部署 job 10 分鐘；部署後驗證（`verify`）15 分鐘；部署流程的告警與存活回報 job 各 5 分鐘；看門狗兩個 job 各 5 分鐘；PR 驗證（`test`）10 分鐘。（臨時的 `probe-ioc-samples.yml` 已刪除：公開庫的 artifact 任何登入者都能下載，帳號專屬的回應不得上傳；M4 第 10 張的樣本改由擁有者在本機取得，M4 第 39 張） |
| 併發 | 同一群組僅保留一個等待中的執行（`cancel-in-progress: false`）；被取代的執行不得開失敗單 |
| 寫入 `main` | **不得直推**：推到 `intel/collect-<run>-<attempt>` 分支 → 開拉取請求（PR）→ 等該 PR 的驗證 → 通過後 squash 合併；合併須以 `--match-head-commit` 綁定已驗證的提交；最多重試 3 次（每次重定基底並重新驗證）。驗證被同一個 PR 較新的事件取消（例如有人改了說明內文，`edited` 觸發新一輪）不算失敗：改等同一個提交較新的那輪驗證，最多跟 2 輪；跟不到或跟滿仍被取消即停，PR 保留、告警寫明是「被取消」而不是「驗證失敗」 |
| 發布 | 見 §7.4：資料 PR 合併後，提交 job 以 `workflow_dispatch` 觸發發布工作流程；公開守門通過後，由發布器把 `docs/` 發布樹部署到 Pages；發布失敗不影響資料提交 |

### 3.5 單一儲存庫（公開）與日後拆庫的接縫【C】

**決議**：用**單一儲存庫**（程式、規則、狀態、確認清單、所有工作流程），由工作流程以 GitHub 的 Pages artifact 方式部署站台。

**儲存庫是公開的**（擁有者 2026-12-29 裁示，M4 第 39 張；2026-12-20 之前是私有庫，原決議「公開面只有 Pages 站台」自此不成立）。公開面因此有兩層，要求不同：

| 層 | 內容 | 要求 |
|---|---|---|
| **站台**（`docs/`） | 儀表板與資料檔 | 只發布通過公開守門的樹（§10.1）；暗網項目的個資與受害者名稱已遮蔽（§10.3） |
| **庫內**（其餘全部） | 程式、規則、測試、工作流程、`state/`、`confirmations/`、票與報告、全部 git 歷史、議題與 PR、Actions 日誌與 artifact | 任何人可讀。**不得放入任何非公開資訊**：機密只放 Secrets；確認清單的 `note`、`retracted_reason`、來源帳的 `manual_basis` 只寫可公開的依據；告警單、日誌與 artifact 不得含機密或帳號專屬的回應 |

下文的「私有目錄」「私有內容」沿用原名，指 `docs/` 以外、**不上站台**的檔案（`confirmations/`、`state/`）：它們在庫內公開，但站台不顯示；公開守門的檢查 4（§10.1）照舊，保證站台與庫內這一層的分界不被程式意外打破。

**規則**

- **R-1 artifact 只含發布樹**：部署的 artifact 只能是通過公開守門的 `docs/`；部署 job 不得打包儲存庫根目錄、`collector/`、`tests/`、`state/`、`confirmations/`。
  - 不放 `.nojekyll`：Pages 來源為 GitHub Actions，不跑 Jekyll；`actions/upload-pages-artifact` 預設（`include-hidden-files: false`）排除所有點開頭的檔案，**不得**開啟該選項，部署包才恰等於守門通過的樹（INV-51）。日後若改成推送到公開庫的發布器，`.nojekyll` 由發布器負責。
- **R-2 發布器介面**：發布層對外只暴露一個動作——「把守門通過的發布樹交給發布器」。現行實作 `pages-artifact`。判定層與收集層不得知道發布方式。
- **R-3 發布失敗不影響資料**：資料提交與部署解耦。部署失敗時，下一輪部署完整樹（冪等）；站台落後由看門狗以公開站台的 `generatedAt` 偵測（INV-54）。
- **R-4 回復**：重新部署 `main` 上最近一次通過守門的提交即可覆蓋站台（暴露窗口＝兩次部署之間）。
- **R-5 公開不可逆**：已部署的內容可能被快取、截圖或被第三方封存，一律視為已公開（INV-44）。
- **R-6 刻意透明**：前端原始碼本身就是站台資產，無法保密；站台上的方法論頁、`priorityRule`、`admiraltyBasis` 揭露判定概要。**不上站台**的是：收集器與判定層的實作、確認流程的細節與清單、來源帳（含它的數值與分析師填的依據：`admiraltyBasis` 的理由不帶這兩者，§6.4.1）、測試與工作流程——儲存庫公開後這些在庫內可讀，站台仍不顯示。

**日後拆庫的接縫（今日不實作）**

儲存庫公開後，接縫的方向反過來：若日後有**不能公開的人工輸入**（例如確認清單要記非公開的查證依據），把 `confirmations/` 與來源帳人工檔移到另一個私有庫，收集時以唯讀憑證取回；判定層與發布層不動。這會引入 N-2 原本避免的跨庫憑證，動手前須另行決議。

以下是原本「私有庫 → 公開發布庫」的接縫，保留作為紀錄（儲存庫若改回私有時適用）：新增一個發布器實作 `push-public-repo`，不動收集層與判定層：

1. 建立公開庫：只含發布樹、Actions 停用、無機密、Pages 來源為分支；唯一寫入者是**限單一儲存庫的 SSH 部署金鑰**（含寫入權），存於私有庫的 Environment `publish`。
2. 每次發布以**單一提交強制覆蓋**整個樹，不累積歷史。
3. 守門新增**檢查 5：發布後核對**（公開庫檔案清單與雜湊等於守門通過的樹，且只有一個提交）；失敗則以最近良好樹重新發布並開單。
4. `ruleset-drift` 新增公開庫檢查（Actions 仍停用、無機密、Pages 設定、最近提交者）。
5. 不變式 INV-49、INV-51、INV-43 依該形態擴充。
6. 代價：多一把有寫入權的金鑰、一條發布流程，且已發布的內容無法收回。

---

## 4. 來源契約【A】

### 4.1 通用契約（每個來源都必須遵守）

**S-1 輸入輸出**：每個來源實作 `collect_<key>(…) -> list[Item]`，並呼叫 `record_health(key, tier, name_zh, name_en, status, items, ms, error, http, raw)` 恰好一次。

**S-2 失敗隔離**：任何來源的例外只能讓該來源 `status = error`，不得中止整輪。以 `guarded()` 之類的包裝統一處理。

**S-3 狀態四值**：

| `status` | 意義 |
|---|---|
| `ok` | 本輪成功取得且可解析 |
| `error` | 主網址與備援皆失敗 |
| `unconfigured` | 缺金鑰、缺組態或尚未實作 |
| `derived` | 由其他來源衍生（如 `community`） |

**S-4 靜默漏收防線**（以下任一情形，視為「該網址失敗」並改用備援；備援也失敗才記 `error`）：
- 回應是 HTML 頁面而非預期的 feed／JSON（含 CAPTCHA 頁）。
- feed 缺少合法根元素（`rss`／`rdf`／`feed`），或 JSON 結構不符。
- 結構化來源回了資料列，卻沒有任何一列的日期可解析（`require_parseable_dates`）。
- 含 DTD／ENTITY 宣告的 XML（防 XXE，一律拒絕）。
- 回應超過 10 MB（`MAX_RESPONSE_BYTES`）。
- feed 非空但無任何同時具標題及連結或識別碼的項目時，換備援。EPSS 每批非空回應若沒有任何有效分數對應本批 CVE，該批視為失敗並沿用可用的前次分數，全部失敗則標記來源錯誤。
- feed 來源的**備援**網址回空的 feed（0 則；看 feed 本身的則數，不看視窗內的筆數）。主網址回空的 feed 不算失敗（M4 第 23 張；AC-S01）。

備援使用情形必須在備註欄註明原因（改用備援、覆蓋率偏低、部分查詢失敗、格式異常…）。

**S-5 先過濾、後截斷**：所有來源必須依日期排序、套用視窗與非情資過濾**之後**才套用數量上限；健康表 `raw` 記截斷前筆數，超出顯示上限另記 `truncated`。

M4-36：對具有既定備援的新聞、TWCERT 與 PSIRT RSS，主 feed 合法回空且輪初已逾 S-10 時，按順序查詢既有備援，沿用同一時間預算與解析器。先查主站，主站保留有效項目時退出。私有診斷檔沿用 team82Fallback，其他啟用來源列在 rssFallbacks。主站有資料但過濾後為空不觸發補查。

**S-6 無日期項目**：無法解析日期的項目，每輪不得被蓋上「當下時間」而無限停留在時間窗內；應以先前已知日期回填（`dateInferred`），並以最早已知日期為準。

M4-37：新聞 RSS 先排除超出日期容差的未來稿、依 S-6 已知日期超出來源視窗的無日期舊稿，再按原有連結或 guid 去重後截斷。鏡像來源進度依發布者、標題和可信日期比對，卡片 id 沿用現有規則。

**S-7 認證**：
- 金鑰只經環境變數傳入，不得出現在日誌、命令列或 URL 紀錄。
- 帶認證的請求遇跨來源重新導向時，**不得**轉送認證標頭（`SameOriginAuthRedirect`）。
- 缺金鑰的來源記 `unconfigured` 並說明如何取得，不得影響其他來源。

**S-8 HTTP 行為**：預設逾時 30 秒；需要時以瀏覽器標頭重試（部分 CDN 會擋預設 User-Agent）；可用外部子程序作最後備援。

**S-9 時區**：所有時間以帶時區的 ISO 8601 儲存，顯示一律轉臺北時區（UTC+8，無夏令時間）。無時區的時間戳須依來源實況解讀（RansomLook 以盧森堡時間，並處理歐洲夏令時間）。

**S-10 新鮮度（stale）門檻**：計算從最後收到有變化的有效內容（`sourceLastKept`，健康列 `lastData`）或從未保留時首次觀察（`sourceFirstSeen`）起算的完整天數。狀態 ok 且嚴格超過門檻才設 `staleDays`。原始零筆、過濾後零筆及同內容重播都不推進時鐘。未設定來源不累計，衍生來源不告警，EPSS 沒有 CVE 可查時略過檢查。

- 以每個來源在合併前的有效內容比對，忽略順序、重複、推定日期及彙總卡的每日 id 和日期。NVD 採重大漏洞編號、分數及發布時間，EPSS 優先採來源最新評分日期，沒有日期時用本次取得的 CVE 與分數。首次收到非空內容建立基準。
- `status` 保留收集結果。逾期不計入 `sourcesOk`，以 `source-stale:` 警示列出來源、天數與本輪證據。非關鍵來源逾期後收集仍失敗時保留警示。回應 HTTP 2xx 但最終處理失敗時用 `source-invalid:` 或逾期警示。成功改用備援時仍照正常流程。
- **經相關性過濾的新聞來源（M4 第 40 張）**：這一類的保留內容本來就少，「幾天沒有新的相關新聞」不等於來源停了。附錄 E `params.sourceQuietDaysByCategory` 列出的類別（目前只有這一類，30 天），且來源有回報原始指紋時，另記「原始 feed 上次有變化」的時鐘（私有，`state/source-diagnostics.json` 的 `sourceRaw`）：原始指紋是本輪 feed 全部項目識別碼（連結或 guid）的集合，在視窗與濾網之前取，不看順序、重複、標題與日期；本輪用的是 Google News 鏡像備援時，包裝網址每輪輪換，改用出處與標題；空 feed 不算有變化。判定依序為：(1) 原始內容嚴格超過類別門檻（5 天）沒有變化 → 設 `staleDays`，警示「原始內容已 N 天沒有變化」（來源停了）；(2) 否則，嚴格超過 30 天沒有新的保留內容（含同一則重播）→ 設 `staleDays`，警示「已 N 天沒有新的保留內容」（濾網可能壞了）；(3) 否則，超過 5 天沒有新的保留內容 → 不設 `staleDays`、照常計入 `sourcesOk`，只在健康列備註寫出天數。收集失敗的輪不推進原始時鐘，「逾期後仍失敗」改看原始時鐘。沒有原始時鐘（第一輪、診斷檔遺失或格式不對）時以本輪建立基準，不動 `sourceLastKept`。兩種警示都以 `source-stale:` 開頭。
- 來源頁與總覽分列資料逾期，OT 自動收集標記排除逾期來源。新鮮度異常供調查，不能單憑這個訊號認定供應商停服或調降情資評級。

| 類別 | 門檻（天） |
|---|---|
| `cisa_kev`、`ransomware_live`、`ransomlook`、`epss` | 1 |
| `nvd` | 2 |
| 經相關性過濾的新聞來源 | 5（看原始 feed；原始在變時，沒有新的保留內容要 30 天才算，見下，M4 第 40 張） |
| 只靠 Google News 鏡像的研究類來源 | 14 |
| `psirt_fortinet` | 40 |
| 其餘 | 30 |

**S-11 關鍵來源**：`cisa_kev`、`twcert`、`ransomware_live`、`ransomlook`、`nvd`、`epss`。其 `error`（`criticalErrors`）或「正常但逾 stale 門檻」（`criticalStale`）必須進入 `run-status.json` 並觸發資料品質告警。

### 4.2 來源清單

欄位：`key`｜層級｜取得方式｜視窗／上限｜Admiralty 來源可靠度｜備註。

> 「視窗／上限」之 RSS 類數值取自實作中的來源表尾端兩欄（上限筆數／視窗天數），用途為推定，現行數值以 `rules_table.PARAMS` 與 `collector/news_rss.py` 的 `SOURCES` 為準。

#### T1 官方權威

| `key` | 取得方式 | 視窗／上限 | 可靠度 | 備註 |
|---|---|---|---|---|
| `cisa_kev` | CISA 官方 JSON；備援為 GitHub 鏡像 `cisagov/kev-data` | 近 60 天收錄（`KEV_WINDOW_DAYS`） | A | 欄位含 `cveID`、`vendorProject`、`product`、`dateAdded`、`dueDate`、`knownRansomwareCampaignUse`、`requiredAction`；`Unknown` ≠「未被勒索使用」 |
| `twcert` | TWCERT/CC 漏洞公告（TVN）RSS＋逐頁解析 | 7 天、上限 20 筆；預算 120 秒 | A | 解析 `TVN ID`、`CVE ID`、`CVSS`（含向量）、影響產品、解決方法、公開日期；**依定義涉臺**。`cve` 取第一個、`cvss` 取最高分、`assets` 為影響產品，其餘寫入摘要（TVN ID｜CVE｜CVSS 與向量｜問題描述｜解決方法）；feed 無日期時以公開日期（臺北時間）為項目日期；單篇公告頁失敗或超過預算時沿用 feed 欄位並記降級備註 |
| `nvd` | NVD REST API（`services.nvd.nist.gov/rest/json/cves/2.0`,查近 **3 天**發布者,`params.nvdWindowDays`；時間用 UTC；沒有第二個端點）,依 `totalResults` 分頁 | 單頁 2000，首頁外最多再 4 頁（由新到舊）；無金鑰間隔 6 秒、有金鑰 0.6 秒；單頁逾時 60 秒；來源時間預算 150 秒（`source_contract.SOURCE_BUDGET_SEC`；高於關鍵來源預設的 120 秒，容得下分頁與間隔） | A | 只看 CVSS ≥ `params.cvssCritical`（v4.0／v3.1／v3.0 各評分的最高值,不分 NVD 或通報單位自評；被駁回者不計）。**個別列出**命中邊界設備／OT 關鍵字或監控名單公司者,由新到舊最多 10 筆（`params.nvdCap`）；另出**每日一張彙總卡**（標籤 `vuln`、`summary`,id 含臺北日期）交代重大漏洞總數（M4 第 05 張,擁有者裁示兩項都照舊系統）。缺頁（頁數上限、時間預算、單頁失敗；或首頁已滿卻讀不到總筆數）保住已取得者並備註「覆蓋率偏低」（結論寫在備註最前面,不被逐頁的錯誤訊息擠掉）；首頁失敗、結構不符、回報有資料而首頁是空的、無 CVE 編號或無可讀日期 → 來源失敗。個別列出與判定用同一段文字（說明的前 400 字）。金鑰放 `apiKey` 標頭,不進網址、日誌與輸出。金鑰經收集步驟的白名單取得（§4.3,M4 第 20 張）；擁有者未設 `NVD_API_KEY` 時以無金鑰模式執行 |
| `euvd` | ENISA 歐盟漏洞資料庫 search 端點（`…/api/search?exploited=true`,**不帶日期參數**；備援：舊端點 `…/api/exploitedvulnerabilities`,只回最新數筆,使用時標降級） | **21 天,看「遭利用日期」**（`exploitedSince`；`params.euvdWindowDays`；M4 第 07 張,擁有者裁示——原規格與舊系統看發布日,會漏掉早就發布、最近才被確認遭利用的漏洞）；每頁 100、固定讀最新更新的 3 頁（端點依更新日由新到舊排；「列為遭利用」不一定會動到更新日,所以不提早停。已知限制：排在第 300 筆之後、更新日沒動卻新近被列為遭利用者看不到）；預算 120 秒 | A | 「已遭利用」標籤 → `exploited`（判定為 P1 `R-EXPLOITED-AUTH`）。遭利用日期沒給的紀錄以發布日判斷；有給但讀不懂或在未來者略過並備註；項目日期為遭利用日期。帶 `cve`（別名中的第一個）、`cvss`、`assets`（廠商與產品,最多 3 個）；id 沿用舊系統。缺頁（第二頁以後失敗、時間預算）或讀滿 3 頁仍未涵蓋整個視窗 → 保住已取得者並備註「覆蓋率偏低」；search 與備援都失敗、或備援回空清單 → 來源失敗；有資料卻無任何可讀日期 → 來源失敗；個別紀錄日期讀不到或編號不是 `EUVD-年-數字` → 略過並備註。不逐筆查單筆端點（search 已帶產品） |
| `cert_jpcert` | RSS（`jpcert.rdf`；英文版 feed 已 404,M4 第 08 張拿掉） | 8 筆／14 天 | A | **不收「Weekly Report: …」**（M4 第 08 張,擁有者裁示：一週十幾則在同一頁的不同錨點,去重的網址鍵忽略錨點會併成一張,並佔滿上限、擠掉警示）；健康表備註濾掉幾則。不過相關性濾網 |
| `cert_certeu` | RSS（`publications/security-advisories-rss`；原列的第二個網址 `rss.xml` 已 404,M4 第 08 張拿掉） | 8 筆／14 天 | A | 不過相關性濾網 |
| `cert_enisa` | Google News 鏡像（`site:enisa.europa.eu`；官方已無 feed） | 8 筆／30 天 | A | 套研究類的行銷頁過濾：FAQ、條款等靜態頁與「EUVD-… - EUVD」之類的資料庫頁不收（實測視窗內九成以上是後者）,健康表備註濾掉幾則；鏡像項目的共同處理見 T6 表「Google News 鏡像來源」列 |
| `cert_nukib` | `nukib.gov.cz/rss.xml`，備援 Google News（捷克語系） | 8 筆／30 天 | A | 內容為捷克文的機關新聞；不過相關性濾網 |

#### T2 廠商通告

| `key` | 取得方式 | 上限 | 可靠度 | 備註 |
|---|---|---|---|---|
| `psirt_msrc` | Microsoft 安全更新資料（RSS `api.msrc.microsoft.com/update-guide/rss`；約 3 MB、近 90 天 5,000 多則；沒有第二個網址） | **7 天**（`params.psirtWindowDays`）；大量發布時（Patch Tuesday）個別列出重點 15 筆（`params.psirtCap`）＋ 1 張彙總卡 | B | 重點排序依影響類型：RCE > 權限提升 > 安全功能繞過 > 資訊洩漏／偽冒／竄改 > 阻斷服務,同類型內命中邊界設備關鍵字者在前、較新者在前。feed 沒有 CVSS。**不列**：資訊性修訂（說明含 informational update／change only）；**非微軟產品的 CVE**（M4 第 04 張：說明以「This CVE was assigned by Chrome」開頭,或說明只有「Information published.」——Chromium、Linux 核心、第三方元件）；兩者在健康表備註筆數。非微軟的判定以連結為單位（該連結在 feed 裡任何一則符合,整個 CVE 不列）。同一連結在視窗內多則只留一則（最新、未被濾掉的那一則）。個別項目的日期讀不到或在未來 → 略過並備註。**彙總卡**（標籤 `vuln`、`summary`）：標題含總數,摘要含影響類型分布；**同一批只有一張**——id 與日期以「單日就超過上限的最新一天」為準,沒有這樣的一天才用筆數最多的一天（同數取較新；日以 UTC 分；舊系統 id 含當天日期,每天多一筆）。大批滑出視窗後剩下的若仍超過上限,會換成另一張。項目 id 與固定標籤 `vuln` 沿用舊系統；`cve` 取標題與說明裡的第一個編號 |
| `psirt_fortinet` | Fortinet PSIRT（RSS `filestore.fortinet.com/fortiguard/rss/ir.xml`；備援為 feed 自己宣告的 `fortiguard.fortinet.com/rss/ir.xml`） | 7 天、個別列出 15 筆（同上）；超過時另出 1 張彙總卡（摘要為 CVSS 嚴重度分布） | B | 「僅資訊性修訂」的更新須濾除。**取 CVSS**（M4 第 04 張：說明欄的「CVSSv3 Score」；舊系統不取）：超過上限時依分數由高到低選取（同分時邊界設備關鍵字、較新者在前；讀不到分數者排最後並備註筆數）；CVSS ≥ 9 且命中邊界設備關鍵字者落在 `R-CVSS-EDGE`（P2）。**標題附通告編號**（`… (FG-IR-26-247)`；不同通告常用同一個標題,不區分會被 §6.10 的同標題規則併掉；id 仍用原標題計算）。說明或標題寫出 CVE 編號時帶 `cve`。修訂只在說明尾端註記、發布日期不變 |

#### T3 暴露面／掃描／富化

| `key` | 取得方式 | 可靠度 | 備註 |
|---|---|---|---|
| `epss` | FIRST EPSS API（`api.first.org/data/v1/epss`）；對**本輪收集到的所有帶 CVE 的項目**查詢（不僅 KEV；CVE 去重後每 100 個一批,批間等 1 秒） | B | 項目須帶 `epss`（0～1,四位小數）與 `epssMeta{scoreDate, modelVersion, source}`；FIRST API 回應不含模型版本,`modelVersion` 一律照實標示「未取得」（M4 第 06 張；原實作以組態常數維護,會過期）。只查格式正確的 CVE 編號（不合者不查並備註）。FIRST 有回應但沒有該 CVE 時 `epss` 留空（不是 0）、照常判定；**本輪沒查成的 CVE（整體失敗、該批失敗、該批沒輪到）沿用上一輪同一 CVE 的分數**（`scoreDate` 為舊日期）,判定才不會隨查詢成敗擺盪。覆蓋率低於 `params.epssMinCoverage`（0.5）視為降級（狀態仍為 ok,健康表與 run-status 備註）；單批失敗不作廢其他批,全部失敗或回應列全數無法解讀 → 來源失敗。須在判定前完成；健康表原始筆數＝查詢的 CVE 數、項目數＝取得分數的 CVE 數。§6.11 延續進來的舊項目沿用它們當時的分數,不重查 |
| `threatfox` | abuse.ch ThreatFox，金鑰 `ABUSECH_AUTH_KEY`；每日產生**一張彙總卡**（標籤 `ioc`、`summary`，id 以日期固定），不逐筆列 IOC | B | 缺金鑰 → `unconfigured`；資訊可信度固定 3，僅供偵測比對。彙總卡須帶 `iocStats{total, byType, c2HighConfidence}`：`c2HighConfidence` ＝ `threat_type = botnet_cc` 且 `confidence_level ≥ 75`（`IOC_HIGH_CONFIDENCE = 75`）的 IOC 筆數。（`cc_skimming` 等其他類型不計）。欄位已對照 ThreatFox 官方 API 文件（2026-11-01）：`confidence_level` 為 0–100 整數、文件未定義各等級意義，門檻 75 為本專案決議；`get_iocs` 的 `days` 上限為 7，收集器使用 1；每次請求需 `Auth-Key` 標頭 |
| `otx` | AlienVault OTX pulses，金鑰 `OTX_API_KEY` | B | 同上 |
| `greynoise` | CVE 端點，金鑰 `GREYNOISE_API_KEY` | — | **富化未實作**（M4 第 11 張）：擁有者 2026-11-29 決定不訂付費方案，社群方案沒有 CVE 端點；留到有付費方案時另開票。本來源只回報組態狀態、不產生項目：沒有金鑰 → `unconfigured` 並說明原因，不發請求；有金鑰時只打一次金絲雀查詢 `CVE-2024-3400`（GreyNoise 一定有紀錄，404 代表方案不含 CVE 端點）——401 記 `error` 並提示更新金鑰；402／403／404（社群方案）與 200（富化未實作）記 `unconfigured`；其他失敗記 `error` |

#### T4 OT／ICS

| `key` | 取得方式 | 上限／視窗 | 可靠度 | 備註 |
|---|---|---|---|---|
| `cisa_ics` | CISA CSAF（`cisagov/CSAF` 的 `csaf_files/OT/white/`；先讀 `changes.csv`,再逐份抓通告 JSON）。**不做備援 feed**（M4 第 03 張：cisa.gov 對 runner 回 403、Google News 鏡像只有標題；抓不到就記為該來源失敗） | **7 天**、上限 40（`params.cisaIcsWindowDays`、`cisaIcsCap`；舊系統 14 天,發布集中的週會截斷）；預算 120 秒 | A | 通告頁為正規網址：`…/ics-advisories/icsa-yy-ddd-nn`,醫療器材為 `…/ics-medical-advisories/icsma-…`；id 沿用舊系統（ICSMA 因網址區段不同而與舊系統不同）。取 `cve`（第一個）、`cvss`（最高分）、`assets`（廠商與產品）,全部 CVE 寫在摘要開頭（舊系統只取標題與摘要）。**標題附通告編號**（`… (ICSA-26-328-03)`；CISA 會同日發出標題相同的不同通告,不區分會被 §6.10 的同標題規則併掉）。帶了 CVSS 與產品後,命中邊界設備關鍵字且 CVSS ≥ 9 者落在 `R-CVSS-EDGE`（同為 P2）,產品含 Microsoft 產品名者多 `msft` 標籤。`changes.csv` 一列通告都認不出來即失敗；個別通告失敗只略過那一則,全部失敗、或清單取得後預算即用盡（一則都沒讀到）才算來源失敗。**撤銷**：`tracking.status` 仍是 `final`,實際以摘要裡「通告被撤銷」的句型（advisory is revoked／has been withdrawn）或最新修訂說明的「Revoked advisory」判定（2026-09 的 ICSA-26-209-02：CVE 遭駁回）；內文提到被撤銷的憑證、撤下的產品不算。被撤銷的通告不列出、備註記編號。**只有格式修訂的不算新**（擁有者 2026-11-29 裁示）：最新修訂說明以「Revision -」開頭時,改以前一筆實質修訂的日期判斷視窗——不在視窗內就不列、備註記編號（2026-11-18 有 24 則舊通告因編碼修正被整批重發）；在視窗內的照常列出,日期用實質修訂的 |
| `research_dragos` | Google News 鏡像（`site:dragos.com inurl:blog`） | 10 筆／14 天 | B | 官方無可用 feed；固定標籤 `ot`；鏡像項目的共同處理見 T6 表「Google News 鏡像來源」列 |
| `research_nozomi` | Google News 鏡像（`site:nozominetworks.com/blog`） | 8／30 | B | 同上 |
| `research_team82` | Google News 鏡像（`site:claroty.com/team82`；備援：關鍵字 `"team82" claroty`） | 10／30 | B | 同上。主查詢失敗時用關鍵字備援。短期回空照常記 0 筆（M4 第 09 張）。#293 例外為輪初已逾 S-10 門檻且主查詢回空或失敗，啟用持續備援。每輪先查主查詢，回空才補查，主查詢有保留項目即退出。兩者皆空保留逾期，補查失敗記 error。備援缺站名標為 Google News。第一種失敗、備援又回 0 則時記 `error`（S-4、M4 第 23 張；原本記 `ok` 0 筆） |
| `research_sansics` | Google News 鏡像（`site:sans.org` 加 `"ics" OR "operational technology"`） | 6／30 | B | 同 `research_dragos`；課程、活動、電子報由研究類的行銷頁過濾濾掉（實測視窗內約七成）,健康表備註濾掉幾則 |
| `ot_securityweek` | 官方分類 feed，備援 Google News | 8／14 | B | 固定標籤 `ot`；不過相關性濾網。官方 feed 對一般的請求回 403,要靠換瀏覽器標頭重試才取得到 |
| `ot_industrialcyber` | 官方 feed | 8／14 | **C**（二手） | 固定標籤 `ot`；不過相關性濾網 |
| `ot_darkreading` | 僅 Google News 鏡像（`site:darkreading.com/ics-ot-security`） | 8／14 | B | 同 `research_dragos` |

#### T5 勒索／外洩

| `key` | 取得方式 | 視窗 | 可靠度 | 備註 |
|---|---|---|---|---|
| `ransomware_live` | Ransomware.live API；最新清單只涵蓋約 4–5 天，另以 `countryvictims/TW` 補收臺灣受害者 | 14 天（`RANSOM_WINDOW_DAYS`） | **D** | 逐筆網址可得 |
| `ransomlook` | RansomLook API | 14 天 | **D** | **不提供逐筆貼文網址**，單源項目一律落在 `/recent`，去重時不得以此網址合併 |

兩者合起來的處理規則見 §7.3。

#### T6 新聞／研究

| `key` | 備註 |
|---|---|
| `news_bleeping`、`news_therecord`、`news_hackernews`、`news_securityweek`、`news_databreaches` | 專業資安媒體，可靠度 B；視窗 4 天（`NEWS_WINDOW_DAYS`），上限各 30 筆，`news_databreaches` 為 20 筆並固定帶 `leak` 標籤（上限在相關性與非情資過濾之後才套用，S-5） |
| `news_csn`、`news_reuters`、`ot_industrialcyber`、`twcert_news` | 二手轉載，可靠度 **C**；`news_csn`（30 筆／4 天,過相關性濾網）因原站對 runner 回 CAPTCHA，以 FeedBurner 鏡像為主。**`news_reuters` 不收**（M4 第 09 張,擁有者 2026-12-01 裁示：Google News 鏡像回的是 Reuters 的一般新聞,實測 100 則過相關性濾網後 0 則；可靠度表仍保留這個鍵） |
| Google News 鏡像來源（`cert_enisa`、`research_dragos`、`research_nozomi`、`research_sansics`、`research_team82`、`ot_darkreading`；M4 第 09 張） | 只靠鏡像的來源（網址全是 `news.google.com`；有官方 feed、鏡像只是備援者不算）。標題去掉結尾的「 - 站名」（站名取自該則的 `<source>`,標題以它結尾才去；項目的出處名稱也用它——Team82 備援回的別家媒體報導不掛 Claroty 的名字,但可靠度仍照來源鍵）；摘要清空（鏡像的摘要欄只是指回同一連結的 HTML）；**連結不還原**——項目網址與 id 用 Google News 的不透明網址（還原要逐則多一次請求）,所以跨來源的同一篇不會以網址併卡；Google 偶爾給同一篇兩個網址（舊封存約 3%）,同輪靠「同來源同標題 7 天」併成一張,分在不同輪出現時會多一張卡。一律不過相關性濾網、套研究類的行銷頁過濾。無資料天數 14 天（`sourceStaleDaysByCategory.mirror_research`）。**排在所有 RSS 來源的最後**：關鍵來源正常、整輪時間只剩保留給富化的部分時,被略過的只會是它們（關鍵來源也卡住時,排在更前面的非關鍵來源一樣會被略過）（§7.1 第 8 步） |
| `research_unit42`、`research_mandiant` | 研究機構，可靠度 B；10 筆／14 天（`params.newsSourceCaps`、`newsSourceWindowDays`）；不過相關性濾網,但套**研究類的行銷頁過濾**（課程、活動、白皮書、併購,以及去掉站名後不超過 4 個字又沒有威脅或研究字樣的產品頁；標題具威脅語意者不算）；`research_mandiant` 官方 feed 主機為 `cloudblog.withgoogle.com`，FeedBurner 為備援 |
| `twcert_news` | TWCERT/CC 資安新聞（轉載他人報導），**必須與 `twcert` 分列為兩個來源**，不因平台身分取得已證實地位；7 天、上限 20 筆，不抓逐頁內容。原站 `rss-104-1.xml` 對 runner 時而回 200 的錯誤頁（M4 第 16 張），以 Google News 鏡像 `site:twcert.org.tw/tw/cp-104 when:7d` 當**備援**（只收資安新聞的路徑；不用整個網站，否則會混進 TVN 公告）。鏡像查無結果時回空的 feed：原站又失敗的輪次記 `error`，不記成正常 0 筆（AC-S01；M4 第 23 張，2026-12-09 起連續三輪原本被記成 `ok` 0 筆）。鏡像項目的標題去掉結尾的站名、摘要留空；連結是不透明的 `news.google.com` 網址、**不還原**，所以 **id 與原站同一則不同**：主網址時好時壞時，同一則文章可能在封存與歷史裡出現兩次，主網址恢復時原站那一則會被當成新出現；以 id 比對的確認清單（`match.id`）與歷史事件也一樣對不上原站那一則（擁有者 2026-12-03 接受：每週一兩則、可靠度 C、不影響 P0/P1）。鏡像的日期是 Google 收錄的時間，不是原站的發布時間；摘要留空，所以只出現在摘要裡的涉臺字樣不會讓項目算作內容涉臺 |

新聞類通用要求（`news_relevant`）：須具資安語意才收錄。初篩使用標題與摘要可見文字，標題若同時點名已知勒索集團、攻擊宣稱與監控公司，也視為資安新聞。研究類與 Google News 鏡像須濾除行銷、課程、活動、獎項、徵才與站名頁。行銷字樣分兩級：一般行銷字樣在標題具威脅語意時不算行銷；網路研討會、高峰會、網站靜態頁一律排除。

#### T7 社群／未驗證

| `key` | 狀態 |
|---|---|
| `community` | `derived`：單一來源的未核實宣稱自動轉入人工複核佇列 |

### 4.3 來源金鑰與組態

| 名稱 | 種類 | 用途 | 缺少時 |
|---|---|---|---|
| `NVD_API_KEY` | Secret | NVD 提速 | 退回 6 秒間隔 |
| `ABUSECH_AUTH_KEY` | Secret | ThreatFox | `unconfigured` |
| `OTX_API_KEY` | Secret | OTX | `unconfigured` |
| `GREYNOISE_API_KEY` | Secret | GreyNoise | `unconfigured` |
| `HEALTHCHECK_PING_URL` | Secret（repo） | healthchecks.io 的 ping 網址；發布 job 部署完成後回報（決議 D-5） | 略過並警示，不影響收集；§15.2 記為風險 |
| `RULESET_READ_TOKEN` | Secret（repo） | 規則漂移比對旁路名單與模式 | 不比旁路並留警示 |
| `ALERT_ASSIGNEE` | Variable（repo） | 告警單指派對象 | 指派給 repo 擁有者 |

**來源金鑰只綁在收集步驟（白名單,M4 第 20 張,擁有者 2026-12-04 裁示）**：「種類」恰為 `Secret` 的四個（`NVD_API_KEY`、`ABUSECH_AUTH_KEY`、`OTX_API_KEY`、`GREYNOISE_API_KEY`）以步驟層級 `env:`、同名 `${{ secrets.<NAME> }}` 綁在 `collect.yml` 的收集步驟（`collector.collect_job`）,恰好這四個、不多不少；其他機密（含 `HEALTHCHECK_PING_URL`）與 token 不得進收集步驟,測試步驟仍不得取用任何機密（INV-53）。名單的單一來源是 `collector/http_fetch.py` 的 `SOURCE_KEY_ENVS`,`tests/test_collect_workflow.py` 核對它與本表、並鎖住工作流程。沒設的 Secret 展開為空字串,視同缺少（上表「缺少時」）。程式內的保護（INV-47）：錯誤訊息與備註遮掉金鑰、跨來源轉址不轉送認證標頭；curl 備援子程序**不繼承**這些環境變數（本次要送的認證走標準輸入設定檔）。

---

## 5. 資料模型【A】

所有檔案為 UTF-8 JSON。寫入須採「先寫暫存檔再取代」或等效的原子寫入；損毀的歷史檔必須使整輪中止（不得默默重置）。

### 5.1 檔案總覽

**所有檔案都在本庫（公開，§3.5）**。「屬於發布樹」欄指該檔會被部署到站台（`docs/`）；不屬於發布樹的檔案在庫內可讀、站台不顯示。

| 路徑 | 屬於發布樹 | 內容 | 保留 |
|---|---|---|---|
| `docs/data/latest.json` | 是 | 本輪儀表板資料 | 覆寫 |
| `docs/data/history.json` | 是 | KPI 事件、輪次摘要、來源新鮮度 | 事件 120 天；輪次 180 筆 |
| `docs/data/archive/YYYY-MM.json`、`archive/index.json` | 是 | 月封存與索引 | 項目 120 天 |
| `docs/data/run-status.json` | 是 | 收集狀態 | 覆寫 |
| `docs/data/preempt-latest.json`、`preempt/YYYY-MM-DD.json`、`preempt/index.json` | 是 | 先制簡報（M5） | 日檔 120 天 |
| `docs/index.html`、`style.css`、`app.js`、`assets/**` | 是 | 前端；**不放 `.nojekyll`**（見 §3.5 R-1） | — |
| `collector/watchlist.json` | 否 | 監控名單來源檔（§5.8） | 永久 |
| `collector/sop.json` | 否 | 處置對映組態（§6.6），可選。**尚未實作**：現行沒有這個檔，也沒有讀它的程式；處置對映只有 `collector/sop.py` 與規則表裡的預設值 | 永久 |
| `confirmations/confirmed_incidents.json` | 否（僅 §10.4 白名單欄位出現在卡片） | 確認清單 | 永久（含撤回） |
| `state/kev-ransom-flags.json` | 否 | 上一輪 KEV 勒索旗標快照；與當輪資料同一次提交 | 覆寫 |
| `state/source-ledger-manual.json` | 否 | 來源帳人工欄位（§5.9） | 永久 |
| `state/source-ledger-auto.json` | 否 | 來源帳自動欄位（§5.9），由收集器寫入 | 覆寫 |
| `state/confirmation-diagnostics.json` | 否 | 確認清單診斷（未命中、稽核欄位不完整），供告警使用 | 覆寫 |
| `state/source-diagnostics.json` | 否 | Team82 持續備援旗標（僅啟用時寫入 `team82Fallback: true`）、各來源最後有效內容的 SHA-256 摘要值（`sourceDigests`，僅私有）、經相關性過濾的新聞來源原始 feed 的指紋與上次有變化的時間（`sourceRaw`：`{來源鍵: {digest, changedAt}}`，僅私有；§4.3 S-10，M4 第 40 張）及來源回 HTML 的指紋（`htmlResponses`：來源、網址、抓取方式、狀態碼、單次耗時、位元組數、`Server`、`Content-Type`、`CF-Ray` 有無、`CF-Mitigated`、`Set-Cookie` 名稱、`<title>` 前 80 字；不含內容本身與 cookie 值），每輪最多 50 筆，`truncated` 記捨去的筆數（沒有捨去時為 0）；供排查（M4 第 17 張）。另記抓取的去向（M4 第 42 張第一階段，**只記錄、不拒絕**）：`destinations` 是本輪值得看的抓取（經過重新導向，或連到的位址不是公開位址），每筆含來源、起始與最終網址（去帳密與查詢字串、清掉本輪金鑰）、抓取方式、重新導向次數、經過的主機名稱、途中是否由 https 降到 http、每一跳連到的位址類別（內嵌 IPv4 的 IPv6 依內含的位址判；被拒絕或連不上的那一跳也記，類別為 unknown；public／loopback／private／link_local／cgnat／unspecified／multicast／reserved／unknown；不記位址本身），同一來源相同的只留一筆，每輪最多 50 筆，`destinationsTruncated` 記捨去的筆數；`destinationsChecked` 是本輪的抓取次數（清單為空時據以分辨「沒有異常」與「沒有量到」）；`foreignLinks` 是取自回應、拿去抓、卻不在預期主機的網址（只記來源、協定、主機名稱與埠；目前只有 `twcert` 的公告頁，預期 `https://www.twcert.org.tw`，埠沒寫或 443），每輪最多 50 筆。外部子程序（curl）自己追重新導向，沒有去向紀錄 | 覆寫；各月封存檔的筆數與位元組（`archiveMonths`：`[{month, count, bytes}]`，位元組是磁碟上檔案的大小，讀不了的月份 `count` 為 `null`）與位元組合計（`archiveBytesTotal`）（M4 第 44 張） |
| `state/source-freshness.json` | 否 | **已不再寫入**：M1 暫存的各來源上次保留項目與首次出現時間（S-10 的計算依據）；M2 起併入 `history.json` 的來源新鮮度,收集器讀到舊檔時遷入歷史後刪除 | — |
| `tests/golden/rules-table.json` | 否 | 規則表黃金檔（§6.13） | 永久 |

### 5.2 項目（Item）

必備欄位（`latest.json.items[]` 與封存相同；封存另有 `firstSeen`／`lastSeen`）：

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | string(16) | 穩定識別碼；由 `make_id(…)` 雜湊；同一網址跨來源須穩定（`stabilize_ids_by_url`） |
| `mergedIds` | string[] | 去重時被併入的其他 id |
| `date` | ISO 8601 | 項目日期（非收集時間）；缺日期見 S-6 |
| `dateInferred` | bool | 日期為推定 |
| `title`／`summary` | string | 個資已遮蔽（§10.3）；未命中監控名單的暗網項目 `summary` 為空字串 |
| `url` | string | 正規網址 |
| `tier` | 1–7 | 來源層級 |
| `sourceKey` | string | 主要來源 |
| `sources` | `{name,url}[]` | 全部來源（去重後合併） |
| `corroboration` | int ≥ 1 | 非循環佐證數（§7.3） |
| `tags` | string[] | 標籤（§6.1）；來源預設標籤另存 `sourceTags` |
| `sectors` | string[] | `big5`／`semiconductor`／`electronics` |
| `matchedCompanies` | `{id,zh,en,ticker?,sector}[]` | 監控名單命中 |
| `assets` | string | 受影響資產／產品描述 |
| `cve`／`cvss`／`epss`／`epssMeta` | | 弱點資料 |
| `iocStats` | object | 僅 `threatfox` 彙總卡：`{total, byType, c2HighConfidence}`（§4.2） |
| `kevDueDate`／`kevRequiredAction`／`kevRansom` | | KEV 資料 |
| `kevRansomFlip` | | 只有勒索旗標翻轉補進的 KEV 項目才有：`{detectedAt, dateAdded}`（偵測時點、原收錄日；§6.5.1） |
| `victimName`／`victimCountry`／`group`／`claimGroup` | | 宣稱資料；`group` 為正規化集團名；暗網項目的 `victimName` 為遮罩（§10.3），公司身分見 `matchedCompanies` |
| `independentConfirmation`／`confirmationSources`／`claimStatus`／`confirmationRetractions` | | 確認資料，**只由確認清單導出** |
| `unverifiedClaim` | bool | 是否為未核實宣稱（先制簡報只讀此欄位） |
| `admiralty` | `^[A-F][1-6]$` | 例 `A1` |
| `admiraltyBasis` | `{rel,relZh,relEn,cred,credZh,credEn}` | 兩軸各自的書面理由（防暈輪效應） |
| `confidence` | enum | `confirmed`／`credible`／`unverified` |
| `priority`／`priorityRule` | `P0..P3`／`R-*` | |
| `action`／`owner`／`sla` | | SOP 對映（§6.6） |
| `assessment` | `{confLevel,verify,twLevel,twNoteZh,twNoteEn,action,srcHealth}` | §6.7 |
| `transitionStatus`／`transition`／`isNew` | | §6.9 |

**欄位型別容錯**：從磁碟讀回的任何欄位（含 `source_ledger` 及其計數）型別錯誤時，不得使整輪中止；應視為缺值或 0。

### 5.3 `latest.json` 頂層

`schemaVersion`、`generatedAt`、`timezone`（固定 `Asia/Taipei`）、`rulesVersion`（§6.13）、`kevCatalogTotal`、`kpis`、`trend{days[],series{kind:int[]}}`、`prioCounts{P0..P3}`、`confCounts`、`newCounts{P0,P1,total}`、`runsSummary`（最近 12 輪）、`items[]`、`health[]`、`nextRuns[]`、`kpiWindowDays`（30）、`staleAfterHours`（18；取自 `params.siteStaleHours`，前端新鮮度燈號的門檻，F-2）、`watchlistMeta`。

`items` 只含**顯示清單**（暗網項目有上限 60 筆，`DARKWEB_LIMIT`）；封存、歷史、先制簡報一律用**完整清單**。

公開 JSON 頂層（`latest.json`、`history.json`、`run-status.json`、各日檔）**必須有 `schemaVersion`**（整數，結構不相容變更時遞增），使日後的獨立專案能安全地只讀本系統的公開資料（§8.3）。

`kpis` 與 `trend.series` 的鍵 ＝ `ransomLeak`、`unverified`，加上監控名單各群組的 `kpiKey`（§5.8；預設資料集為 `big5`、`semi`、`ems`）。

### 5.4 健康列（`health[]`）

最小欄位：`key`、`tier`、`name_zh`、`name_en`、`status`（§4.1 S-3）、`items`（保留筆數）、`raw`（截斷前筆數）、`ms`、`error`（說明）、`http`。另有 `truncated`、`degraded`（備註文字：走備援、被過濾的筆數等；沒有時為空字串）、`staleDays`（逾期天數，未逾期為空；§4.1 S-10）、`lastData`（最後收到有變化的有效內容的時間）。

### 5.5 `run-status.json`

`generatedAt`（必須等於同輪 `latest.json.generatedAt`，否則前端不採用）、`sourcesOk`、`sourcesTotal`、`sourcesUnconfigured`、`criticalErrors[]`、`criticalStale[]`、`warnings[]`。警示內容須經公開化處理（移除 TLP 字樣、截斷到 200 字）。元件失敗（先制簡報、封存個資清理）以 `run_warning(component, key, message)` 記入。

### 5.6 確認清單紀錄（`confirmations[]`）

存放於 `confirmations/confirmed_incidents.json`（不上站台；儲存庫公開後在庫內可讀，§3.5）。站台的輸出只含 §10.4 白名單欄位，`note` 等其餘欄位不得出現在 `docs/` 的任何檔案；**`note` 與 `retracted_reason` 只寫可公開的依據**，不得含非公開的查證細節或個人資料。

```jsonc
{
  "match": { "company": "英業達", "group": "qilin" },  // 亦可 id / cve；多條件 AND
  "status": "confirmed",                               // confirmed | retracted | pending；其他值警示後忽略
  "evidence_type": "VICTIM_STATEMENT",                 // VICTIM_STATEMENT | REGULATOR | LAW_ENFORCEMENT | INDEPENDENT_REPORTING
  "evidence_urls": ["https://…"],                      // 至少一個
  "confirmed_at": "2026-08-11T09:00:00+08:00",         // company 比對時必填
  "confirmed_by": "CSIRT-A1",                          // 單位或代號，不得為個人姓名或聯絡方式
  "note": "…",
  "retracted_reason": "…", "retracted_at": "…"         // status=retracted 時必填，缺漏標 auditIncomplete
}
```

**套用規則**：
- 缺 `evidence_type` 或 `evidence_urls`：拒絕套用並警示。
- 以 `company` 指認（未指定 `id`）：必須有有效 `confirmed_at`，否則拒絕（加了 `group` 也一樣）。覆蓋日期落在 `confirmed_at` 前 30 天（`CONFIRMATION_LOOKBACK_DAYS`）至後 14 天（`CONFIRMATION_REACH_DAYS`）的項目；同時指定 `group` 時後窗放寬為 45 天（`CONFIRMATION_GROUP_REACH_DAYS`）。
- 項目本身必須是該公司**遭害**事件（提及該公司產品或市場的新聞不得掛上確認）。
- `company` 可填監控名單正式名、別名或 id；`group` 以正規化寫法比對（`INC Ransom` ＝ `incransom`）。
- 以 `id` 指認：不受時間窗限制；id 因正規化規則變更而遷移後，舊 id 仍須命中，並發 `[warn]` 提醒改用現行 id。
- 一輪下來未命中任何項目的確認，發 `[warn]`。
- 撤回：改 `status`，不得刪列；命中的卡片與封存項目顯示撤回紀錄。
- 確認狀態**每輪重新自清單導出**（重判前先清空 `independentConfirmation`／`confirmationSources`／`claimStatus`／`confirmationRetractions`），避免撤回後自我增強。

### 5.7 歷史事件（`history.events[id]`）

```jsonc
{ "date": "YYYY-MM-DD", "kinds": ["ransomLeak","big5","semi","ems","unverified"],
  "title": "（前 120 字）", "priority": "P1", "companies": ["<公司 id>", …], "group": "<正規化集團名|空字串=未知>" }
```
`history` 另有 `runs[]`（每輪 `{ts,kpis,newCounts,prioCounts,confCounts,ok,total}`，保留 180 筆）、`sourceLastKept`、`sourceFirstSeen`、可選 `idAliases`（只保留確認／撤回列實際引用的舊 id）。

### 5.8 監控名單（`collector/watchlist.json`）【C：通用化】

監控名單是組態，不是程式。結構如下（欄位名為建議；預設資料集由既有 `watchlist.json` 的三個區段轉換而來）：

```jsonc
{
  "schemaVersion": 1,
  "groups": [
    { "id": "big5", "kpiKey": "big5", "zh": "電子五哥", "en": "Taiwan Big 5 electronics",
      "subsectors": [],                                    // 可空
      "companies": [ { "id": "inventec", "zh": "英業達", "en": "Inventec", "ticker": "2356",
                       "aliases_zh": [], "aliases_en": [], "zh_exclude": [],
                       "domains": [], "victim_aliases": [] } ],
      "suppressKeywordOnly": ["electronics"] },            // §6.8 規則 7 的泛化
    { "id": "semiconductor", "kpiKey": "semi", "...": "..." },
    { "id": "electronics",   "kpiKey": "ems",  "...": "..." }
  ],
  "keywords": { "sector": {}, "msft": [], "taiwan": [], "ransom": [], "ot": [], "edge": [] }
}
```

| 規則 | 說明 |
|---|---|
| 群組數量 | 不限（≥ 1）；每個群組對應一項 KPI（`kpiKey` 全域唯一，且不得為 `ransomLeak`、`unverified`） |
| 前端文字 | 分頁標題、KPI 名稱、子產業標籤一律讀取 `watchlistMeta`，不得在前端寫死「電子五哥」等字樣 |
| `watchlistMeta` | 每個群組帶 `id`、`kpiKey`、`zh`、`en`、`subsectors`、`companies`（家數）、`members`（`id`、`zh`、`en`、可選 `sub`；供群組分頁的監控範圍，不含別名、排除詞與網域） |
| 預設資料集 | 電子五哥（廣達、仁寶、緯創、英業達、和碩）、半導體 18 家（子產業：晶圓代工、IC 設計、封測、記憶體、設備材料）、電子製造 18 家（子產業：EMS／ODM、品牌／系統、零組件／PCB、工業電腦） |
| 公司欄位 | `id`、`zh`、`en`、`ticker`、中英別名、`zh_exclude`（排除誤中，如「美國巨頭」不是國巨）、`domains`（官方網域）、`victim_aliases`（整名相符的簡稱，如 UMC、MSI） |
| 關鍵字表 | `sector`（群組或子產業的產業關鍵字）、`msft`、`taiwan`、`ransom`、`ot`、`edge`（邊界資產片語，如 vpn／ssl／email／secure web gateway） |

**比對規則**（沿用既有行為，A 級）：
- 英文別名以 ASCII 英數字界定邊界（緊貼中文字亦可比對）；中文別名以子字串比對並套用 `zh_exclude`。
- leak-site 貼文**只**以受害者名稱比對；受害者名稱另比對官方網域與 `victim_aliases`。
- `victim_aliases` 不得用於新聞全文比對（避免「UMC Health System」誤判）。

**驗證**：預設資料集以 §13.11 的回放驗收，須與既有系統的 KPI 鍵與數值逐筆一致（AC-W02）。

### 5.9 來源帳（source ledger）【C】

來源帳用於 Admiralty 來源可靠度的人工覆核（§6.4.1），並累積各來源的歷史供分析師覆核時參考；**它的數值與分析師填的依據不進任何公開輸出**（R-6）。原實作把人工欄位與機器欄位混存於 PCS 狀態檔；重製版**拆成兩個檔案、由不同角色寫入**，避免人工編輯與機器提交互相覆蓋：

| 檔案 | 寫入者 | 每來源欄位 |
|---|---|---|
| `state/source-ledger-manual.json` | 分析師（經 PR） | `manual_reliability`（A–F）、`manual_basis`、`contradicted_claims`（無可機械判定的訊號，只能人工維護）、`confirmed_claims_adjustment`（對自動累計值的上修或下修差額） |
| `state/source-ledger-auto.json` | 收集器（與當輪資料同一次提交） | `runs_observed`（觀測輪數）、`confirmed_claims`（依確認清單自動累計，撤回時扣除；leak-site 宣稱以正規化「集團｜受害者」去重計數）、`confirmed_claim_ids`（已計入的項目 id，寫成以 id 為鍵的物件：`{"<id>": 1}` 是一筆確認，`{"<併入的 id>": "<那一筆的 id>"}` 是它的別名；只供跨輪去重，判定不讀） |

- 有效的人工確認數 ＝ `confirmed_claims` ＋ `confirmed_claims_adjustment`。
- 判定時使用的是**上一輪結束時**的帳（「昨日的帳」），本輪的累計在本輪判定之後才更新。
- **營運可用率與內容正確率分開**：可用率（`runs_observed`）永遠不得單獨調高可靠度等級（INV-61）。
- 撤回時，若該項目已滾出本輪，引擎無從得知，分析師直接改人工檔的調整值即可。
- 欄位型別錯誤（非數字、非物件）一律視為 0 或空帳，不得使整輪中止（INV-29）。
- **自動欄位的計算**（`source_ledger.next_auto`；M3 第 10 張盤點原 `pcs._update_source_ledger` 後定案）：每輪判定之後，以上一輪的自動檔、本輪判定後的完整清單與各來源的狀態算出下一版。
  - `runs_observed`：該來源本輪狀態為正常或衍生才加一；失敗、未設定的輪次不算。
  - `confirmed_claims`：本輪有獨立確認的項目記給它的主要來源（`sourceKey`；同一宣稱另一個也報過的聚合器不記）；只剩撤回紀錄、沒有有效確認的項目扣除。恆等於 `confirmed_claim_ids` 裡值為 `1` 的筆數。
  - **一筆確認只屬於一個來源**：項目的主要來源會隨聚合器失敗而換，同一張卡也可能這一輪以主卡的 id、下一輪以被併入那張卡的 id 出現。所以記帳時把卡的 `mergedIds` 一併記成那一筆的別名（值是那一筆的 id、不計數）；卡的任何一個 id 已在帳上就不再記；撤回時經別名找回那一筆，連同它所有的別名一起移除。確認被直接刪除（不是撤回）時帳不扣，由分析師以人工檔的調整值修正。
  - `confirmed_claim_ids` 存項目 id、不存名稱（宣稱的 id 本身就是正規化「集團｜受害者」的雜湊）；id 規則變更時經別名表（§5.7）換成現行 id，同一宣稱不重複計。寫成物件而不是字串清單：公開守門比對私有檔每個子物件的雜湊，字串清單可能與某張卡的 `mergedIds` 完全相同而被擋。
  - 本輪沒觀測到的來源保留原值；自動檔裡出現的人工欄位不帶到下一版；原實作的其他統計（成功／失敗輪數、累計項目數、最後狀態等）不帶。
  - 下一版在本輪第一個寫檔之前算好（算不出來整輪不寫），依據是一輪開始時讀的那一份自動檔。
- **人工檔不隨收集產物走**：收集的產物排除 `state/source-ledger-manual.json`，提交 job 下載產物後把它換回 `main` 的版本，提交腳本也在提交前換回（`main` 沒有就移除）。收集期間 `main` 上的人工檔若經 PR 更新，舊產物不會把它蓋回去。

---

## 6. 判定規則【A】

判定在 `finalize(it, ctx)` 內依下列固定順序執行；重判（`refinalize`）須先剝除衍生標籤（§6.1）。

```
1 受害歸屬與監控名單命中 → 2 衍生標籤（taiwan/ot/msft/ransom/vuln）
→ 3 確認清單套用 → 4 未核實宣稱旗標 → 5 Admiralty 評鑑（含 confidence）
→ 6 優先序與規則代號 → 7 處置對映 → 8 評估欄位 → 日期轉字串
```

### 6.1 標籤

| 標籤 | 來源 |
|---|---|
| 來源預設（`sourceTags`） | 收集器建立項目時指定，如 `kev`、`darkweb`、`ot`、`leak`、`exploited`、`credential`、`ioc` |
| `taiwan`（衍生） | 台灣關鍵字命中、監控名單命中，或來源標記受害者國別為 TW 且內文未明寫為中國企業 |
| `ot`（衍生） | `ot_keywords` 命中 |
| `msft`（衍生） | 來源為 `psirt_msrc` 或 `msft_keywords` 命中 |
| `ransom`（衍生） | `ransom_keywords` 命中 |
| `vuln`（衍生） | 標題含 CVE／漏洞字樣，或「廠商產品遭駭」型標題；**例外**：標題同時具事件語意且有具名受害對象時，維持事件分類（漏報比誤報危險） |
| `company-verify`（衍生） | 優先序規則為 `R-COMPANY-VERIFY` |

**衍生標籤集合** `DERIVED_TAGS = {vuln, taiwan, ot, msft, ransom, company-verify}`；重判時剝除，但來源預設標籤與去重時併入的 `sourceTags` 不得剝除。

### 6.2 受害歸屬

- leak-site 項目：只以 `victimName` 比對監控名單；`victimName` 空白時只看標題，**不得**退回比對摘要（摘要是受害者簡介，常列客戶）。
- 新聞項目：只歸給**標題**點名的公司；標題未點名者才退回全部命中；標題以產業別描述受害者時，才認摘要點名的公司。
- 產業別（KPI 用）只取受害公司與產業關鍵字，不取順帶提及者（「Foxconn hit by ransomware」摘要提及 Quanta，不得同時計入電子五哥）。
- 「提及監控名單公司」≠「該公司遭駭」：須具受害語意或結構性受害者（`is_incident`）才進 KPI 或升 P1 `R-WATCH-HIT`。
- 標題中否認、未證實、攔截或防範的措辭不作為已遭害證據。其他子句有實際遭害證據時仍可採信。集團宣稱另依 §6.3 處理。
- 摘要用於事件判斷時，採更嚴格門檻：出現漏洞情報或假設語氣片語即不採信。

### 6.3 宣稱判定

- `leak_claim` ＝ 監控名單命中 ∧（（含 `ransom`／`leak` 標籤 ∧ 含 `darkweb` 標籤）∨ 媒體轉述宣稱）。
- 媒體轉述宣稱：標題含集團宣稱措辭（claims／lists／宣稱／點名…）且**無**受害者證實措辭。「尚未證實」等否定語句不構成受害者證實。
- 「同一宣稱」身分只看（正規化集團名，正規化受害者名）；兩個聚合器之間另須日期相近（相差不超過 `aggregatorDateToleranceDays` = 2 天），受害者名稱可部分相符（正規化後兩邊都至少 `aggregatorVictimSubstringMinLen` = 6 字時，一方為另一方的子字串；**僅限同一輪記憶體內的原始名稱**；隔輪對照落地資料時只能完全相符，見 §10.3）；部分相符時主卡沿用 Ransomware.live 的 id，另一方的 id 記入 `mergedIds`；同一則 RansomLook 貼文只能併入一張卡：與某筆 Ransomware.live 完全相符者不借給部分相符；只有部分相符時依兩邊的清單順序先到先得——先依 Ransomware.live 清單逐筆配對，每筆取 RansomLook 清單裡第一則尚未用過的（M4 第 21、22 張）。因為隔輪只能完全相符，前一輪以部分相符併入的宣稱，之後的輪次單獨出現時會成為另一張卡，不受 §6.10「被併入者不另計一件」限制（2026-12-10 的封存有 18 對，都不是監控名單命中、不進 KPI；M4 第 22 張）；leak-site 卡與新聞卡之間另須落在同一時間窗，新聞認不出集團時可與窗內任一集團的宣稱視為同一宣稱。
- 集團名正規化後再產生宣稱 id（`Storm`＝`storm`、`incransom`＝`inc ransom`）；非拉丁文字受害者名稱保留比對；正規化為空者以雜湊表示且**不參與**交叉比對。
- 正規化規則變更造成 id 遷移時，必須同步遷移上一輪、封存、歷史與別名表；遷移前的 id 不得讓整批宣稱被判 `NEW`。

### 6.4 Admiralty 評鑑

#### 6.4.1 來源可靠度（評來源，不看本則內容）

| 條件（依序） | 可靠度 |
|---|---|
| 無網址且摘要長度 < 10 | 整體評為 **F6**，`confidence = unverified`，結束 |
| `sourceKey` ∈ {`cisa_kev`,`twcert`,`cisa_ics`,`cert_jpcert`,`cert_certeu`,`cert_enisa`,`cert_nukib`,`nvd`,`euvd`} | **A** |
| `sourceKey` 以 `psirt_` 開頭 | **B** |
| 以 `research_` 開頭 | **B** |
| ∈ {`news_bleeping`,`news_therecord`,`news_securityweek`,`news_hackernews`,`news_databreaches`,`ot_securityweek`,`ot_darkreading`} | **B** |
| ∈ {`news_csn`,`news_reuters`,`ot_industrialcyber`,`twcert_news`} | **C** |
| ∈ {`threatfox`,`otx`} | **B** |
| ∈ {`ransomware_live`,`ransomlook`} | **D** |
| 其他 | **C**（保守起評） |

**來源帳覆蓋**（§5.9）：若來源可靠度不是 A，且來源帳有人工填入 `manual_reliability`（A–F）**與** `manual_basis`（非空）→ 採人工等級，理由改為固定文字「經人工覆核調整（依據保存在私有的來源帳）」，**不含**分析師填的依據；其餘情況等級與理由都不變——帳上的觀測輪數、確認數、反駁數**不進理由**（R-6：理由會進公開輸出），也**不得**單憑可用率調整等級（營運可用率 ≠ 內容正確率）。

#### 6.4.2 資訊可信度（評本則主張，不得引用來源等級作理由）

| 條件（依序，首個命中） | 可信度 |
|---|---|
| 確認清單已獨立確認 ∧ 非 `darkweb` | **1** |
| **國別矛盾**：`victimCountry = TW` ∧ 內文含中國企業字樣（`CHINA_MARKERS`）∧ 無臺灣關鍵字 ∧ **未命中監控名單** ∧ **無獨立確認**（決議 D-3） | **5**（來源標臺灣、內文卻明寫中國企業，與既有資訊矛盾，國別衝突逕行排除；優先於 `kev`／`darkweb` 等後續列，雙聚合器佐證亦不改變） |
| 含 `kev` 標籤 | **1**（依 KEV 標籤評級） |
| 含 `exploited` 標籤 | **1** |
| 來源為官方集合或 `psirt_*` | **2**（依來源類別評級，不需額外佐證） |
| 含 `darkweb`：獨立確認 | **1** |
| 含 `darkweb`：`corroboration ≥ 2`（雙聚合器） | **3**（受害者官方確認前上限 3） |
| 含 `darkweb`：其餘 | **4**（單一宣稱） |
| 來源為 `threatfox`／`otx` | **3**（偵測比對用，不代表特定組織遭入侵） |
| `corroboration ≥ 2` | **3**（自動化無法排除循環轉載，不得評 1） |
| 其他 | **3**（暫時性評分） |

> 註：可信度 5 目前只由「國別矛盾」產生（決議 D-3；以 2026-05～10 封存計，影響 1 筆）；6 仍只由 F6 路徑產生。零日／新型 TTP 與既有認知矛盾但來源 A–B 者，舊版日報流程規定評 3 並標 `[Novel-ReviewRequired]`，收集器未實作，重製可略。

公開理由只描述實際命中條件。封存重判時即使兩軸等級不變，也同步刷新中英文理由。來源帳統計仍不得公開。

#### 6.4.3 信心分級（單一真相來源）

`confidence = confirmed` 若 `cred ≤ 2`；`credible` 若 `cred = 3`；`unverified` 若 `cred ≥ 4`。

### 6.5 全球優先序判定（首個命中即定案）

先計算：
- `watch_hit` ＝ `matchedCompanies` 非空
- `ransomish` ＝ 含 `ransom` 或 `leak` 標籤
- `is_vuln` ＝ 含 `vuln` 標籤
- `leak_claim` ＝ §6.3
- `independently_confirmed` ＝ `independentConfirmation` 為真，或 `claimStatus = Confirmed-CompanyCompromise`

| # | 條件 | 優先序 | 規則代號 |
|---|---|---|---|
| 1 | 含 `kev` ∧ `kevRansom` | **P0** | `R-KEV-RANSOM` |
| 2a | `leak_claim` ∧ ¬`is_vuln` ∧ `independently_confirmed` | **P0** | `R-WATCH-RANSOM-CONFIRMED` |
| 2b | `leak_claim` ∧ ¬`is_vuln` ∧ ¬`independently_confirmed` | **P1** | `R-COMPANY-VERIFY`（2 小時複查；`claimStatus = Unverified-CompanySpecific`） |
| 3 | `watch_hit` ∧ `ransomish` ∧ ¬`is_vuln` ∧ `independently_confirmed` ∧ `is_incident` | **P0** | `R-WATCH-RANSOM-CONFIRMED` |
| 4 | 含 `kev` | **P1** | `R-KEV` |
| 5 | 含 `exploited` | **P1** | `R-EXPLOITED-AUTH` |
| 6 | `watch_hit` ∧ ¬`is_vuln` ∧ `confidence ∈ {confirmed, credible}` ∧ `is_incident` | **P1** | `R-WATCH-HIT` |
| 7 | `watch_hit` ∧ `is_vuln` | **P2** | `R-WATCH-VULN` |
| 8 | `confidence = unverified` | **P3** | `R-UNVERIFIED` |
| 9 | `epss ≥ 0.5` | **P2** | `R-EPSS-HIGH` |
| 10 | `cvss ≥ 9.0` ∧ 標題＋資產＋摘要命中 `edge_keywords` | **P2** | `R-CVSS-EDGE` |
| 11 | `sourceKey = twcert` ∧ `is_vuln` ∧ `cvss ≥ 9.0` | **P2** | `R-TVN-CRITICAL`（不需邊界關鍵字） |
| 12 | 含 `ot` ∧ `confidence = confirmed` ∧ `tier ∈ {1,2,4}` | **P2** | `R-OT-ADVISORY` |
| 13 | （`taiwan_content` ∨ `sectors` 非空）∧ `ransomish` | **P2** | `R-TW-RANSOM-CONTEXT` |
| 14 | 其餘 | **P3** | `R-RESEARCH` |

**規則補充**：
- `taiwan_content`：`twcert` 來源一律為真；其餘須看內容（台灣關鍵字、監控名單命中、或可信的 `victimCountry = TW`）。**不得**使用「來源預設 `taiwan` 標籤」（TWCERT/CC 轉載的國際指引不算涉臺）。
- 官方通告或媒體報導本身**不構成**獨立確認：即使可靠度 A 且評為已證實，監控名單公司的勒索事件仍只到 `R-WATCH-HIT`（P1）。
- 提及勒索的產品／市場新聞，即使掛上確認也不得升 P0（須通過 `is_incident`）。
- 雙聚合器交叉（D3）仍為 `R-COMPANY-VERIFY`，不得升 P0。
- **P0 的唯一入口**：`R-KEV-RANSOM`（機器判定）與確認清單（人工）；先制簡報等衍生模組不得改寫全球優先序。
- **規則 8 先於規則 9 是刻意的**（決議 D-1）：`confidence = unverified` 的項目一律 `P3`／`R-UNVERIFIED`，即使 EPSS 偏高。EPSS 描述的是 CVE 而非宣稱本身，不得替不可信的來源背書。實測 2026-05～10 封存 5,694 筆中，945 筆未核實項目全是勒索宣稱、無 CVE，沒有任何一筆 EPSS ≥ 0.5，所以順序目前沒有實際影響；同一批封存中 `R-EPSS-HIGH`、`R-WATCH-HIT`、`R-WATCH-RANSOM-CONFIRMED` 也從未觸發，這幾條規則須靠固定資料測試鎖住。

#### 6.5.1 KEV 勒索旗標翻轉

- 以私有快照 `state/kev-ransom-flags.json`（`{updatedAt, flags{cve:flag}, flips{cve:偵測時間}}`）與本輪 KEV 目錄比對；既有條目 `knownRansomwareCampaignUse` 由非 `Known` → `Known`，視為新事實：自偵測起補回 60 天（`flips` 保留 60 天且基準仍為 `Known` 者）並依 #1 升 P0。補進的項目沿用原 id（封存中的原卡片就地升級），日期取偵測時點，原收錄日另記於 `kevRansomFlip`。
- **首次執行**（無基準）不回報翻轉：無從得知旗標何時改變，不得把整份目錄既有的 `Known` 當成新翻轉。
- 本輪 KEV 取得失敗（目錄為空）時**不得**動快照，否則下一輪會把全目錄當成首次執行；快照中仍有效的翻轉自上一輪 `latest.json`（優先）或封存帶回原項目，不讓 P0 消失一輪。
- 快照損毀（無法解析、或 `flags`／`flips` 型別不符）視同首次執行（只建基準、不判翻轉），並如下記降級與警示；KEV 同時失敗時改記整輪警示。
- **結構異常**（`kev_flag_anomaly`）：目錄無有效條目；欄位缺失超過一半；或上一輪基準有 `Known` 而本輪全目錄 `Known` 為 0。此時保留上一輪基準、本輪不判定翻轉，且 60 天視窗內條目的勒索旗標沿用上一輪（否則 P0 整批降 P1、下一輪又整批升回）。
- **數量異常**：單輪翻轉數 > 20（`KEV_FLIP_SUSPECT_THRESHOLD`，嚴格大於）視為疑似目錄或基準異常：不補進 P0、保留上一輪基準；60 天視窗內條目的勒索旗標同樣沿用上一輪（兩種異常都雙向沿用：上一輪有紀錄者照上一輪，本輪新收錄者照目錄）。
- 以上兩種異常都要：來源 `cisa_kev` 記降級備註並在 `run-status` 加入警示（`run_warning("source","cisa_kev",…)`）。若確屬 CISA 大量改標，由人刪除快照檔以當輪目錄為新基準（不補進）；這個操作指示不寫進公開的 `run-status` 警示，警示也不帶私有路徑。

### 6.6 處置對映（SOP T-01～T-08）

依序，首個命中：

| 條件 | 處置代號 | Owner | 初動 SLA |
|---|---|---|---|
| 規則 `R-COMPANY-VERIFY` | `T-05-VERIFY` | CSIRT／CTI 分析師 | 2h 複查 |
| `kev` ∧ 標題＋資產命中 `edge_keywords` | `T-01` | SOC → IT 基礎架構 | 24h |
| `ot` ∧（`kev` ∨ `tier ∈ {1,4}`） | `T-02` | OT 據點資安窗口 | 24h 評估／72h 落地 |
| `credential` | `T-03` | SOC／IAM | 4h |
| 有監控名單命中，或（`ransom` ∧ `taiwan`） | `T-05` | CSIRT | 24h |
| `kev` | `T-01` | SOC → IT 基礎架構 | 24h |
| `darkweb` | `T-05` | CSIRT（人工複核） | 24h |
| 含 `ioc` ∧ `sourceKey = threatfox` ∧ `iocStats.c2HighConfidence > 0` | `T-06` | SOC L2（Detection Queue） | 24h |
| 含 `ioc`（其餘 IOC 類，含高信心 C2 為 0 的 ThreatFox 彙總卡與 OTX 彙總卡） | `T-04` | SOC → IT 基礎架構 | 24h |
| 其餘 | `HUNT` | SOC L2（Detection Queue） | 本週 |

> **保留代號**：`T-07`（暴露面收斂）與 `T-08`（移交 PSIRT、CRA 通報）需要企業資產或產品脈絡，已隨 PCS 移出範圍，**任何輸入下都不得被指派**；`T-03` 有觸發條件（`credential` 標籤），但目前沒有任何來源會設定該標籤（封存 0 筆），規則須可測試、實際上休眠。各代號的文字、Owner、SLA 見附錄 F。`T-04`、`T-06` 的 Owner 與 SLA 已於決議 D-6 確認（`T-06` 的 SLA 由前端字典的「15 分鐘級」改為 24h，因為本系統不執行阻擋）。保留代號的處理已於決議 D-8 確認。Owner 與 SLA 的字串一律以附錄 E 黃金檔為準（全形與半形標點差異以黃金檔為準）。
>
> **本系統不執行阻擋**：`T-04`、`T-06` 只是處置建議與責任歸屬，卡片不攜帶逐筆 IOC。
>
> 本表為預設值：處置代號、Owner 與 SLA 的文字可由組態覆寫（`collector/sop.json`），**條件的順序不可變**。（組態覆寫尚未實作，現行一律是預設值；見 §5.1。）

### 6.7 評估欄位（`assessment`，皆由評鑑與既有欄位決定性導出，不推論）

| 欄位 | 規則 |
|---|---|
| `confLevel` | `cred = 1` → 高；`cred = 2 ∧ 可靠度 ∈ {A,B}` → 高；`cred = 3 ∧ 可靠度 ∈ {A,B,C}` → 中；其餘 → 低 |
| `verify` | `cred ≤ 2` → 已核實；`cred = 3` → 需人工覆核；`cred ≥ 4` → 未核實 |
| `twLevel` | 有監控名單命中 → 高；`twcert` → 高；**國別未與內文矛盾**（`victimCountry = TW`，且內文沒有中國企業字樣或有臺灣關鍵字，即 `_country_tw`）→ 高；內容涉臺 → 中；`twcert_news` → 低；含 `taiwan` 標籤 → 中；有 `sectors` → 低；其餘 → 無。【V-1：舊實作直接看 `victimCountry`，會讓被判國別矛盾的項目仍顯示「高」】 |
| `twNoteZh`、`twNoteEn` | 依第一個符合的 `twLevel` 判定列撰寫。第 4 列以同一份監控名單指出臺灣關鍵字命中的標題、摘要或受影響產品；只在串接後命中時寫「合併文字」。封存重判若原等級為中、原中英理由皆為舊版共用說明，且標題或摘要仍確實命中，保留原文。第 6 列只寫「依據 taiwan 標籤」，不得據此推論受害者國別或文字命中。「無」的理由留空（M4-31）。 |
| `action` | 依序：`R-COMPANY-VERIFY` → 「2h 內複查(不得宣告遭入侵)」；**處置代號為 `T-04` 或 `T-06` → 「建議納入日報」**【V-1】；P0 → 建議立即告警；P1 → 建議納入日報；P2 → 若 `twLevel ∈ {高,中}` 或含 `kev` 則建議納入日報，否則 `cred ≥ 3` 需交叉驗證、否則僅記錄；P3 → `cred ≥ 4` 需交叉驗證、否則僅記錄。此欄在 `assign_action` 之後計算。 |
| `srcHealth` | 來源狀態 `ok`／`derived`／無資料 → `OK`；`unconfigured` → `Not configured`；其餘 → `Error` |

### 6.8 KPI 事件分類（`event_kinds`）與計數

**分類**（回傳 KPI 類別集合）：

1. 含 `vuln` → 空集合（產品有漏洞 ≠ 公司遭駭）。
2. 無 `sectors` 且無監控名單命中 → 空集合（臺灣但非監控產業的事件仍顯示於臺灣／暗網分頁，不計 KPI）。
3. `confidence = unverified` 或 `unverifiedClaim` 為真 → `["unverified"]`（獨立計數，不混入其他 KPI；雙聚合器 D3 也在此，不得計入遭駭事件）。
4. 非 `is_incident` → 空集合。
5. 含 `ransom`／`leak` → 加入 `ransomLeak`。
6. 依受害公司與產業關鍵字，把所屬監控群組的 `kpiKey` 加入集合（預設資料集：`big5`→`big5`、`semiconductor`→`semi`、`electronics`→`ems`）。
7. 若群組 A 的 `suppressKeywordOnly` 含群組 B，且受害公司中有 A 的公司、卻沒有 B 的公司 → 移除只由產業關鍵字帶入的 B（預設資料集：電子五哥事件不重複計入電子製造）。【C：泛化自既有的寫死規則】

**計數**：
- 視窗：今天往回 29 天，共 30 天（`KPI_WINDOW_DAYS = 30`）；未來日期事件不計；與走勢圖同一組天數。
- 「件」：同一組監控公司、同一 KPI 類別，距該件**首則**報導 7 天內的多則報導併為一件（`INCIDENT_MERGE_DAYS`）；無監控公司（僅產業命中）者各自計件。
- `unverified`：同一公司被**不同集團**宣稱是不同宣稱；同一公司的宣稱依「集團＋時間窗」判定是否為同一宣稱；無 `group` 欄位的舊紀錄各自計件；`group` 空字串＝新聞認不出集團，可與窗內任一集團合併。
- 同日先依正規化集團名稱升冪處理具名宣稱，再處理未具名宣稱。公司與類別依集合比對。整批先排除被併入的 id，本輪仍獨立的主卡優先於舊封存合併關係，封存互併成環時保留最小 id。
- 走勢：每件記在其首則報導日。
- 重判後不再構成事件者，必須自 `history.events` 移除；事件資格一律以 `event_kinds` 為單一判準，不得再以標題字樣二次清除。

### 6.9 升降級與 NEW

- 順位：優先序 `P3 < P2 < P1 < P0`；信心 `unverified < credible < confirmed`。以（優先序, 信心）元組比較：變大 → `ESCALATED`；變小 → `DE-ESCALATED`；相同 → `ONGOING`。
- 比較基準：先看上一輪 `latest.json`；上一輪沒有該 id 者，改與**封存的最後判定**比較；兩者都沒有才是 `transitionStatus = NEW`。
- `transition.changedAt`：變化時為本輪時間；`ONGOING` 沿用上一次實質變更時間（缺則以本輪立基，避免 `null` 傳播）。
- `isNew`（流量，非存量）：該 id 不在（封存 ∪ 上一輪）已知集合內，且已知集合非空。來源失敗一輪、暗網顯示上限截掉的宣稱回來時**不得**整批判 `NEW`。`isNew` 只用於主儀表板項目。
- `newCounts` 只計入顯示清單內的項目。

### 6.10 去重與合併

- 去重鍵：（正規化後非通用網址）、（CVE，僅限 `cisa_kev`／`euvd`／`nvd`）、（來源＋正規化標題，且日期距主項目（首則）在 `incidentMergeDays`（7）天內；日期讀不到者不用標題鍵）。網址正規化忽略協定、`www.`、主機大小寫、結尾斜線、片段與**追蹤參數**（名稱以 `utm_` 開頭者,以及 `fbclid`、`gclid`、`dclid`、`msclkid`、`mc_cid`、`mc_eid`、`igshid`；名稱不分大小寫）,其餘查詢字串（順序、重複、編碼照原樣；空的片段略去）與路徑大小寫保留。查詢字串只以 `&` 切開、參數名稱不解碼：以 `;` 分隔或名稱經過編碼的追蹤參數認不出來,會保留（只會漏合併,不會誤合併）；標題正規化為小寫、非文字字元轉空白。被併入者的鍵也指向主項目（遞移）。
- 保留優先來源：`cisa_kev` > `euvd` > `nvd` > `twcert` > `psirt_msrc` > `psirt_fortinet` > `cisa_ics`；不在表裡的來源同級，先出現者保留。輸出維持原順序。
- 被併入者：其 `sources` 併入主項目（名稱與網址都相同才視為同一筆）；`tags`、`sourceTags` 取聯集（被併入者的非衍生標籤進 `sourceTags`）；其 id 與自身的 `mergedIds` 記入主項目的 `mergedIds`（確認清單的 `match.id`、升降級與 `isNew` 的比較基準、歷史事件、封存重判都把 `mergedIds` 當主項目的別名：被併入者不另成 NEW、不另計一件；封存合併時取聯集）；**不增加** `corroboration`（同一事實被多方收錄 ≠ 獨立佐證）；缺漏欄位（`cvss`、`epss`、`kevDueDate`、`assets`、`cve` 等）從被併入者補入。
- 併入造成標籤改變（如 `exploited`、`ransom`）者，必須重判；實作上有任何併入的主項目一律先剝衍生標籤再重判，結果與直接以合併後內容判定相同（AC-D03）。
- 通用網址（`ransomlook.io/recent`、`ransomware.live` 首頁）不得作為合併鍵。
- 同一來源重複列出同一宣稱時由該來源併成一筆：Ransomware.live 的最新清單保留日期較新者（重新上架的宣稱仍在視窗內；被併掉的那筆有國別而保留者沒有時補上），RansomLook 保留先列出者。
- 去重之後、寫出之前另有最後一道保護：項目 id 不得重複，重複時只留第一筆並記警示（`duplicate-id:`）。它不取代各來源自己的去重；提交資料契約遇到重複 id 會讓資料 PR 的驗證失敗而使收集停擺。

### 6.11 保留機制

監控名單廠商的**產品漏洞**（`vuln` ∧ 有 `matchedCompanies`），若滾出來源視窗，自上一輪與封存延續保留 30 天（`carryDays`）；延續前必須先以現行規則重判（重判副本不得改動上一輪項目，因其為升降級比較基準），且只有被加回 `latest.json` 者的確認命中計入本輪；重判失敗的候選不延續並警示（INV-16）。

### 6.12 暗網顯示上限與降噪

- 顯示清單的暗網項目上限 60 筆；其餘仍進封存、歷史、先制簡報。
- 暗網頁預設只顯示「臺灣或監控名單相關」，可切換全部。

### 6.13 規則變更紀律【C】

適用範圍：任何改變 §5.6（確認清單套用規則）、§6.4（Admiralty 表）、§6.5（優先序規則表）、§6.6（處置對映）、§6.7（評估欄位）、§6.8（KPI 分類）、§6.9（升降級）、§6.10（去重與合併，`collector/dedupe.py`；不在黃金檔內）的變更。以上各表**全部**由黃金檔（附錄 E）機械保護（決議 V-3）。監控名單與比對規則（§5.8，`collector/watchlist.json`、`collector/watchlist.py`）的變更同樣要附三節與回放差異報告，但不在黃金檔內，不遞增 `rulesVersion`（決議 M2-Q5、M2-Q6）。

判定層檔案的清單是 `collector/rule_discipline.py` 的 `JUDGMENT_FILES`，判準有二（M2 第 23 張）：（1）**回放工具會載入的模組**——改了就可能在輸入不變時改變回放結果，包括實作上列各表的模組，以及它們依賴的封存重判（§7.2，`rejudge.py`）、遮蔽與宣稱 id 的正規化（§10.3、§6.1，`pii.py`、`ids.py`）、日期解析（`dates.py`）與來源帳（§5.9，`source_ledger.py`）；以測試實際執行回放的匯入來核對，載入的模組必須在清單內，或列入 `REPLAY_LOADED_EXEMPT` 並寫明理由（目前只有不參與判定的 `write_gate.py`、`public_gate.py`）。（2）**回放量不到、但直接改變判定輸入的模組**：KEV 勒索旗標翻轉（`kev_flags.py`）、跨來源去重（`dedupe.py`）、雙聚合器交叉（§7.3，`darkweb_cross.py`，決定 `corroboration`）、EPSS 富化（§7.1 第 8 步，`epss.py`，決定 `R-EPSS-HIGH` 的輸入）；改它們同樣要附三節，兩行計數照實填。不列入者：`id_migration.py`（只搬動 id，不產生判定）、`news_rss.py` 與 `source_contract.py`（收集層，決定收不收而不是怎麼判）、`archive.py`（儲存層）、`pipeline.py`（編排）。

- **一律經 PR**。說明內文（body）必須有三節：「變更內容」「還原方式」「連帶影響的項目」，並附**回放差異報告**。
- **回放差異報告由工具產生**（決議 V-2）：同一批輸入分別跑舊、新兩版判定層，逐項列出差異。欄位涵蓋判定層全部輸出：`priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`（含 `twNote*`）、`transitionStatus`，另列 KPI 鍵的數值差異。CI 核對說明內文所附的差異筆數等於工具實際輸出的筆數，KPI 差異筆數（以基準參照的封存回放）亦同（AC-C09）。
- **擁有者可自行合併**，不要求第二人核准（決議 6）；但驗證 check 必須通過，其中含說明內文檢查（AC-C01、AC-C09）、規則表黃金檔（AC-C03、AC-C07、AC-C08）與黃金檔驅動測試（AC-C05、AC-C06）。
- **提案與實施分開**：同一個 PR 不得同時「新增規則」與「為單一項目破例」。不得為單一項目逐卡改規則；唯一逐卡機制是確認清單。
- **`rulesVersion`**：版本字串（`YYYY-MM-DD` 加可選字母）寫入 `latest.json` 頂層。規則以**宣告式資料表**定義（順序、代號、優先序、條件說明、參數；條件函式另掛），黃金檔 `tests/golden/rules-table.json` 由該資料表序列化（不含函式），內容見附錄 E。版本與黃金檔的關係：程式內版本必須等於黃金檔版本；PR 相對 `main` 改動了黃金檔內容就必須遞增版本，反之遞增版本也必須有內容變更（AC-C03、AC-C08）。
- 封存每輪以現行規則重判，因此規則變更會改寫封存的判定欄位。這是已知行為，回放報告必須列出此影響。

---

## 7. 收集流程與狀態更新【A】

### 7.1 主流程（`main()` 順序，不得任意調換）

0. **載入私有輸入**（確認清單、來源帳；檔案缺失或 JSON 損毀 → 整輪中止，INV-50）。監控名單檔讀不了或解析不了同樣整輪中止：以空的名單判定會把所有項目判錯。
1. 設定整輪期限。
2. **封存個資清理**（任何封存讀取之前）；失敗只記 `privacy` 警示，不中止。實作上要先讀到內容才能判斷，所以緊接在封存與歷史讀回之後、id 遷移與任何判定之前：既有封存中以現行規則還會被遮到的月份，本輪一併經寫檔出口重寫（遮蔽仍只發生在寫檔出口，決議 N-7；已乾淨的月份不重寫）；歷史事件的標題在讀回時重新清理個資樣式。清不了的封存紀錄於寫出時丟棄，另記一條以 `privacy:` 開頭的警示（與遮蔽失敗的丟棄計數指同一批紀錄）。
3. 讀上一輪項目；清理其個資；讀歷史（損毀 → 中止整輪）；清理歷史個資。「損毀」含讀不到內容的情況（非 UTF-8 位元組、讀取錯誤、巢狀過深）：上一輪 `latest.json` 視為沒有上一輪並警示；歷史檔中止整輪；KEV 旗標快照視同首次執行（§6.5.1）；某月封存標為讀不了、本輪不改寫。任何一種都不得以未處理的例外使整輪崩潰。
4. 建立 id 別名表；遷移上一輪、封存與歷史的宣稱 id（集團名正規化）。實作上在第 5 步讀封存之後執行（要遷移封存須先讀到它），仍在封存的最後判定、升降級與 `isNew` 之前（§6.1；M2 第 13 張）；讀不了的月份不遷移，修復後下一輪才遷。
5. 讀封存（`archive_before`，120 天）。
6. 收集：**關鍵來源先抓**（M4 第 01 張；來源一個接一個抓,整輪預算不夠時被略過的是排在後面的,必須是非關鍵來源）。關鍵來源：KEV → KEV 勒索旗標翻轉 → `twcert` → NVD → Ransomware.live → RansomLook → **雙聚合器交叉**（EPSS 富化在判定之前另行執行）；其後是非關鍵來源：`twcert_news` → `cisa_ics` → PSIRT → EUVD → `greynoise`（只回報組態狀態，M4 第 11 張；排在 RSS 群之前：沒有金鑰時不發請求，非關鍵來源全部不回應時也不會和鏡像來源一起被略過。有金鑰而 GreyNoise 不回應時，金絲雀查詢最多用掉它的 60 秒預算，略過線可能前推到非鏡像來源）→ RSS 群（只靠 Google News 鏡像的六個排最後）→ ThreatFox／OTX（有金鑰時；收集**尚未實作**，待 M4 第 10 張，目前只在第 7 步記健康列）。來源健康表照收集順序列出。原順序（`twcert_news`、`cisa_ics`、PSIRT 排在聚合器之前）沿自現行系統,M4 第 01 張改。
7. 其餘固定健康列：`threatfox`、`otx` 固定記 `unconfigured`（收集尚未實作，有金鑰也一樣，M4 第 10 張；`greynoise` 已改在第 6 步回報，M4 第 11 張）；`community` 記 `derived`。範圍外的來源（§0）不列入健康表。實作上 `threatfox`、`otx` 兩列在第 8 步 EPSS 富化之後、判定讀健康狀態（第 12 步）之前才記；`community` 在第 14 步去重之後才記（它的筆數要與寫出的清單一致），晚於第 12 步讀健康狀態，但沒有項目的 `sourceKey` 是 `community`，判定不受影響；兩者都在計算來源新鮮度與寫出健康表之前。
8. **EPSS 富化**（所有帶 CVE 的項目，須在判定前）。GreyNoise 富化未實作（§4.2）。EPSS 是關鍵來源,但要先知道本輪有哪些 CVE,只能排在所有來源之後——所以**替它保留預算**（M4 第 06 張,擁有者裁示）：整輪剩餘時間不超過 EPSS 的預算（90 秒,`ENRICH_RESERVE_SEC`）時,後面的**非關鍵**來源直接略過（健康表記「整輪時間預算只剩保留給富化的部分」）,非關鍵來源自己的抓取也不得用到這段時間；關鍵來源不受限。`fetch-slow` 警示在富化之後才結算。
9. 記錄 `sourceTags`；以網址穩定 id；暗網項目延續佐證證據。
10. 以先前已知日期回填無日期項目。
11. 建立判定脈絡（確認清單與來源帳於此併入）。
12. `finalize` 全部項目。
13. 保留機制（§6.11）。
14. 去重（§6.10）。
15. 升降級（§6.9）。
16. 排序：先依日期新→舊，再依（優先序, −監控名單命中數, 臺灣相關優先）穩定排序。
17. 計算 `isNew`；更新封存（寫回本輪合併、重判、id 遷移或個資清理過的月份；遷移本身在第 4 步）；暗網截斷（§6.12）。實作上 `isNew` 在第 15 步之後、第 16 步排序之前算：它只看 id，與排序無關。
18. 持久化必要別名（歷史 id 已在第 4 步遷移）；重驗歷史事件；標記來源新鮮度；更新歷史事件；計算 KPI 與走勢；追加 `runs`（保留 180）。寫檔前以顯示卡片驗證優先序、可信度及新增數，以完整本輪卡片驗證事件紀錄，以歷史事件驗證逐日走勢、KPI 及同輪摘要與來源統計。第 17 步的封存寫入延至核對通過後執行，仍為第一個寫檔步驟。統計不符時整輪中止，結束碼 2，不寫檔。
19. 寫 `latest.json`。
20. 先制簡報更新（M5；失敗 → `preempt` 警示，檔案維持上一輪）。
21. 寫 `history.json`、`state/kev-ransom-flags.json`（監控名單不另寫檔，前端讀 `latest.json` 的 `watchlistMeta`，§5.8）。
22. 確認清單診斷寫入 `state/confirmation-diagnostics.json`：`unmatched`（有效確認一輪下來未命中任何項目）、`auditIncomplete`（撤回缺 `retracted_reason` 或有效的 `retracted_at`，含無法指認對象的撤回列）、`legacyIds`（仍以舊 id 登錄，附現行 id）；不含 `note`、撤回理由與證據網址。由看門狗開 `confirmation-review` 單（§11）；**不得**寫入任何 `docs/` 檔案。接著寫來源回 HTML 的指紋（`state/source-diagnostics.json`：抓取層每次判定為 HTML 就留一份，含換標頭後成功的那次之前的嘗試；沒有時寫空清單；**不得**寫入任何 `docs/` 檔案，健康列不因此多任何欄位），再寫來源帳自動欄位（`state/source-ledger-auto.json`，§5.9；內容在第 17 步寫檔之前就算好）。
23. **最後**寫 `run-status.json`（先制簡報等元件都跑完，警示才完整）。

### 7.2 封存

- 以月份分檔；每輪對 120 天內項目**以現行規則重判並回寫判定欄位**（`tags`、`sourceTags`、`matchedCompanies`、`sectors`、`priority`、`priorityRule`…）。
- 合併同 id 紀錄時：`firstSeen` 取最早、`lastSeen` 取最晚、來源合併、佐證數取歷史最大值。
- `archive/index.json`：`{months:[{month,count}], updatedAt}`。
- 歷史會補回規則修正後才認得的事件（120 天保留期內）。
- **暗網項目例外**（決議 N-7）：封存內的暗網項目只剩遮罩後的受害者名稱，無法對監控名單重新比對；重判時沿用已寫入的 `matchedCompanies`、`sectors` 與依其導出的欄位，以及由文字關鍵字判出、遮罩後無從重算的衍生標籤（`taiwan`、`msft`、`ot`），其餘判定欄位照常重算（§10.3）。

### 7.3 雙聚合器交叉（`cross_verify_darkweb`）

- 同一宣稱同時出現在兩個聚合器 → `corroboration = 2`，來源合併。
- 只出現在任一聚合器者以單源未核實保留；其中一方當輪失敗時不得遺漏。宣稱 id 相同但日期差超過 `aggregatorDateToleranceDays` 者不算「只出現在任一聚合器」：依 §6.3 仍是同一宣稱，只留一張卡（主卡為 Ransomware.live），兩筆不互相佐證、佐證數不因此成為 2；歷史佐證的沿用仍照下一點（M4 第 22 張）。
- 宣稱日期早於某聚合器本輪清單涵蓋期時，其缺席視為**未知**（非「沒有」）：佐證數沿用上一輪與封存的歷史最大值、來源合併，不會因清單輪替掉回 D4。
- 交叉比對整體失敗 → 保留 Ransomware.live 單源結果並記警示。
- 任一聚合器的敗筆單筆處理，不得使整批失敗。

### 7.4 提交與發布

**收集 job**（只有 `contents: read`；執行解析外部 feed 的程式）

1. 測試與編譯檢查（單元測試、`py_compile`、`node --check`、煙霧測試）。測試只用固定資料，**不得使用任何機密**（INV-53）。
2. 收集與公開守門（§10.1 檢查 1–4、6）。
3. 守門通過才把 `docs/data/`、`state/` 上傳為工作流程產物，交給提交 job；**排除來源帳的人工檔**（`state/source-ledger-manual.json`，§5.9：它只由分析師經 PR 改）。

**提交 job**（`needs: collect`；只有它持 `contents`、`pull-requests`、`actions` 寫入；不執行解析外部 feed 的程式）

1. 取 `main` 最新內容，下載本輪產物蓋上 `docs/data/`、`state/`；之後把來源帳的人工檔換回 `main` 的版本（提交腳本在提交前再換回一次；`main` 沒有就移除）。
2. 公開守門（§10.1 檢查 1–4、6）——**必須在提交之前**；`main` 可能在收集期間改變，私有比對要重做。接著是**封存下限保護**（`collector/commit_guard.py`）：`main` 上現有、尚未到期的封存月份檔（到期判準同收集端，時間取本輪 `generatedAt`；基準是月份檔本身，不是索引），本輪產物都必須有；缺了或無法判定即失敗、不提交。產物若少了封存目錄或月份，第 1 步清掉的封存會被當成刪除提交，這一步擋的就是它。只檢查月份，不檢查筆數。
3. 提交 `docs/data/`、`state/`；無變更則結束。
4. 走 §3.4 的 PR 流程（`main`）；對齊最新 `main` 發生 rebase 衝突時不自動解決，重試用盡即失敗並保留分支。驗證被取消時照 §3.4 改等較新的那輪（上限是每次嘗試 2 輪，重試的下一次嘗試重新計數；只有「被取消」會跟，其他非通過的結論照常失敗）；跟不到即以「被取消」的原因代碼失敗並保留 PR（第 7 點）。最壞時間：每等一輪最多約 17 分鐘（找執行約 5 分鐘、驗證逾時 10 分鐘、定案約 2 分鐘），跟滿 2 輪會超過本 job 的 45 分鐘時限；實務上較新那輪在舊的被取消時已排入、第一次查就找到，不另加總時間上限。
5. 資料 PR **確實合併**後，以 `workflow_dispatch` 觸發 `deploy-pages.yml`（`gh workflow run deploy-pages.yml --ref main`，需 `actions: write`）；觸發失敗只警示，不使提交 job 失敗（INV-54）。
6. 合併後清掉先前失敗留下的資料 PR 與分支（只認 `intel/collect-<run>-<attempt>`；本輪已含完整的樹，舊的保留資料不再需要）；清理失敗只警示。
7. 每個失敗出口把原因代碼、保留資料的 PR 與分支寫成 job 輸出，交給告警 job（§11）。

**告警 job**（`needs: [collect, commit]`、`if: always()`、只在 `main`；只有 `contents: read`、`issues: write`）

1. 以兩個 job 的結果、各步驟的結果與提交 job 的輸出判定（`collector/alert_state.py`，純函式）：任一失敗或逾時 → 開或更新 `collector-failure` 單；兩個都成功 → 關單。
2. 排隊中被較新的排程取代的執行整輪不會開始，這個 job 也不會執行，所以不開單（AC-O06）。整輪連一個 job 都沒啟動時同樣不會有告警，由站台看門狗與外部存活回報補（§11）。

**發布 job（`deploy-pages.yml`。提交 job 在資料 PR 確實合併後以 `workflow_dispatch` 觸發：`GITHUB_TOKEN` 的推送不會觸發其他工作流程的 `push`，但它觸發的 `workflow_dispatch` 一律會建立執行；沒有資料變更就不觸發，觸發失敗只警示。`docs/` 或發布相關檔案的推送也會獨立觸發）**

1. 取 `main` 最新內容 → 重驗前端（`tests/test_frontend.py`：`node --check`、煙霧測試、內容安全政策；失敗即不部署,站台維持上一份、不送存活回報、開 `deploy-quality` 單。煙霧測試會讀 `main` 上的 `docs/data/latest.json`：某一輪的資料若讓繪製的安全檢查失敗,部署同樣會被擋下——這是刻意的）→ 公開守門（檢查 1–4、6）。**每次都從 `main` 取最新**，不沿用 collect 當下的產物，避免站台倒退。
2. 交給發布器（現行 `pages-artifact`）：artifact 只含 `docs/`，上傳前列出內容並確認等於守門通過的樹。與手動發布共用 `pages` 併發群組。
3. 部署後核對（檢查 5）：以 HTTPS 取公開站台 `latest.json`，其 `generatedAt` 必須等於剛部署者（最多等 10 分鐘；Pages 有建置延遲）。逾時只警示並開 `data-quality` 單，不使 job 失敗。核對結果寫成 job 輸出，由同一個工作流程的 `alert` job 開單與關單（§11）；部署失敗時同樣開單。
   M4-38 在時間核對成功後，以部署時守門清單核對公開首頁、app.js、style.css、latest.json、history.json、run-status.json，驗算統計並以 Chrome 比對總覽 KPI、OT 卡片 id 及來源狀態。失敗重試一次，若仍不符則 verify 失敗，交由 deploy-quality 告警。原時間逾時維持警示，來源品質問題由 watchdog 處理。驗收摘要與 acceptance.json 由唯讀 verify 工作保存，包含部署提交、時間、檔案指紋、KPI、來源及異常。
4. 外部存活回報（§11、決議 D-5）：**部署成功後**才向 healthchecks.io 回報，部署失敗或被取消不回報（AC-O10）；URL 從標準輸入交給 `curl`；ping 失敗只警示，不使 job 失敗；未設定 `HEALTHCHECK_PING_URL` 時略過並警示。

部署失敗不得使資料提交失敗（INV-54）。

---

## 8. 衍生產出

### 8.1 先制簡報【B】（M5）

由當期範圍內已核實情資**決定性**編譯，無 LLM 參與；有日報與週報兩種期間。

- 結構：Gartner 3D（Deny／Deceive／Disrupt）＋ CTEM／PEM，八段式 SOC 簡報。
- 當期範圍一律以**項目日期**判定；非 leak-site 項目另須「本輪首次觀測」才進視窗。
- 未核實的 leak-site 與媒體轉述宣稱只列入「待釐清」。
- 風險等級只計入**監控名單或臺灣相關**的未核實宣稱。
- 勒索集團活躍度依正規化集團名統計貼文數，並標明為未核實宣稱。
- 沒有 CMDB／ASM 證據時只要求盤點，**不得**宣稱企業已有或逾期資產。
- 輸出欄位：`period`、`periodLabel`、`windowStart`／`windowEnd`、`risk`／`riskReason`、`scopeNote`、`counts{scoped,p0,kevRansom,overdue,overdueBenchmark,twRelated,unverified,unverifiedRelevant}`、`execSummary[]`…

### 8.2 每月人工評鑑（已移出範圍）

決議 D-4：不實作。分層抽樣、人工標註、加權精確率／召回率與 `evaluation-pending` 告警全部移出，見 §8.3。品質把關改靠回放驗收（§13.11）、固定資料測試與規則變更紀律（§6.13）。

### 8.3 範圍外與接縫

**範圍外（另立專案）**

| 原功能 | 原檔案 | 重製版處置 |
|---|---|---|
| PCS 先制預警引擎 | `pcs.py`、`pcs_config.json`、`state/pcs-state-v3.json`、`docs/data/pcs*` | 不實作；前端「🧪 實驗性」分頁、`PCS-PUB-*` 報告 id、PCS 落後示警全部移除 |
| 實驗 II 每日日報與機械查核 | `expii_*`、`reports/`、AI 排程 | 不實作；`TLP:AMBER` 資料路徑、P1 層級與名額規則、`RULES_VERSIONS` 版本機制、易位歸因全部移出 |
| 企業脈絡 | `pcs_config.json` | 不實作；沒有企業資產脈絡，全球優先序不表示本企業暴露 |
| OSV／GHSA 供應鏈查詢 | `collect_osv` | 不實作（依賴企業 SBOM 脈絡） |
| 每月人工評鑑 | `evaluate.py`、`evaluation/`、`evaluation-pending` 告警 | 不實作（決議 D-4）；分層樣本、盲標流程、加權統計、`evaluation-latest.json` 全部移出 |
| Shadowserver、X 帳號監控 | — | 不列入健康表 |

**接縫（今日不實作，但設計時必須不堵死）**

- **S-a 資料契約穩定**：項目欄位（§5.2）、`latest.json`、月封存、`run-status.json` 皆有 `schemaVersion`；結構不相容變更必須遞增。
- **S-b 單向**：後續專案只能**讀**本系統的公開資料，或在自己的私有儲存庫運作；不得回寫本系統的儲存庫或站台。
- **S-c 命名不衝突**：全球優先序（P0–P3）語意不變；後續專案若有自己的優先序，須明確命名，避免「單說 P1」的歧義（既有術語表已指出此問題）。
- **S-d 保留欄位**：`kevRansomFlip`、`unverifiedClaim`、`claimGroup`、`admiraltyBasis` 等供下游使用的欄位維持穩定。
- **S-e 封存可供日後抽樣**：月封存中的 `priority`、`priorityRule`、`admiralty`、`transition` 維持穩定，使日後若恢復人工評鑑，不需要改動本系統。

---

## 9. 前端需求【B】

### 9.1 分頁（以 URL hash 切換）

| `id` | 內容 |
|---|---|
| `overview` | 值班分析師橫幅、營運概況、分區磚、最新高風險 |
| `p1` | P0／P1 清單（導覽徽章顯示件數）；P1 分三段，`R-KEV` 期限已過的收在預設收合的群組（F-17） |
| `tw` | 臺灣專區 |
| `ot` | OT／ICS 官方預警與研究資源＋清單 |
| `dark` | 暗網（預設只顯示臺灣或監控名單相關，可切換全部） |
| `msft` | 微軟專區 |
| `sector` | 監控群組總覽（預設資料集即電子業）：各群組 KPI、30 日走勢、監控範圍、勒索面板、各子產業清單、監控名單廠商產品漏洞 |
| `preempt` | 先制簡報（日／週，日期選擇，可列印；M5） |
| `archive` | 封存（月份、搜尋、優先序與信心篩選） |
| `sources` | 來源健康、排程資訊、Admiralty 說明、方法論 |

**封存分頁的搜尋**（M2 第 21 張）：

- **範圍**：只搜選定的月份；與優先序、信心篩選同時生效。換月份、切換語言、輪詢到新資料時關鍵字保留。
- **比對**：關鍵字以空白（含全形空白）切成詞，**全部符合**才列出；不分大小寫，全形英數視同半形（NFKC）；只取前 100 個字。
- **比對的欄位**：只有卡片上看得到的文字——標題、摘要、CVE、受影響產品（`assets`）、集團、監控名單公司的中英名、來源名稱、標籤。`id`、來源代號、網址、負責單位、產業與國別代號不比對。受害者名稱在封存裡是遮蔽後的代號（§10.3），搜尋查不到真實名稱。
- **關鍵字不離開頁面的記憶體**：不進網址、不進 `localStorage`、**不寫進 HTML**（搜尋框的 HTML 不帶 `value`，重繪後以 DOM 屬性放回）。重新整理即清空。
- **打字時只改寫筆數與結果區**，搜尋框的節點不動，輸入法組字不被打斷；筆數以 `textContent` 寫入，結果區是繪製器已跳脫的輸出（F-9）。`app.js` 寫入 `innerHTML` 的地方因此是兩處：整頁重繪與結果區。
- **白名單**：`input` 只有搜尋框一處，屬性值都是固定字串（`type`、`placeholder`、`maxlength`、`autocomplete`、`aria-label`）；不放寬 `value`、`form` 及其他表單元件。
- **可及性與列印**（F-10）：搜尋框有中英的可及名稱，鍵盤可及；筆數段落為 `aria-live="polite"`。列印時只有下了關鍵字才印出搜尋框。

### 9.2 必備行為

| # | 要求 |
|---|---|
| F-1 | 每 5 分鐘重抓 `latest.json`；所有 JSON 請求都是條件式請求（`cache: 'no-cache'`，每次向伺服器確認，沒變時回 304、不重傳本文；M4 第 24 張）；僅在 `generatedAt` 換算後晚於目前輪次時換資料並重繪；同一時刻的不同時區寫法視為同輪，較早者算更新失敗。換輪時**保留**分頁、篩選、捲動位置。輪詢首次失敗即顯示更新警示，保留最後有效資料；取得同輪或更新的有效資料時解除警示；尚未載入成功時的輪詢等同重試；請求進行中不另發請求；分頁回到前景或網路恢復時立刻補一次。資料沒變的重繪（燈號改變、`run-status` 到達）另保留已展開的 Admiralty 依據 |
| F-2 | 燈號依新鮮度顯示 `LIVE`／`STALE`／`OFFLINE`（依 `generatedAt` 與逾時門檻，不得寫死 LIVE）。門檻讀 `latest.json` 的 `staleAfterHours`（§5.3），**超過**才算 `STALE`；`STALE` 時頁首另有橫幅寫明已幾小時沒有更新（每個分頁可見）。`OFFLINE`：瀏覽器回報離線，或連續 2 次輪詢失敗（含站台回應不是合格的資料）。門檻或時間缺漏、解析不了時顯示「無法判斷」，不得顯示 `LIVE`。燈號有文字與圖示，不只靠顏色；資料沒變但放到超過門檻時，下一次輪詢即更新燈號 |
| F-3 | 主資料載入失敗：頁首顯示錯誤並可重試；隱藏依賴主資料的區塊，不顯示空殼；失敗的月封存不得被快取。「失敗」含：HTTP 非 2xx、連線錯誤、非 JSON、**請求 15 秒內沒有開始回應，或回應開始後 60 秒內沒有讀完**（到期即中斷，瀏覽器不支援中斷時只計時；逾時後才回來的結果不採用）、主資料缺少有效的 v1 核心欄位（`schemaVersion` 為 1、`generatedAt` 是帶時區的合法日期時間、`rulesVersion` 為非空白字串、`items` 和 `health` 為陣列、`prioCounts`、`confCounts`、`newCounts` 與 `kpis` 含基本鍵且各值為非負安全整數）。允許合法零筆及單張卡片容錯；主資料的請求進行中，重複的重試不另發請求 |
| F-4 | `run-status.json` 僅在 `generatedAt` 與 `latest.json` 相同時採用；在來源健康分頁顯示關鍵來源錯誤、逾 stale 門檻項目與警示（`criticalErrors`、`criticalStale`、`warnings`）。抓不到、對不上或形狀不對（三個清單缺一、不是陣列、含非字串）時整段不顯示，不算錯誤；不得把看不懂的內容顯示成「沒有降級或警示」 |
| F-5 | （保留編號；原 PCS 落後示警隨 PCS 移出範圍，見 §0） |
| F-6 | 中英雙語切換（先制簡報與健康表備註僅中文）；所有時間顯示臺北時區 |
| F-7 | 每張卡顯示：優先序＋規則代號、信心三色（已證實＝綠實線、可能＝黃、未核實＝洋紅虛線，各附獨立圖示，不得只靠顏色）、Admiralty 晶片（桌面 hover、手機點擊可查看兩軸依據）、證據來源與佐證數、升降級標示、處置建議／Owner／SLA、EPSS 的 probability＋`score_date`＋模型版本 |
| F-7a | 主清單與封存卡片依目前語言顯示後端的臺灣相關性等級與理由。等級非高、中、低，或對應語言理由缺漏時略過。舊版第 4、6 列共用的說明只提示無法區分文字與標籤，不依卡片自行重判（M4-31）。 |
| F-7b | 主清單與封存依後端優先序及規則代號的組合顯示中英文依據，無對應時只保留原值。共用 SOP 不推定資產暴露或受害，IOC 處置明示系統未執行封鎖。 |
| F-8 | `🔥` 只用於已獨立確認的 P0 勒索事件；`P1` 待驗證宣稱照樣置頂但標「待驗證」，不以 `🔥` 強調 |
| F-9 | 所有來自資料的字串必須**跳脫**後才進 DOM（煙霧測試須含惡意字串案例） |
| F-10 | 行動裝置版面（底部導覽需有完整可及名稱）、列印／PDF 可讀、尊重「減少動態效果」設定。換頁與重繪後保留鍵盤焦點：換頁時依連結的 `href` 放回同一個位置（同一個 `href` 出現多次時放回第幾個；在導覽換頁後落在新的目前分頁項目），找不到（如上一頁／下一頁）移到主內容 `#view`；輪詢重繪放回同一個連結或按鈕（`href`，或第一個 class 與 `data-*` 相同），找不到就不搬動；換頁與重繪時移動焦點不捲動（F-1；M4 第 25 張） |
| F-11 | 存取 `localStorage` 可能丟例外（隱私模式、沙箱），不得因此使整支腳本停擺 |
| F-12 | 「立即巡檢」只在瀏覽器端直連**允許 CORS** 的公開來源，不使用公共代理；結果不併入正式資料、KPI 或優先序 |
| F-13 | 必須提供值班分析師（吉祥物）輪值，純屬裝飾：7 位，每次載入換下一位，首次造訪隨機起點，進度記在 `localStorage`，無可用儲存時仍須正常運作；副值班為輪值序的下一位。不得影響任何資料呈現；圖片缺漏時版面仍須正常 |
| F-14 | 免責聲明常駐：leak site 宣稱不代表事實，未核實情資不應直接觸發處置動作 |
| F-15 | 群組分頁的名稱、KPI 標籤、子產業標籤一律讀取 `watchlistMeta`，不得寫死「電子五哥」等字樣；監控群組數量不同時版面仍須正常（§5.8） |
| F-16 | 頁面以 `<meta http-equiv="Content-Security-Policy">` 宣告內容安全政策：`default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'`。只允許同源的指令碼、樣式、圖片與資料請求；**不得**出現行內指令碼、行內樣式、事件屬性、由字串執行程式或動態載入指令碼／樣式（否則會被自己的政策擋下）。以 `<meta>` 設定的政策管不到「被別的網站內嵌」（`frame-ancestors` 只能由回應標頭設定,GitHub Pages 設不了） |
| F-17 | 「P0/P1 情資」頁的 P1 分三段呈現（M4 第 43 張；**只改呈現，不改優先序**）：`priorityRule` 不是 `R-KEV` 的 P1 → `R-KEV` 且 CISA 期限（`kevDueDate`）未到（含當天）或本輪新增（`isNew`）的，前面標「期限未到或本輪新增（張數）」→ 其餘 `R-KEV` 收在預設收合的群組「其餘 KEV（張數）」。各段內的順序不變；P1 標題仍是總張數；導覽徽章與總覽計數不變；P0 不受影響。總覽的「最新高風險」用同一個順序。「今天」取資料的 `generatedAt` 換成臺北日期，不讀瀏覽器時鐘；期限缺漏或格式不對、`generatedAt` 讀不懂時歸「其餘」。群組標題必須寫明期限是 CISA 對美國聯邦機關訂的，不表示讀者的單位有這些資產或已逾期（INV-14）。群組的開合：同一份資料重繪與切換語言時保留，換了新資料回到收合，列印時展開、印完關回 |

---

## 10. 發布與機密邊界

### 10.1 公開守門（原「TLP 閘門」）【C】

守門對象是 `docs/` 發布樹。單庫架構下，邊界靠兩件事：**部署 artifact 只含 `docs/`**（§3.5 R-1），以及**發布前守門**（本節）。

| # | 檢查 | 時機 |
|---|---|---|
| 1 | **路徑白名單**：`docs/` 只含 `index.html`、`style.css`、`app.js`、`assets/**`、`data/**`，且 `data/` 的檔名符合已知模式；**任何點開頭的檔案或目錄一律失敗**（含 `.nojekyll`） | 收集 job 與提交 job（提交前）、發布 job（發布前） |
| 2 | **鍵名白名單**：`run-status.json` 只能有已知鍵 | 同上 |
| 3 | **標記掃描**：以 Unicode NFKC 正規化、解 HTML 實體、JS 跳脫、URL 跳脫（`%XX`；`+` 不當空白）與 CSS 跳脫（`\` 加 1–6 位十六進位，或 `\` 加非十六進位字元），並折疊同形字母（西里爾、希臘、小型大寫中長得像拉丁字母者；**不**折疊數字與 leet 寫法），反覆至不再變化、最多 3 輪後，比對 TLP 欄位與標記類鍵名（`marking`／`classification`／`distribution`／`handling`／`sensitivity`…）的 `AMBER`／`RED`／`GREEN` 與 `Internal`／`Confidential` 等分級值；頁面檔比對 TLP 語境的受限顏色。JSON 內文（如新聞標題）引用 TLP 字樣屬公開內容，不在此列 | 同上 |
| 4 | **私有比對**：與 `docs/` 以外的私有內容（`confirmations/`、`state/`）做位元組、正規化 JSON 與子物件比對，任何重疊即失敗；確認清單改比對「非白名單欄位的值」（如 `note`、`retracted_reason`）是否出現在 `docs/`：8 字以上做子字串比對、所有檔案都掃；2–7 字只比對 `docs/` JSON 的字串值或鍵名是否**整值相等**；1 字不比；比對前與檢查 3 同一套正規化。`match` 的 `id`、`company`、`group`、`cve` 之值要生效就必須等於公開資料（項目 id、CVE、監控名單、卡片上的集團），**不**做字串比對；`match` 的其他鍵照常比對，整個 `match` 物件被複製仍由子物件比對擋下 | 同上 |
| 5 | **部署後核對**：公開站台 `latest.json` 的 `generatedAt` 等於剛部署者 | 發布 job（部署後；只警示） |
| 6 | **暗網網址白名單**：`docs/` 的 JSON 中，暗網項目（`tags` 含 `darkweb` 或 `sourceKey` 為勒索聚合器）的 `url` 與來源清單的網址只能是聚合器的通用網址（§10.3）；判斷規則與寫檔出口同一份，是寫檔出口漏掉時的第二道。失敗訊息只列路徑與筆數，不印網址 | 同檢查 1 |

- 檢查 1–4、6 任一失敗：收集 job 不上傳產物、提交 job 不得提交；發布 job 不得部署，站台維持上一份。
- 日後拆庫時，檢查 5 會升級為「檔案清單與雜湊核對」（§3.5）。

### 10.2 儲存庫與權限

- 儲存庫是**公開**的（§3.5；M4 第 39 張）。不再檢查可見性，`repo-visibility` 告警已移除。公開庫的防護：
  - **庫內不放非公開資訊**（§3.5 的表）；機密只放 Secrets，且只綁在用到它的步驟（INV-47）。
  - **平台防護必須開啟**（儲存庫設定，由擁有者做）：secret scanning、push protection、Dependabot alerts 與 security updates、private vulnerability reporting。`tools/secret_scan.py` 的合併前掃描照舊，作為第二道。**現況（2026-12-30 以 API 查得）**：secret scanning、push protection、Dependabot security updates、private vulnerability reporting 都還沒開啟（M4 第 39 張的待補項）；在開啟之前，`tools/secret_scan.py` 是唯一一道，`SECURITY.md` 另寫了私下回報按鈕不存在時的做法。
  - **外部貢獻**：fork 來的 PR 必須經核准才執行工作流程（儲存庫設定）；PR 驗證不使用任何機密、沒有寫入權限（INV-53）；不得使用 `pull_request_target` 與 `workflow_run`（`tests/workflow_lint.py`）。
  - **artifact 與日誌是公開的**：不得上傳或印出機密、帳號專屬的 API 回應。
- `main` 受規則集保護：禁止刪除與 force-push、必須經 PR 合併、合併前方法論驗證（check 名稱 `test`）必須通過；旁路只留管理員，且模式必須是 **`pull_request`**（決議 N-8）：只能在 PR 上旁路，直推、強制推送、刪除 `main` 連管理員都被擋；緊急修復（例如 Actions 被帳務封鎖、`test` 無法回報）以一個 PR 旁路必要檢查後合併，旁路記錄於 `rulesets/rule-suites`（`result: bypass`）。禁止 `always` 與 `exempt`。規則定義檔 `.github/rulesets/main-require-pr-and-ci.json`，由看門狗每 6 小時與線上比對漂移（§11）。
- Dependabot 的版本更新只管 Actions 版本；第三方 Actions 一律以完整 commit SHA 固定。
- Actions 預設 `permissions: {}`；收集 job 只有 `contents: read`；提交 job 僅持 `contents`、`pull-requests`、`actions` 寫入，且不執行解析外部 feed 的程式；`persist-credentials: false`，`GITHUB_TOKEN` 僅在提交步驟以環境變數提供，使解析外部 feed 的程式從頭到尾拿不到寫入權限。
- **發布 job 的權限僅限** `contents: read`、`pages: write`、`id-token: write`，且不持有任何跨儲存庫憑證（INV-49）。
- PR 觸發的驗證工作流程不得使用任何機密（INV-53）。
- 確認清單與來源帳人工欄位的變更經 PR。
- Pages 站台來源必須是 GitHub Actions；看門狗的 `repo` job（§11）每 6 小時檢查 Pages 設定與線上規則集（比對旁路名單需 `RULESET_READ_TOKEN`）。

### 10.3 個資遮蔽【A】

對暗網項目遮蔽：email、電話、內部主機名（`.local`／`.lan`／`.internal`／`.corp` 等）、私有 IPv4，以及**受害者名稱**。一律以帶原值**短雜湊**的遮罩取代，使兩個聚合器的同一宣稱仍可交叉比對。

**遮蔽時機（決議 N-7）：判定在記憶體用原始資料完成，遮蔽發生在寫檔出口。**

- 收集、去重、監控名單比對、宣稱判定（§6.2、§6.3）、雙聚合器交叉（§7.3）全部在記憶體中用**原始**內容進行；**不得**在收集時就先遮蔽，否則受害歸屬與監控名單比對會失效。
- 專案內寫入任何會被提交或發布的檔案的程式，只有**一個出口**（M0 實作為 `collector/write_gate.py`），該出口一律先遮蔽再原子寫入。其他程式不得直接寫檔（以測試掃描鎖住）。
- **已發布內容不可逆**（§3.5 R-5）：遮蔽必須在**寫入任何檔案之前**就生效（M0 的前置條件）。遮蔽失敗（例外）時，該項目被丟棄並計入警示，不得進入任何會被提交或發布的檔案，也不得退回未遮蔽的版本。
- 既有封存、上一輪資料與歷史，於規則升級時仍須自動重新清理，但不得依賴它來彌補首次寫入的疏漏。歷史事件只留標題（§5.7），沒有原始受害者名稱可對照：重新清理只及於個資樣式（email、內部主機名、私有 IP），清不掉標題裡未遮蔽的受害者原名；本系統的事件在建立時已遮過名稱，舊系統的歷史檔不匯入。讀不了的封存月份本輪不改寫，也就不清理，修復後下一輪才清。

**遮罩格式**：`[<類別> 已遮蔽#<六位十六進位雜湊>]`，類別為 `email`、`電話`、`內部主機名`、`內部 IP`、`受害者`。

- 雜湊對**正規化後**的原值計算，使同一原值不論來源、寫法都得到同一遮罩：email、主機名不分大小寫；電話只取數字；受害者名稱做 NFKC、不分大小寫、空白收攏（非拉丁文字保留）。
- 遮蔽具**冪等性**：已是遮罩者不再被雜湊（狀態檔每輪都會重寫）。
- 受害者名稱（`victimName`、`victimNorm`）整個換成遮罩；同一項目的標題、摘要、說明中出現的該名稱換成**同一個**遮罩（詞邊界保護，不誤換較長的字）；名稱為空者不處理。`ransomware.live` 的逐筆網址是 `base64(受害者名稱@集團)`，等於洩漏名稱；來源也可能改給受害者官網或 `.onion` 貼文網址。因此暗網項目的網址採**白名單**：只留聚合器的通用網址（`https://www.ransomware.live`、`https://www.ransomlook.io/recent`，同 §6.10 不得作為合併鍵的兩個網址）。指向聚合器的網址（聚合器網域出現在網址任何位置，不分大小寫、通訊協定、`www` 與子網域；或來源條目的名稱就是聚合器）一律換成該聚合器的通用網址；主要來源（`sourceKey`）就是聚合器的項目，`url` 不是聚合器網址時也換成通用網址。去重併入的其他來源條目（新聞連結），以及只帶 `darkweb` 標籤的新聞卡自己的 `url` 不動。公開守門另以同一份規則檢查（§10.1 檢查 6）。
- **未命中監控名單**（`matchedCompanies` 為空）的暗網項目，`summary` 在寫檔出口換成空字串；命中者照上列規則遮蔽後保留。聚合器的簡介是受害者的公司介紹，名稱變體、網域、所在地與行業都足以認出是誰，逐項遮蔽補不完；命中者的身分本來就由 `matchedCompanies` 公開。所有會被提交或發布的檔案（含 `state/`、歷史與封存）一律適用。暗網項目的簡介不參與任何判定（§6.3、INV-12），判定在遮蔽前完成，結果不受影響。
- 日期、公開 IP、版本號、非電話的數字串不得被誤遮蔽。
- 短雜湊只有 24 位元：公司名稱、電話這類可枚舉的值可被字典反查。遮罩防的是「直接顯示」，**不是機密性**。
- 目標的上限是「站上不顯示足以直接辨識受害者的內容」，**不防反查**：卡片上的集團、日期、受害國與來源連結，足以讓人到公開的聚合器以集團與日期查回原名。要擋反查只能拿掉這些欄位，暗網卡片即失去用途，因此不做。

**對監控名單比對與營運的影響（決議 N-7 的代價，實作與驗收須遵守）**

1. 遮蔽後的名稱無法再比對監控名單（名稱、別名、網域、`victim_aliases`），也無法做 §6.3 的「部分相符」；這些只能在**同一輪的記憶體內**用原始名稱完成。
2. 命中監控名單的暗網項目，公司身分由 `matchedCompanies` 呈現（監控名單本身是公開設定）；未命中者在站台上只見遮罩。
3. 落地的狀態（上一輪、封存、歷史）只剩雜湊：隔輪的宣稱身分只能做**完全相符**（正規化名稱的雜湊相同）；封存重判（§7.2）無法對暗網項目重新比對監控名單，**沿用已寫入的 `matchedCompanies`、`sectors` 等判定欄位**，監控名單變更不會回溯影響已封存的暗網項目。簡介去留同理：監控名單新增公司時，已落地的舊項目簡介已拿掉、補不回來；移除公司時，先前保留的簡介已發布、收不回來（R-5）。兩者都只在該宣稱仍在聚合器清單內、下一輪以原始資料重收重判時才生效。
4. 人工作業（確認清單登錄與審閱）看到的暗網項目只有遮罩，登錄時須靠 `matchedCompanies`、集團與日期辨識，或從原始來源對照。
5. 宣稱 id 以正規化名稱產生，必須與遮罩使用同一正規化函式，避免同一宣稱因遮蔽前後而產生兩個 id（INV-26、INV-32）。

### 10.4 公開輸出中的私有欄位白名單【C】

確認清單進入公開輸出（卡片、封存、歷史）的欄位**僅限**：

| 欄位 | 說明 |
|---|---|
| `evidence_type` | 證據類型 |
| `evidence_urls` | 證據連結 |
| `confirmed_at` | 確認時間 |
| `confirmed_by` | 單位或代號（不得為個人姓名或聯絡方式） |
| `status` | `confirmed`／`retracted` |
| `retracted_at` | 撤回時間（決議 N-3：**原因不公開**） |
| 導出欄位 | `independentConfirmation`、`claimStatus`、`confirmationSources`、`confirmationRetractions`（僅含狀態與 `retracted_at`）、`auditIncomplete` |

`note`、`retracted_reason`、`match` 的比對細節與其他未列欄位**不得**出現在 `docs/` 的任何檔案，也不得出現在站台。

---

## 11. 告警與可觀測性

告警流程與看門狗都在本庫。**看門狗與收集器同庫、同平台**，所以它的獨立性來自兩點：（1）判準是**公開站台上的產出**（`latest.json` 的 `generatedAt`），而不是「流程有沒有跑」；（2）外部 dead-man's switch，在單庫架構下從「可選」升為「應」。

開單時恢復即自動關閉；一律指派給 `ALERT_ASSIGNEE`（預設儲存庫擁有者），指派失敗仍開單。開單、留言與關單由 `tools/alert_issue.sh` 做：同一標籤已有開啟中的單時只留言、不重開；查不到現有的單時不開也不關，該步驟失敗。

站台看門狗是獨立的工作流程 `watchdog.yml`（每 6 小時；`collector/site_watchdog.py`）：以 HTTPS 讀公開站台的 `latest.json`，`generatedAt` 超過 `params.siteStaleHours`（18）小時、或讀不到而無法確認新鮮度時開單，恢復新鮮時關單。收集失敗與站台過期共用 `collector-failure` 標籤，以標題分辨，各自只開關自己的單：否則收集成功而部署一直失敗時，兩邊會反覆開單、關單。看門狗每次重判同一份狀態，已有單時不重複留言。

`data-quality` 分兩處判，各開各的單（同標籤、不同標題）：**內容類**（關鍵來源錯誤、任一來源長期無新資料或回應成功但處理失敗、可用來源比例低於 `params.minSourceRatio`、`run-status` 未跟上本輪、`privacy:`、`duplicate-id:` 與 `archive-size:` 警示）由 `watchdog.yml` 每 6 小時讀公開站台的 `latest.json` 與 `run-status.json` 判定（`collector/data_quality.py`），讀不到時不開也不關；**部署類**（部署失敗、部署後站台的 `generatedAt` 沒有變成剛部署者）由 `deploy-pages.yml` 的 `alert` job 判定，不影響部署本身的結果。收集成功不關 `data-quality` 單，`data-quality` 也不開關 `collector-failure` 單。

`ruleset-drift` 由 `watchdog.yml` 的另一個 job `repo` 判（`collector/repo_guard.py`；每 6 小時，規則集定義檔變更時也跑一次）：依序查線上的 `main` 規則集與 `.github/rulesets/main-require-pr-and-ci.json` 是否一致（且確實作用在 `main` 上）、Pages 的來源是否為 GitHub Actions。Pages 來源另開一張單（同用 `ruleset-drift` 標籤、不同標題）。**已確認的異常優先告警**。規則集列表能辨認目標時，分別檢查 main 生效規則及規則集內容。任一項已確認漂移，縱使另一項查詢失敗或旁路名單無法讀取，仍回 `failing`，保留差異並標示未完成的檢查。查詢失敗本身不算漂移。沒有已確認的異常且必要資料不足時回 `noop`，不開也不關單，只留工作流程警示（與站台看門狗相反：這裡查的是設定，查不到多半是權杖或 API 的問題）。旁路名單只回給有 Administration 讀取權限的權杖：未設 `RULESET_READ_TOKEN` 時其餘項目照常比對，說明註明本輪未比對旁路名單並留警示；有設卻讀不到旁路名單時，若沒有其他已確認的差異，視為無法判定，不得關單。該權杖只綁在查規則集的那一步。

`confirmation-review` 同樣由 `repo` job 判（`collector/confirmation_review.py`）：讀 `main` 上已提交的 `state/confirmation-diagnostics.json`，三種診斷任一非空即開單，內文列出明細（清單裡的序號、比對條件、證據類型、時間；每種最多 30 筆、每筆最多 300 字，超過的註明筆數）；診斷檔不存在視為正常，**讀不了或看不懂則開單並寫明原因**。明細只寫進執行機的暫存檔、由開單腳本從檔案讀：不進單行說明、不經步驟輸出與環境變數（Actions 會把步驟的環境變數印在日誌裡）、不印到標準輸出。已有單時**明細有變才留言**（每次貼文附明細的指紋，與自己上一次貼的比對），診斷清空後關單。

本庫的工作流程不得以 `workflow_run` 觸發（`tests/workflow_lint.py`），所以收集失敗的告警不是另一個工作流程，而是收集工作流程自己的告警 job（§7.4）。

| 標籤 | 觸發 |
|---|---|
| `collector-failure` | 排程收集失敗或逾時；每 6 小時檢查，公開站台 `latest.json` 的 `generatedAt` 超過 18 小時未更新。單內註明失敗步驟、資料是否已採到、具體原因（規則集拒絕、合併被拒…），以及保留資料的 PR 與合併指令。被取代的執行不開單 |
| `data-quality` | 收集成功但：關鍵來源錯誤；任一來源逾期（`source-stale:`）或成功回應卻處理失敗（`source-invalid:`）；可用來源比例 < 0.7；先制簡報建置失敗；封存個資清理失敗（`privacy:` 警示）；來源產生重複的項目 id（`duplicate-id:` 警示，§6.10）；單一月封存檔超過 `params.archiveMonthWarnBytes`（`archive-size:` 警示，§14；只警示，收集與發布照常）；`run-status` 未隨本輪更新；**部署失敗**；部署後站台 `generatedAt` 與剛部署者不一致 |
| `confirmation-review` | 【C】確認清單某筆一輪下來未命中任何項目；撤回缺稽核欄位（`auditIncomplete`）；宣稱 id 遷移後仍以舊 id 登錄。資料來自 `state/confirmation-diagnostics.json`，明細只在此單中 |
| `ruleset-drift` | 線上規則集與定義檔不一致（規則、參數含預設值、旁路對象**與模式**、生效狀態、`main` 上另有其他規則集）；Pages 來源設定偏離。旁路名單需 `RULESET_READ_TOKEN`；部分查詢失敗時仍通報已確認的差異（M4-30） |

**Actions 用量預算**（決議 N-4）：每月 ≤ 3,000 分鐘。**儲存庫公開後（M4 第 39 張）標準執行機不計費，預算不再是限制，用量只量測、不開單**；下列數字與做法保留，日後改用計費的執行機或改回私有庫時恢復提醒。可調的槓桿包括看門狗頻率（預設每 6 小時）、部署僅在 `docs/` 或發布相關檔案變動時獨立觸發、PR 驗證的併發取消。

**用量實測**（M3 第 14 張；`collector/actions_usage.py`；AC-O09）：由 `watchdog.yml` 的 `repo` job 量,**一天一次**；結果只寫進日誌（M4 第 39 張起不接開單腳本）。

- **算法**：取本庫連續 `params.actionsWindowDays`（30）天內完成的每一個 job,執行時間**無條件進位到整分鐘**後加總（這是私有庫的計費算法：按 job 計費、不足一分鐘算一分鐘；本庫的 job 都在 Linux 執行機上,倍率 1）。不計的：被略過的 job、還沒完成的 job、完成了但沒有實際執行的 job（排隊中就被取消：沒有開始時間,或開始時間晚於完成時間；日誌另列筆數）。重跑的每一次嘗試都計,但同一個 job（以 id）只算一次。這個數字接近帳單,但不是帳單。
- **頻率**：量一次要對每個執行各查一次（請求數約等於視窗內的執行次數；2026-11-28 基準:453 次執行、487 個請求、約 60 秒）,而工作流程權杖的 API 額度每小時有上限、全庫共用（2026-11-28 線上回報的上限是 5,000；量完至少保留 200）。所以排程觸發的看門狗只在 **UTC 18 點之後的那一輪**量（離兩次收集最遠）；手動觸發一律量；其他觸發（規則集定義檔變更的 push）不量。不量的輪次不開也不關單,也不留警示。量之前先查剩餘額度,列完執行（知道還要幾個請求）後再算一次:**查完會低於保留量（200 個）就不量**（留警示,訊息寫明需要與剩餘的數量）。量測排在 `repo` job 的最後,查詢有時限（見下一條）：量得慢也不影響前面的告警。
- **提醒**（M4 第 39 張起停用：模組仍算出級別，工作流程不據以開單）：加總**嚴格大於** `params.actionsAlertMinutes`（2,400,預算的 80%）→ 開 `data-quality` 標籤的用量提醒單（標題與其他 `data-quality` 單不同,各管各的）；降回門檻以下自動關單。剛好等於門檻不提醒。超過 `params.actionsBudgetMinutes`（3,000）時說明註明已超過預算。已有單時,只有在「接近預算」與「超過預算」之間變動才在同一張單留言一次；數字平常的漲跌不留言。
- **時限**（M4 第 02 張）：查詢最多 180 秒（`DEADLINE_SEC`）、16 個並行（`WORKERS`）,放得進 `repo` job 的 5 分鐘逾時；以基準的速度,時間上可量到約兩千五百次執行；並行數加倍後,連續查滿一分鐘時可能先碰到 GitHub 的次級速率限制——那時 `gh` 回錯誤,這一輪不量、留警示（不重試）。量得出來但耗時超過時限的一半時,另留一則「接近時限」的警示,判定照常。
- **取不到資料只警示**：任何一個查詢失敗、回應看不懂、某個 job 的資料看不懂、查詢超過時限、列到的執行裡沒有本次執行（代表列表沒有涵蓋到應有的範圍）→ 不開也不關單,只在日誌留警示；不以部分資料下判斷（少算會漏報）。
- **只算本庫**：工作流程自己的權杖讀不到別的庫。舊庫並行期間（到 M5 完成,§15.4）它也耗用同一個帳號的額度,由擁有者從帳務頁人工記錄,寫進里程碑報告。
- **每月實測**：每次量測的日誌列出各工作流程的執行次數與分鐘數、本輪的請求數與剩餘額度；每月（與里程碑驗收時）抄一次進報告,並與帳務頁的數字對照。

外部 dead-man's switch：採 **healthchecks.io**（決議 D-5），check 的 period 12h、grace 4h；`HEALTHCHECK_PING_URL` 存於 repo secret。收集成功並**部署完成**後，發布 job 才回報；ping 失敗只警示，不使 job 失敗；未設定時略過並警示。帳務封鎖等平台層故障時，收集器與看門狗都跑不起來，外部服務是唯一獨立於平台的訊號。

---

## 12. 不變式（任何重製版本都必須保持）

### 12.1 判定與稽核

| 編號 | 不變式 |
|---|---|
| INV-01 | 優先序規則依固定順序評估，首個命中即定案；每個項目必須有 `priorityRule`，且其值屬於 §6.5 規則表 |
| INV-02 | 任何項目升為 P0 的路徑只有兩條：`R-KEV-RANSOM`（KEV 且 `kevRansom`）；`R-WATCH-RANSOM-CONFIRMED`（且 `independentConfirmation` 必為真，來源為確認清單） |
| INV-03 | `independentConfirmation` 只能由確認清單設定；項目、來源或其他模組不得直接設定；不得有未經稽核軌跡的 P0 旁路 |
| INV-04 | leak-site 宣稱與媒體轉述宣稱，在獨立確認前：優先序 ≤ P1（`R-COMPANY-VERIFY`）、不計入遭駭事件 KPI、只計入 `unverified` |
| INV-05 | 雙聚合器交叉（`corroboration = 2`）的資訊可信度上限為 3；不得評 1 |
| INV-06 | 官方通告或媒體報導本身不構成獨立確認；監控名單公司的勒索事件無確認清單條目時，優先序 ≤ P1 |
| INV-07 | 確認清單每筆必須同時具備 `evidence_type` 與 `evidence_urls`；以 `company` 指認者必須有有效 `confirmed_at`；撤回以狀態保留，不得刪列；撤回缺稽核欄位時標 `auditIncomplete` |
| INV-08 | 確認狀態每輪自確認清單重新導出，撤回後不得殘留 |
| INV-09 | 漏洞公告（`vuln`）不得觸發 `R-WATCH-HIT`、不得升 P0 確認路徑、不得計入遭駭 KPI（遭駭事件標題點名被利用漏洞者除外，見 §6.1） |
| INV-10 | 資訊可信度由本則主張特徵決定，不得由來源等級推導；來源可靠度由來源類型決定，不看本則內容；兩軸各自留下書面理由（`admiraltyBasis`） |
| INV-11 | `confidence` 恆由 Admiralty 資訊可信度導出：≤2 ＝ `confirmed`、3 ＝ `credible`、≥4 ＝ `unverified` |
| INV-12 | 受害歸屬只認標題點名（或標題以產業別描述受害者時的摘要點名）；順帶提及者不得進入 KPI、歷史受害公司或確認比對；leak-site 項目的簡介不得用於比對 |
| INV-13 | 去重合併不增加 `corroboration`；循環轉載不計佐證；同一事實被多方收錄不是獨立佐證 |
| INV-14 | 全球優先序不表示本企業存在或暴露該資產；沒有資產證據時，不得宣稱企業已有或逾期資產 |
| INV-15 | 判定層為純函式；同一輸入（項目＋脈絡）必須得出相同判定；時間只經脈絡傳入 |
| INV-16 | 重判（封存、上一輪延續）使用現行規則，且重判副本不得改動上一輪項目（它們是升降級基準）；重判失敗時退回原判定並警示（封存紀錄保留原樣、不交給歷史事件重驗；延續的候選則不延續，因為原紀錄加回本輪清單，下游同樣會失敗；M4 第 21 張） |

### 12.2 資料完整性與新鮮度

| 編號 | 不變式 |
|---|---|
| INV-20 | 任一來源失敗不得中止整輪；單一來源的 `error` 不得造成其他來源結果遺失 |
| INV-21 | 不得以綠燈掩蓋靜默漏收：HTML 取代 feed、結構不符、日期全不可解析，皆視為該網址失敗 |
| INV-22 | 「正常＋0 筆」只代表視窗內確實沒有新項目；長期只回舊文或無關項目者必須標「已 N 天無新資料」 |
| INV-23 | 先過濾、後截斷；`raw` 為截斷前筆數 |
| INV-24 | 暗網顯示上限只作用於 `latest.json` 的顯示清單；封存、歷史、先制簡報用完整清單 |
| INV-25 | `NEW` 只標封存與上一輪都未出現過的項目；來源失敗一輪或顯示上限截掉後回來者不得整批判 `NEW` |
| INV-26 | 同一宣稱不得因集團名寫法不同而成為兩張卡；id 遷移時歷史、封存、確認清單別名同步遷移 |
| INV-27 | 無日期項目不得因每輪被蓋上當下時間而重複進入多個月份或無限期留在 KPI 時間窗 |
| INV-28 | 事件資格以 `event_kinds` 為單一判準；重判後不再構成事件者自歷史移除 |
| INV-29 | 歷史檔損毀時整輪中止，不得靜默重置；磁碟讀回的型別錯誤欄位不得中止整輪 |
| INV-30 | `run-status.json` 最後寫出，且其 `generatedAt` 必須等於同輪 `latest.json` |
| INV-31 | 每日歸檔（`preempt/`）依檔名日期保留 120 天，與索引一致 |
| INV-32 | 宣稱 id 的正規化規則變更時，用舊 id 登錄的確認仍須命中 |

### 12.3 發布與機密

| 編號 | 不變式 |
|---|---|
| INV-40 | `docs/` 下不得出現非 `TLP:CLEAR` 的標記，也不得與 `docs/` 以外的私有內容（不上站台的 `confirmations/`、`state/`；§3.5）有正規化後的重疊（§10.4 白名單欄位除外） |
| INV-41 | 公開守門（§10.1 檢查 1–4、6）在**提交前**與**發布前**各通過一次；部署後再核對（檢查 5） |
| INV-42 | 公開 JSON 的鍵名受白名單約束（`run-status.json`） |
| INV-43 | Pages 站台來源必須是 GitHub Actions，偏離即告警；儲存庫是公開的，庫內不得放入非公開資訊（§3.5、§10.2；M4 第 39 張以前的條文是「儲存庫必須為 Private」） |
| INV-44 | 暗網項目中的 email、電話、內部主機名、私有 IP 與受害者名稱在**寫入任何檔案之前**已遮蔽（判定在記憶體用原始名稱完成，遮蔽只發生在唯一的寫檔出口，決議 N-7）；遮罩須保持兩聚合器交叉比對可行；已部署內容視為不可逆地公開 |
| INV-45 | `main` 不得直推（連管理員也不行：旁路模式為 `pull_request`，決議 N-8）；合併前驗證必須通過（旁路合併除外，且必留稽核紀錄）；合併綁定已驗證的提交 |
| INV-46 | 發布一律取 `main` 最新內容後重驗再部署，不得沿用 collect 當下的產物 |
| INV-47 | 金鑰不得出現在日誌、命令列、URL 或提交內容；帶認證請求不得跨來源轉送認證標頭 |
| INV-48 | `confirmed_by` 只能是單位或代號，不得含個人姓名或聯絡方式 |
| INV-49 | 發布 job 的權限僅限 `contents: read`、`pages: write`、`id-token: write`，不持有任何跨儲存庫憑證；收集 job、提交 job 與 PR 驗證拿不到部署權（提交 job 的 `actions: write` 只用於以 `workflow_dispatch` 觸發 `deploy-pages.yml`；部署本身所需的 `pages: write`、`id-token: write` 仍只在發布 job） |
| INV-50 | 確認清單或來源帳缺失、JSON 損毀或無法解析時**整輪中止（fail closed）**，不得以空輸入發布；監控名單檔讀不了或解析不了時亦同 |
| INV-51 | 部署 artifact 的內容恰為通過守門的 `docs/` 發布樹；原始碼、測試、工作流程、私有狀態不得進入 artifact |
| INV-52 | 確認清單進入公開輸出的欄位僅限 §10.4 白名單（撤回原因不公開） |
| INV-53 | PR 觸發的驗證工作流程不得使用任何機密；測試只用固定資料 |
| INV-54 | 部署失敗**不得**使資料提交失敗；下一輪須重新部署完整樹；公開站台落後超過 18 小時須告警 |

### 12.4 誠實原則

| 編號 | 不變式 |
|---|---|
| INV-60 | 「沒查到」不得寫成「沒發生」；覆蓋缺口必須明列 |
| INV-61 | 營運可用率與內容正確率分開；不得單憑可用率調高來源可靠度 |
| INV-62 | 範圍內但未組態的來源如實標示（`unconfigured`＋原因），不得假裝接了；範圍外的來源不得出現在健康表 |
| INV-63 | （保留編號；原「AI 輔助標註不得標示為獨立驗證」隨每月人工評鑑移出範圍，見 §0 D-4） |

### 12.5 工程與變更約束

| 編號 | 不變式 |
|---|---|
| INV-70 | 後端與測試只使用 Python 標準函式庫；專案內不得有 Python 相依宣告檔；前端測試只用 Node 內建模組 |
| INV-71 | 判定規則表（§5.6、§6.4～§6.9）的變更必須遞增 `rulesVersion`，並經 PR 附回放差異報告、還原方式與連帶影響（§6.13）；黃金檔必須涵蓋以上全部規則表，且每一列都有可執行的探針 |

---

## 13. 驗收條件

格式：**Given**（前置）／**When**（動作）／**Then**（預期）。「測試」欄為建議的自動化層級：U＝單元、I＝整合（含固定資料）、E＝端到端／煙霧、M＝人工。

### 13.1 判定規則（逐條）

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-R01 | KEV 項目且 `kevRansom = true` | `P0`／`R-KEV-RANSOM` | U |
| AC-R02 | KEV 項目且 `kevRansom = false` | `P1`／`R-KEV` | U |
| AC-R03 | 監控名單公司的 leak-site 宣稱（單聚合器），確認清單無條目 | `P1`／`R-COMPANY-VERIFY`、Admiralty `D4`、`claimStatus = Unverified-CompanySpecific`、SLA「2h 複查」、KPI 只計 `unverified` | U |
| AC-R04 | 同上，但兩聚合器皆有 | 仍為 `P1`／`R-COMPANY-VERIFY`、Admiralty `D3`、KPI 只計 `unverified`；**不得**升 P0 | U |
| AC-R05 | 同 AC-R03，確認清單新增有效條目（含證據類型與連結） | `P0`／`R-WATCH-RANSOM-CONFIRMED`、Admiralty 資訊可信度 1、`claimStatus = Confirmed-CompanyCompromise`、卡片顯示證據類型／連結／登錄者／時間 | U/I |
| AC-R06 | 確認清單條目缺 `evidence_urls` | 拒絕套用並於日誌警示；項目維持 `R-COMPANY-VERIFY` | U |
| AC-R07 | 以 `company` 指認的條目缺 `confirmed_at` | 拒絕套用；加了 `group` 也一樣 | U |
| AC-R08 | 確認 `confirmed_at = T`；項目日期在 `T-30d` 與 `T+14d` 之外 | 不命中；加 `group` 時後窗為 `T+45d` | U |
| AC-R09 | 該公司「產品／市場」新聞（非遭害）命中確認條目 | 不掛確認，不升 P0 | U |
| AC-R10 | 確認條目改為 `retracted` 並填撤回原因與時間 | 項目回到 `R-COMPANY-VERIFY`、歷史 KPI 不再留在 P0；卡片顯示撤回紀錄；缺欄位標 `auditIncomplete` | U |
| AC-R11 | 路透社報導「某集團宣稱入侵廣達」，標題無證實措辭 | 視為媒體轉述宣稱：`P1`／`R-COMPANY-VERIFY`，計入 `unverified` | U |
| AC-R12 | 官方通告（來源可靠度 A、`confirmed`）描述監控名單公司遭勒索，確認清單無條目 | `P1`／`R-WATCH-HIT`，**不是** P0 | U |
| AC-R13 | 標題「Foxconn hit by ransomware」，摘要順帶提及 Quanta | 受害公司只歸 Foxconn；KPI 不得同時計入電子五哥 | U |
| AC-R14 | Ransomware.live 貼文簡介列出「serving Foxconn and Quanta」，受害者是無關公司 | 不命中監控名單 | U |
| AC-R15 | 非 KEV、`confidence ≠ unverified`、`epss = 0.6` | `P2`／`R-EPSS-HIGH` | U |
| AC-R16 | `confidence = unverified` 且 `epss = 0.9`（假設的輸入；實際封存中不存在） | `P3`／`R-UNVERIFIED`（決議 D-1，刻意；不得被 `R-EPSS-HIGH` 取代） | U |
| AC-R17 | `cvss = 9.5`，標題含 `VPN`／`SSL` 等邊界片語 | `P2`／`R-CVSS-EDGE` | U |
| AC-R18 | `twcert` 的漏洞公告 `cvss = 9.1`，無邊界關鍵字 | `P2`／`R-TVN-CRITICAL` | U |
| AC-R19 | `twcert` 漏洞公告 `cvss = 7.0` | 不得 `R-TVN-CRITICAL` | U |
| AC-R20 | `cisa_ics` 通告（`confirmed`） | `P2`／`R-OT-ADVISORY`；`research_*` 部落格（B 級）維持 `P3`／`R-RESEARCH` | U |
| AC-R21 | `twcert_news` 轉載的「CISA 更新 Medusa 勒索軟體防護指引」 | `taiwan_content = false`，不得 `R-TW-RANSOM-CONTEXT`；`twLevel = 低` | U |
| AC-R22 | 路由器廠商（監控名單內）的產品漏洞 | `P2`／`R-WATCH-VULN` | U |
| AC-R23 | 「Thousands of ASUS routers hacked」型標題 | 視為產品層級（`vuln`），不算公司遭駭 | U |
| AC-R24 | 標題「仁寶遭駭客利用 VPN 漏洞入侵，客戶資料外洩」 | 不得被標 `vuln`；計入 KPI；重判封存副本後仍成立 | U |
| AC-R25 | 其餘研究文章 | `P3`／`R-RESEARCH` | U |
| AC-R26 | 針對每個項目遍歷全部規則 | 恆有且僅有一個 `priority` 與一個屬於 §6.5 規則表的 `priorityRule` | U（屬性測試） |
| AC-R27 | 非 KEV 的 EUVD 項目，標 `exploited` | `P1`／`R-EXPLOITED-AUTH`；Admiralty `A1`、`confirmed` | U |
| AC-R28 | 內文含臺灣關鍵字的勒索新聞（專業媒體，`credible`），未命中監控名單 | `P2`／`R-TW-RANSOM-CONTEXT`（`AC-R21` 是反例） | U |
| AC-R29 | 官方通告描述監控名單公司遭勒索，且確認清單有有效條目（通過 `is_incident`） | `P0`／`R-WATCH-RANSOM-CONFIRMED`（非 leak-site 路徑，§6.5 第 3 列）；資訊可信度 1 | U |
| AC-R30 | 媒體轉述宣稱（`AC-R11` 的情境），確認清單有有效條目 | `P0`／`R-WATCH-RANSOM-CONFIRMED`（§6.5 第 2a 列的新聞路徑） | U |
| AC-R31 | `epss = 0.5` 與 `epss = 0.49`（非 KEV、`credible`） | 0.5 → `R-EPSS-HIGH`；0.49 → 不是（落 `R-RESEARCH`） | U |
| AC-R32 | `cvss = 9.0` 與 `8.9`，標題命中邊界關鍵字；另一組 `cvss = 9.0` 但無邊界關鍵字 | 9.0＋關鍵字 → `R-CVSS-EDGE`；8.9 或無關鍵字 → 不是 | U |
| AC-R33 | `twcert` 漏洞公告，`cvss = 9.0` 與 `8.9` | 9.0 → `R-TVN-CRITICAL`；8.9 → 不是 | U |
| AC-R34 | 含 `ot` 標籤、`confirmed`，`tier` 分別為 2、3、4；另一組 `credible` 的 OT 研究文章 | tier 2、4 → `R-OT-ADVISORY`；tier 3 或 `credible` → `R-RESEARCH` | U |
| AC-R35 | 確認時間 `T`：項目日期恰為 `T-30d`、`T-30d-1s`、`T+14d`、`T+14d+1s`；指定 `group` 時再測 `T+45d`、`T+45d+1s` | 兩端**含端點**：`T-30d`、`T+14d`、（group）`T+45d` 命中；各多 1 秒則不命中 | U |
| AC-N01 | ThreatFox 彙總卡，`iocStats.c2HighConfidence = 3` | `T-06`；Owner「SOC L2(Detection Queue)」、SLA「24h」 | U |
| AC-N02 | ThreatFox 彙總卡，`c2HighConfidence = 0` | `T-04` | U |
| AC-N03 | OTX 彙總卡（標籤 `ioc`、`summary`，未命中監控名單） | `T-04` | U |
| AC-N04 | OTX Pulse 命中監控名單公司 | `T-05`，**不是** `T-04`（順序：監控名單命中先於 IOC 列） | U |
| AC-N05 | 含 `credential` 標籤的項目（以固定資料測試） | `T-03`；Owner「SOC／IAM」、SLA「4h」 | U |
| AC-N06 | 對任何輸入遍歷全部規則 | `T-07`、`T-08` 永不被指派；每個項目恰有一個處置代號，且屬於附錄 F | U（屬性測試） |
| AC-N07 | 沒有 `iocStats` 的舊 ThreatFox 彙總卡（如封存回放） | 視為 `c2HighConfidence = 0` → `T-04`，不得崩潰 | U |
| AC-N08 | 任何 `T-04` 或 `T-06` 項目（ThreatFox／OTX 彙總卡，`P3`、可信度 3） | `assessment.action` ＝ 「建議納入日報」（決議 V-1），不是「僅記錄」 | U |

### 13.2 Admiralty

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-A01 | 無網址且摘要 < 10 字 | `F6`、`unverified` | U |
| AC-A02 | KEV | 可靠度 A、可信度 1 → `A1`、`confirmed` | U |
| AC-A03 | `twcert` 漏洞公告（非 KEV） | `A2`、`confirmed` | U |
| AC-A04 | `twcert_news` | 可靠度 C（與 `twcert` 分列） | U |
| AC-A05 | 專業媒體、單一來源、無佐證 | `B3`、`credible` | U |
| AC-A06 | 二手轉載（`news_reuters`） | 可靠度 C | U |
| AC-A07 | 兩家媒體報導同一事件 | `corroboration = 2` 仍評 3，不得評 1 | U |
| AC-A08 | `threatfox`／`otx` | 可靠度 B、可信度 3 | U |
| AC-A09 | 來源帳有 `manual_reliability = B` 與非空 `manual_basis`（來源原為 C） | 採 B，理由為固定文字（經人工覆核調整），不含 `manual_basis` 的原文 | U |
| AC-A10 | 來源帳只有高可用率、無人工值 | 等級與理由都不變（帳的數值不進公開理由） | U |
| AC-A11 | 每個項目 | `admiraltyBasis` 同時含兩軸的中英文書面理由 | U |
| AC-A12 | 來源帳人工檔與自動檔同時被修改 | 互不覆蓋（由不同角色寫入不同檔案）；有效確認數 ＝ 自動值 ＋ 調整值 | I |
| AC-A13 | 來源標臺灣（`victimCountry = TW`），內文含 `in China`／`中國企業`，無臺灣關鍵字，未命中監控名單 | 資訊可信度 5（例 `D5`）、`confidence = unverified`、`P3`／`R-UNVERIFIED`；不貼 `taiwan` 標籤；`admiraltyBasis` 寫明國別矛盾 | U |
| AC-A14 | 同 AC-A13，但命中監控名單公司 | **不適用**國別矛盾（交由人工判斷），依一般 leak-site 規則（`R-COMPANY-VERIFY`） | U |
| AC-A15 | 同 AC-A13，但確認清單已獨立確認 | 獨立確認優先，資訊可信度 1 | U |
| AC-A16 | 同 AC-A13，且雙聚合器皆有（`corroboration = 2`） | 仍評 5：矛盾優先於佐證數 | U |
| AC-A17 | 同 AC-A13（國別矛盾，可信度 5） | `assessment.twLevel` ＝ 「無」、`twNote*` 為空；`assessment.verify` ＝ 「未核實」、`assessment.action` ＝ 「需交叉驗證」（決議 V-1） | U |

### 13.3 升降級、KPI、歷史

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-T01 | 上一輪 P2 → 本輪 P1 | `ESCALATED` | U |
| AC-T02 | 優先序相同，信心 `credible` → `confirmed` | `ESCALATED` | U |
| AC-T03 | 優先序相同、信心相同 | `ONGOING`，`changedAt` 沿用先前實質變更時間 | U |
| AC-T04 | 項目不在上一輪但在封存 | 與封存最後判定比較，**不是** `NEW` | U |
| AC-T05 | KEV 來源失敗一輪，下一輪回來 | 這批項目不得整批判 `NEW`/P1 | I |
| AC-T06 | 暗網顯示上限截掉的宣稱，下一輪回來 | 不判 `NEW` | I |
| AC-K01 | 同一公司、同一類別，7 天內 3 則不同媒體報導 | 計 1 件 | U |
| AC-K02 | 同一公司、同一類別，間隔 > 7 天的兩則報導 | 計 2 件 | U |
| AC-K03 | 同一宣稱的 leak-site 卡與新聞卡 | `unverified` 只計 1 件 | U |
| AC-K04 | 同一公司被兩個不同集團宣稱 | 計 2 件 | U |
| AC-K05 | 電子五哥事件，受害公司中無電子製造公司 | 只計 `big5`，不計 `ems` | U |
| AC-K06 | 視窗外舊報導 | 不得吃掉視窗內的新件；未來日期事件不計 | U |
| AC-K07 | KPI 與走勢圖 | 兩者天數相同（30 天），總和一致 | U |
| AC-K08 | 重判後不再構成事件的項目 | 自 `history.events` 移除 | U |
| AC-K09 | 同一公司、同一類別，與該件首則報導相隔 7 個曆日與 8 個曆日的報導 | 相隔 7 日併為一件；相隔 8 日另計一件 | U |
| AC-W01 | 自訂監控名單只有一個群組 `bank`（`kpiKey = bank`） | KPI 鍵為 `ransomLeak`、`unverified`、`bank`；前端標籤取自名單，無「電子五哥」字樣 | U/E |
| AC-W02 | 預設資料集（三群組）回放 2026-10 封存 | KPI 鍵（`big5`／`semi`／`ems`）與數值和既有系統一致 | I |
| AC-W03 | 群組 A 宣告 `suppressKeywordOnly: [B]`；事件受害公司只屬 A，且僅 B 的產業關鍵字命中 | 不計 B；若受害公司中同時有 B 的公司則照計 | U |

### 13.4 來源與健康

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-S01 | 主網址回 HTML（CAPTCHA）、備援正常 | 使用備援並在備註註明；狀態 `ok`。feed 來源的備援回空的 feed（0 則）不算正常：接著試下一個，全部失敗記 `error`，原因含「備援回空的 feed」；看 feed 本身的則數，不看視窗內的筆數；主網址回空的 feed 照舊（M4 第 23 張） | I |
| AC-S02 | 主網址與備援都失敗 | 狀態 `error`，其他來源不受影響，整輪不中止 | I |
| AC-S03 | feed 含 DOCTYPE／ENTITY | 拒絕解析（視為該網址失敗） | U |
| AC-S04 | 結構化來源回 200 列但無任何可解析日期 | 視為該網址失敗，不記綠燈 | U |
| AC-S05 | 來源狀態正常，原始筆數 > 0、保留 0 筆，連續超過 stale 門檻 | 標「已 N 天無新資料」；關鍵來源進入 `criticalStale` | U |
| AC-S06 | 缺 `OTX_API_KEY` | `unconfigured`，其餘來源照常 | U |
| AC-S07 | 帶認證請求遇跨來源重新導向 | 不轉送認證標頭 | U |
| AC-S08 | 超過 9 分鐘整輪預算 | 截止並標示降級，已完成來源的資料保留 | I |
| AC-S09 | 回應 > 10 MB | 拒收並記錄 | U |
| AC-S10 | 無日期項目連續多輪出現 | 日期穩定，不重複進入多個月份 | I |
| AC-S11 | Ransomware.live 與 RansomLook 皆有同一宣稱，寫法不同（`Storm`／`storm`） | 合併為一張卡、`corroboration = 2` | U |
| AC-S12 | 一方聚合器當輪失敗 | 另一方宣稱仍以單源未核實保留，不遺漏 | I |
| AC-S13 | 宣稱日期早於某聚合器清單涵蓋期 | 該聚合器缺席視為未知，佐證數延續歷史最大值，不掉回 D4 | U |
| AC-S14 | 新聞來源回行銷文、徵才、網站靜態頁 | 濾除；但標題含威脅語意的「career-themed phishing」類不得誤殺 | U |
| AC-S15 | ThreatFox 回應含 `botnet_cc` 且 `confidence_level` 分別為 74、75、90 的 IOC，另有 `cc_skimming` 且 `confidence_level = 90` 的 IOC | `c2HighConfidence` 只計 `botnet_cc` 的 75 與 90（`IOC_HIGH_CONFIDENCE = 75`）；`cc_skimming` 不計；彙總卡仍一日一張 | U |
| AC-S16 | 經相關性過濾的新聞來源，每輪原始項目都不同、保留 0 筆（或同一則重播），連續 9 天 | 不設 `staleDays`、沒有 `source-stale:`、照常計入 `sourcesOk`；健康列備註寫出天數；滿 30 天整仍不逾期，第 31 天起警示「沒有新的保留內容」 | U、I |
| AC-S17 | 同類來源的原始 feed 連續 6 天完全相同（或一直是空的） | 第 5 天不逾期，第 6 天設 `staleDays` 並警示「原始內容已 6 天沒有變化」；原始內容有變的那一輪恢復 | U、I |
| AC-S18 | 診斷檔沒有原始時鐘、遺失或格式不對；或來源當輪失敗 | 以本輪建立基準，不誤判逾期、不動 `sourceLastKept`、整輪不中斷；失敗的輪不推進原始時鐘；原始指紋不出現在任何公開檔 | U、I |

### 13.5 KEV 勒索旗標翻轉

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-V01 | 前一輪快照 `Unknown`、本輪 `Known` | 項目補進本輪、`P0`／`R-KEV-RANSOM` | U |
| AC-V02 | 本輪 KEV 取得失敗 | 不動快照 | U |
| AC-V03 | 單輪翻轉 21 筆（> 20） | 不補進 P0、保留上一輪基準、`cisa_kev` 記降級、`run-status` 有警示；翻轉 20 筆時照常處理 | U |
| AC-V04 | 無基準檔（首次執行）且目錄有大量 `Known` | 不回報任何翻轉，只建立基準 | U |
| AC-V05 | 本輪目錄超過半數缺 `knownRansomwareCampaignUse` 欄位 | 判為結構異常：保留舊基準、不判翻轉、60 天視窗內條目的 `kevRansom` 沿用上一輪 | U |
| AC-V06 | 上一輪基準有 `Known`，本輪全目錄 `Known` 為 0 | 同 AC-V05 | U |

### 13.6 去重

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-D01 | 同一 CVE 出現在 KEV 與 EUVD | 只保留 KEV 一張；兩個來源都在 `sources`；P1 計數不灌水；`corroboration` 不增 | U |
| AC-D02 | RansomLook 99 筆單源（網址皆為 `/recent`） | 不得被併成 1 張 | U |
| AC-D03 | 併入造成標籤改變（`exploited`） | 重判後優先序更新 | U |

### 13.7 隱私與發布

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-P01 | 暗網項目含 email、電話、`.corp` 主機名、私有 IP | 全部遮蔽，遮罩含短雜湊；兩聚合器的同一宣稱仍可交叉比對 | U |
| AC-P02 | 既有封存／上一輪／歷史含未遮蔽個資 | 下次收集自動清理 | I |
| AC-P03 | `docs/` 放入 `TLP:AMBER` 字樣（含全形、HTML 實體、`\u` 跳脫、西里爾／希臘／小型大寫同形字、URL 與雙重 URL 跳脫、CSS 跳脫、多層混用） | 公開守門失敗；leet 寫法與 JSON 內文引用不擋 | U |
| AC-P04 | `docs/` 內檔案或其子物件，與 `docs/` 以外的私有內容（`confirmations/`、`state/`）位元組相同或正規化後重疊（確認清單的白名單欄位除外） | 公開守門失敗 | U |
| AC-P05 | `run-status.json` 含白名單外鍵名 | 失敗 | U |
| ~~AC-P06~~ | （撤銷，M4 第 39 張：儲存庫已公開，不再檢查可見性）私有庫改為 Public | 看門狗開 `repo-visibility` 單 | — |
| AC-P07 | 公開守門失敗 | 不得提交、不得部署 | I |
| AC-P08 | 直推、強制推送、刪除 `main`（含管理員） | 被規則集拒絕（`GH013`） | M |
| AC-P09 | 驗證期間分支被改動 | 合併被 `--match-head-commit` 拒絕 | I |
| AC-P10 | 暗網項目的受害者名稱（含大小寫、全形、空白寫法不同的兩份） | 整個換成同一個遮罩；同項目標題與摘要中的該名稱同換；已遮蔽者再遮蔽結果不變；逐筆網址不含名稱：不論寫法（少了 `www`、`http`、大小寫、子網域）或來源改給受害者官網、`.onion`，落地的都只有聚合器的通用網址；`docs/` 的暗網項目帶著其他網址時公開守門失敗（檢查 6） | U |
| AC-P11 | 暗網項目命中監控名單，名稱遮蔽後寫出 | 判定仍為命中（`matchedCompanies` 有值、優先序與規則代號不變）；任何落地檔案與 `docs/` 都找不到原始名稱；同輪未命中的暗網項目，其簡介原文也不出現在任何落地檔案 | I |
| AC-P12 | 管理員對紅燈（`test` 失敗或無法回報）的 PR 做旁路合併 | 不需額外參數即可合併；`rulesets/rule-suites` 有 `result: bypass` 的紀錄；來源分支被自動刪除 | M |
| AC-P13 | 暗網項目的簡介，一筆未命中監控名單、一筆命中 | 未命中者寫出後 `summary` 為空字串；命中者保留簡介，其中的受害者名稱與個資已遮蔽；再遮蔽結果不變 | U |
| AC-P14 | 確認清單以正式名稱＋集團、`id` 或 `cve` 登錄並命中項目 | 主流程寫出的 `docs/` 通過公開守門；`match` 未知鍵的值出現在 `docs/` 時守門失敗 | I |
| AC-G01 | 確認清單檔案缺失或 JSON 損毀 | 整輪中止、不寫 `latest.json`、不提交、不發布；開 `collector-failure` 單 | I |
| AC-G02 | 列出一次部署 artifact 的全部檔案 | 只有 `docs/` 發布樹（符合 §10.1 路徑白名單）；沒有工作流程檔、原始碼、測試或私有狀態 | I |
| AC-G03 | 公開輸出中出現確認清單 `note` 的文字 | 公開守門失敗 | U |
| AC-G04 | 由分支發出的 PR | 驗證工作流程拿不到任何機密，也沒有部署權限，測試仍只用固定資料全數通過 | M |
| AC-G05 | 檢查發布 job 的權限宣告與可見機密 | 權限僅 `contents: read`、`pages: write`、`id-token: write`；看不到任何跨儲存庫憑證；收集 job、提交 job 與 PR 驗證沒有部署權 | I |
| AC-G06 | 發布 job 連續失敗 | 資料提交不受影響；站台超過 18 小時未更新時 `collector-failure` 告警；恢復後下一輪部署完整樹 | I |
| AC-G07 | 確認清單某筆一輪下來未命中任何項目 | 寫入 `state/confirmation-diagnostics.json` 並開 `confirmation-review` 單；`docs/` 任何檔案都不含該診斷內容 | I |
| AC-G08 | 卡片的確認資訊 | 只顯示 §10.4 白名單欄位 | U |
| AC-G09 | 首次提交資料前的遮蔽 | 含 email、電話、`.corp` 主機名與受害者名稱的暗網項目在第一個資料提交中已遮蔽；遮蔽拋例外的項目被丟棄並計入警示，不出現在任何檔案 | I |
| AC-G10 | 部署 artifact 上傳前 | 內容與守門通過的樹逐檔相同；不同則不上傳 | I |
| AC-G11 | Pages 來源被改成非 GitHub Actions | `ruleset-drift` 告警（「儲存庫被改為 Public」的那一半隨 AC-P06 撤銷） | M |
| AC-G12 | 發布後公開站台的 `generatedAt` | 與剛發布者一致；逾 10 分鐘仍不一致只警示，不使 job 失敗 | I |
| AC-G13 | 確認清單條目撤回，`retracted_reason` 有內容 | 卡片只顯示「已撤回」與 `retracted_at`；`docs/` 任何檔案都不含撤回原因文字（否則守門檢查 4 失敗）；撤回原因短於 8 字（如「誤認」）時，成為 `docs/` 某個 JSON 字串的整值仍使守門失敗 | U |

### 13.8 前端

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-F01 | 資料欄位含 `<script>`、引號、`javascript:` 網址 | 全部跳脫或拒絕，不執行 | E |
| AC-F02 | 以固定資料繪製每個分頁 | 無例外、無空殼 | E |
| AC-F03 | `latest.json` 載入失敗 | 頁首顯示錯誤並可重試；依賴主資料區塊隱藏 | E |
| AC-F04 | 某月封存 404 | 顯示錯誤、可重試、不快取失敗 | E |
| AC-F05 | `generatedAt` 距今超過 SLO | 燈號 `STALE`；離線 `OFFLINE` | E |
| AC-F06 | 5 分鐘輪詢拿到相同資料 | 不重繪、不重置分頁／篩選／捲動 | E |
| AC-F07 | `localStorage` 拋例外 | 頁面仍正常運作 | E |
| AC-F08 | `run-status.json` 的 `generatedAt` 與 `latest.json` 不同 | 不採用 | E |
| AC-F11 | 列印預覽 | 內容可讀 | M |
| AC-F12 | 手機寬度 | 底部導覽可用，每個按鈕有完整可及名稱 | M |
| AC-F13 | 連續載入兩次；吉祥物圖片載入失敗 | 兩次的主值班不同；圖片隱藏，版面與資料呈現不受影響 | E |
| AC-F14 | P1 含其他規則的項目、期限未到的 `R-KEV`、期限已過的 `R-KEV` | 「P0/P1 情資」頁依序是其他規則 → 期限未到 → 收合群組；期限已過的只出現在群組內；P1 標題為總張數；沒有期限已過的項目時不輸出群組；總覽「最新高風險」同序 | U |
| AC-F15 | 展開「其餘 KEV」群組後：同一份資料重繪、切換語言、換新資料、列印 | 前兩者維持展開；換新資料回到收合；列印前展開、列印後只關回原本關著的 | U |

### 13.9 衍生產出（M5）

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-X01 | 先制簡報：當期範圍外項目 | 不入簡報；未核實宣稱只列「待釐清」 | U |
| AC-X02 | 先制簡報：無資產證據 | 只要求盤點，不宣稱已有或逾期資產 | U |

### 13.10 流程與告警

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-O01 | 先制簡報（或其他衍生元件）拋例外 | 主資料照寫；對應 `run_warning`；該元件檔案維持上一輪（M5 隨先制簡報實作與驗收，§15.1） | I |
| AC-O02 | 歷史檔損毀 | 整輪中止，不寫 `latest.json` | I |
| AC-O03 | `source_ledger` 欄位是非數字或非物件 | 當 0／空帳，不中止 | U |
| AC-O04 | 收集 job 或提交 job 失敗 | 開 `collector-failure` 單，註明失敗步驟與保留資料的 PR 或分支 | M |
| AC-O05 | 公開站台超過 18 小時沒有新資料 | 看門狗開單 | M |
| AC-O06 | 排程執行被較新的排程取代 | 不開失敗單 | I |
| AC-O07 | 恢復正常 | 對應告警單自動關閉 | M |
| AC-O08 | 兩個部署（收集後部署、人工部署）競爭 | 站台資料不倒退 | M |
| AC-O09 | 連續 30 天的 Actions 用量（本庫各 job 的執行時間進位到整分鐘後加總,§11） | 判定函式：≤ 3,000 分鐘；超過 2,400 分鐘為 `failing`（剛好 2,400 不算）；取不到用量資料只警示。M4 第 39 張起工作流程只量測、不據以開單（公開庫不計費） | U＋M（預算是否守住以每月實測為準） |
| AC-O10 | 部署完成 / 部署未完成 | 完成後向 healthchecks.io 回報；未完成不回報，超過 period＋grace（16 小時）無 ping 時外部服務通知；ping 失敗只警示，不使 job 失敗 | M |
| AC-O11 | 跑一輪，封存目錄有本輪重寫、未重寫與讀不了的月檔 | `state/source-diagnostics.json` 的 `archiveMonths` 逐月列出筆數與位元組，位元組等於實際檔案大小；`archiveBytesTotal` 是合計；本輪刪除的過期月檔不在其中 | M |
| AC-O12 | 某月檔的位元組等於門檻；多 1 位元組 | 前者沒有警示；後者 `run-status.json` 的 `warnings` 有 `archive-size:` 開頭的一句，資料品質告警判為異常 | M |
| AC-O13 | 月檔超過門檻的那一輪 | 寫出的檔案、`latest.json` 的項目、丟棄數與來源統計都和沒超過時相同（只多警示） | M |

### 13.11 整體驗收（上線門檻）

1. 以 2026-05～10 的封存當作回放輸入（預設監控名單資料集），新系統產出與既有系統**逐筆一致**，僅允許下列**預期差異**（以 2026-10-19 的封存計；必須逐筆出現在回放差異報告中，欄位範圍見 AC-C02）：（a）決議 D-2、V-1：258 筆 ThreatFox／OTX 彙總卡：`action` 由 `HUNT` 變 `T-04`、`owner` 由「SOC L2(Detection Queue)」變「SOC → IT 基礎架構」、`sla` 由「本週」變「24h」、`assessment.action` 由「僅記錄」變「建議納入日報」，其餘欄位不變（封存無 `iocStats`，故不會出現 `T-06`）；（b）決議 D-3、V-1：1 筆（`5787050de02e8b8b`，Intron Technology Holdings）：`admiralty` 由 `D3` 變 `D5`、`confidence` 由 `credible` 變 `unverified`、`priorityRule` 由 `R-RESEARCH` 變 `R-UNVERIFIED`、`assessment.verify` 由「需人工覆核」變「未核實」、`assessment.twLevel` 由「高」變「無」（`twNote*` 隨之清空）、`assessment.action` 由「僅記錄」變「需交叉驗證」；`assessment.confLevel`（低）與 `action`（`T-05`）不變。
2. 同一組輸入執行兩次，產出（排除 `generatedAt`）位元組相同。
3. 所有 AC 的自動化項目綠燈；人工項目有簽核紀錄。
4. 連續 7 天、14 輪排程中，無關鍵來源靜默漏收，且告警都能正確開關。
5. **公開面驗收**：抓取公開站台的全部檔案，搜尋私有特徵字串（確認清單備註與撤回原因、來源帳數值與人工依據、原始碼識別字如 `classify_priority`），命中數必須為 0。做法是 `tools/audit_pages.py`（M4 第 14 張）：檔案清單以最近一次部署的 artifact `github-pages` 為準（Pages 每次整站替換，artifact 就是站台提供的檔案；下載它需要登入 GitHub，放在工具外），逐檔與 artifact 位元組比對，公開守門跑在下載的內容上，另以公開爬取交叉核對、私有路徑探測須回 404。來源帳這一項由整輪測試保證：帳與人工檔都有內容時，`docs/` 下找不到帳的欄位名、附註字樣與 `manual_basis` 原文，且帳累積幾輪前後卡的等級與理由完全相同（`tests/test_pipeline.py` 的 `RoundTest`）。

### 13.12 零相依與工程約束

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-Z01 | 掃描後端與測試的全部 `import` | 只有標準函式庫模組；專案內沒有 `requirements*.txt`、`pyproject.toml`、`Pipfile` 等相依宣告 | U |
| AC-Z02 | 前端測試的相依 | 只用 Node 內建模組，沒有 `package.json` 相依 | U |
| AC-Z03 | 自寫 feed 解析器遇畸形 XML、非法字元、超大回應、DTD | 依 AC-S03、AC-S09 的行為處理，不崩潰、不外洩實體內容 | U |
| AC-Z04 | 自寫日期解析器遇各式格式（RFC 2822、ISO、時區縮寫、AM／PM、無時區） | 皆得到帶時區的時間；未來日期不被採信 | U |

### 13.13 規則變更紀律

| 編號 | 情境 | 預期 | 測試 |
|---|---|---|---|
| AC-C01 | PR 改動判定層相關檔案，說明內文缺「還原方式」或「連帶影響的項目」 | 說明內文檢查失敗，不得合併 | I |
| AC-C02 | 執行回放工具 | 對同一批輸入跑舊、新兩版判定層，輸出逐項差異清單，欄位含 `priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`（含 `twNote*`）、`transitionStatus`，並列 KPI 鍵數值差異；差異為空，或每一筆都在 PR 內逐筆說明 | I |
| AC-C03 | 程式內宣告式規則表序列化後與黃金檔內容不同，或程式內 `rulesVersion` 不等於黃金檔的 `rulesVersion` | 測試失敗 | U |
| AC-C04 | `latest.json` 頂層 | 含 `rulesVersion`，且等於程式內常數 | U |
| AC-C05 | **黃金檔驅動測試**：對黃金檔每一列的 `probe`（`admiralty.sourceReliability` 另對每個 `members` 逐一）執行判定函式 | 輸出必須等於該列的 `result`／`expect`；若輸出落在**其他列**（後列遮蔽前列，或前列條件過寬）也算失敗 | U |
| AC-C06 | 黃金檔的完整性 | 每一列都有 `probe`；有 `negativeProbes` 的列，其反例輸出符合各自的 `expect`；沒有探針的列 → 失敗 | U |
| AC-C07 | 黃金檔頂層結構 | 必須含 `priorityRules`、`admiralty`、`assessment`、`sop`、`kpiClassification`、`transition`、`confirmation`（對應 §6.5、§6.4、§6.7、§6.6、§6.8、§6.9、§5.6）；缺任何一節 → 失敗 | U |
| AC-C08 | PR 相對 `main` 的黃金檔變更 | 內容（扣除 `rulesVersion` 欄）有改動但版本未遞增 → CI 失敗；版本遞增但內容無改動（空遞增）→ CI 失敗 | I |
| AC-C09 | PR 說明內文所附的回放差異報告筆數與 KPI 差異筆數 | 任一不等於回放工具實際輸出的筆數（含說明內文缺該行；KPI 差異以基準參照的封存回放）→ 說明內文檢查失敗 | I |

---

## 14. 非功能需求

| 類別 | 要求 |
|---|---|
| 可靠度 | 單輪成功率 ≥ 95%；任何一輪失敗不丟棄已採集資料（PR 保留待處理） |
| 時效 | 排程觸發後 10 分鐘內完成收集；整輪不超過 9 分鐘預算 |
| 資源 | 單一 HTTP 回應 ≤ 10 MB；單輪對外請求遵守各來源速率限制（NVD 無金鑰每 30 秒 5 次、有金鑰每 30 秒 50 次） |
| 可重現 | 判定層純函式；保留版本化規則參數以便歷史重算 |
| 可稽核 | 每個判定可由 `priorityRule`、`admiraltyBasis`、`transition` 與確認清單說明 |
| 可攜 | 後端零第三方相依；前端無建置步驟 |
| 可存取 | 不得只靠顏色表達狀態；尊重減少動態效果；鍵盤可操作 |
| 國際化 | 正體中文為主、英文為輔；時間一律臺北時區 |
| 安全 | 最小權限；發布 job 不持跨儲存庫憑證；部署 artifact 只含 `docs/`；固定第三方 Actions 版本；輸入視為不受信任 |
| 容量 | 封存單月檔原估約 1,800 筆；**實測**（2026-12-30）：`2026-12.json` 3,038 筆、7.0 MB（站台以 gzip 傳送約 0.4 MB），全部月檔合計 9.3 MB。每輪量測各月檔的筆數與位元組，寫進 `state/source-diagnostics.json`；單一月檔**嚴格大於** `params.archiveMonthWarnBytes`（20 MB）時發 `archive-size:` 警示並開 `data-quality` 單（§11），**不設硬上限**：收集與發布照常，超過後由擁有者決定縮減做法或調高門檻（M4 第 44 張）；項目 120 天、每日檔 120 天、輪次 180 筆為上限 |
| 規模 | 預期讀者為內部 SOC 數十人（決議 7）；Pages 靜態站台足夠；讀者超過數百人或需要正式 SLA 時須重新評估（§15.2） |
| 可用性 | 盡力而為，無 SLA；新鮮度目標：資料以 `generatedAt` 計不超過 18 小時（兩輪排程加觸發延遲） |
| Actions 用量 | 每月 ≤ 3,000 分鐘（決議 N-4）；M3 起每月實測並記錄，超過 80% 時提醒 |

---

## 15. 重製時的範圍建議與值得重新裁量之處

### 15.1 分期（依 §0 決議修訂）

| 期 | 範圍 | 完成標準 |
|---|---|---|
| **M0 前置** | 建立私有庫；**驗證帳號方案能從私有庫發布公開 Pages**；Pages 來源設為 GitHub Actions；規則集（僅 PR、check `test`）、secret scanning 與 push protection、Dependabot、Actions 固定 SHA；**個資遮蔽模組先於任何資料寫入**（INV-44）；一個空的「守門→部署→部署後核對」端到端流程；發布器介面（§3.5 R-2） | 儲存庫 Private、站台公開（M0 當時；2026-12 起儲存庫公開，§3.5）；空內容可通過守門並部署；INV-43、44、45、47、49、53 |
| **M1 核心** | 來源：KEV、TWCERT（含 `twcert_news`）、Ransomware.live＋RansomLook（含雙聚合器交叉）、核心新聞 RSS。判定層完整（§6 全部規則，用固定資料測試）。確認清單（缺檔或損毀即中止、白名單欄位）。`latest.json`（含 `rulesVersion`）。前端：總覽、P0／P1、臺灣、暗網、來源健康。公開守門完整版與發布流程。規則表黃金檔 | INV-01～13、40～44、49～54、70、71；AC-R、AC-A（AC-A10、AC-A12 的自動欄位與同時寫入部分見 M3）、AC-N、AC-G01～G13、AC-P、AC-Z、AC-C01、AC-C03～C09；核心來源的 AC-S |
| **M2 狀態與群組** | 封存、歷史、KPI、升降級與 `NEW`、可設定的監控名單與 KPI 群組、群組分頁（預設電子業）、KEV 勒索旗標翻轉、回放工具 | AC-T、AC-K、AC-W、AC-V、AC-D、AC-C02；INV-20～32（其中 INV-20、21、23 已於 M1 的來源契約外殼完成；INV-31 的實體是先制簡報的每日歸檔，屬 M5） |
| **M3 營運** | 看門狗與告警（含 `ruleset-drift`、`confirmation-review`；`repo-visibility` 已於 M4 第 39 張移除）；來源帳拆檔與自動欄位（拆檔與讀取端已於 M1 完成，M3 做自動欄位的計算與同時寫入）；外部存活回報（回報本身已於 M0 上線，M3 補「停止回報後確實通知」的驗證）；`run-status` 與前端新鮮度、降級顯示；**Actions 用量實測** | AC-O02～O10（AC-O01 的對象是先制簡報，隨它移到 M5；**狀態：有條件完成**，待擁有者的三項——AC-O10 的通知驗證、規則集旁路名單的線上比對、舊庫的 Actions 用量——見 `reports/m3-acceptance.md` §5）、AC-F03～F08、AC-A10、AC-A12 |
| **M4 來源擴充** | NVD、EUVD、EPSS 富化、MSRC、Fortinet、CISA ICS、OT 與微軟專區、其餘 RSS 與各國 CERT、ThreatFox／OTX／GreyNoise（可選金鑰） | 其餘 AC-S；§13.11 回放驗收。註：EPSS、CVSS、OT 相關**規則**在 M1 就以固定資料實作並測試，M4 才接資料來源 |
| **M5** | 先制簡報（決議 D-4；每月人工評鑑已移出範圍）。M5 完成後依 §15.4 讓舊庫退場 | AC-X01～X02、AC-O01 |
| **範圍外** | PCS、實驗 II、企業脈絡、OSV、Shadowserver、X | 見 §8.3 接縫 |

### 15.2 現行行為中值得重新裁量之處

| 項目 | 現況 | 建議 |
|---|---|---|
| Google News 鏡像來源 | 多個官方 feed 已死，改走鏡像，降噪成本高 | 評估是否保留；或改用付費／官方 API |
| IOC 類處置的實際價值 | `T-04`／`T-06` 只作用於每日一張的彙總卡，不攜帶逐筆 IOC（決議 D-2） | 若 SOC 要真正自動阻擋，需另做 IOC 匯出或訂閱介面，屬本專案範圍外 |
| 零相依的代價 | 已決議維持；日期、XML、HTTP 重試皆自寫（收集器約 4,400 行） | 把省下的依賴風險換成測試投資：AC-Z01～Z04 與惡意輸入測試不可省 |
| 庫內公開 | 儲存庫公開後，`confirmations/`、`state/`、票、報告、日誌與 artifact 任何人可讀；誤放非公開資訊即外洩，且 git 歷史收不回 | §3.5、§10.2：庫內只放可公開的內容、平台機密掃描與推送保護、合併前掃描；需要記非公開依據時啟用 §3.5 的拆庫接縫 |
| 看門狗與收集器同庫 | 沒有「不同庫」的獨立性 | 以公開站台 `generatedAt` 為判準，並把外部 dead-man's switch 升為「應」（§11） |
| 站台揭露判定概要 | 規則代號與 Admiralty 理由在站台上可見 | 刻意透明（§0 N-1）；若日後想隱藏，需改前端顯示，但卡片仍須能被分析師稽核 |
| 規則變更不需第二人核准 | 決議 6：擁有者自行合併 | 回放報告與還原方式是唯一的制衡；若團隊擴大，改為 CODEOWNERS 要求第二人核准 |
| 規模假設 | 決議 7：數十人、無 SLA | 讀者數百人以上或需要正式 SLA，須評估 CDN 與備援，並重新檢視月封存檔大小（原估單月約 1,800 筆，2026-12 實測 3,038 筆、7.0 MB；超過 20 MB 時警示，見 §14；M4 第 44 張） |
| 來源帳混存 | 人工與機器欄位在同一檔 | 已在 §5.9 拆檔；自動欄位計算已重寫（M3 第 10 張，`source_ledger.next_auto`） |
| 排程延遲 | 觸發延遲不受保證 | 考慮增加一輪或自管排程 |
| 吉祥物輪值 | 純裝飾，7 組各 3 規格圖 | 已決議保留（見 F-13） |
| 儲存 | git 內 JSON | 若需查詢或多使用者，改用資料庫與 API（本次決議為不改） |

### 15.3 開放問題與決議

**架構層級的問題已全部決議**（詳見 §0）：服務對象、實驗 II 與 PCS、儲存與託管、後端相依、原始碼公開、私有輸入取得方式、規則變更裁定、使用規模、撤回原因、Actions 用量、發布庫。

**細節決議已全部完成**（詳見 §0）：D-1 規則順序、D-2 SOP 代號、D-3 資訊可信度 5、D-4 M5 範圍、D-5 存活監控、D-6 Owner 與 SLA、D-7 高信心 C2 定義、D-8 保留代號。

**動工時須驗證的前提**（不是待決問題，而是各階段的第一個實證步驟）

| 階段 | 驗證項目 |
|---|---|
| M0 | 帳號方案確實能從私有庫發布公開 Pages；healthchecks.io 帳號與 check 已建立 |
| M1 | 以現行系統的 2026-05～10 封存回放，差異只限 §13.11 列出的預期差異 |
| M4 | 以 ThreatFox 實際回應（含 `Auth-Key`）建立固定資料，驗證 `iocStats` 的計算與 AC-S15 |

### 15.4 舊庫退場與切換

重製期間新舊兩庫並行:兩邊每天在同一時刻各收集兩輪,各有自己的站台與告警。本節規定舊庫（`DailySOCVitamin`）何時、如何退場（M2 報告 L2-15；擁有者 2026-11-26 裁示）。**在切換日之前,舊庫的排程、站台與設定一律不動。**

**切換時機**：**M5 完成之後**。舊庫有新庫在 M4（NVD、OTX、GreyNoise、ThreatFox 等來源）與 M5（先制簡報）才具備的功能,提早停會出現空窗。並行期間舊庫多耗的 Actions 分鐘數,自動量測算不到（它只算新庫）,由擁有者從帳務頁人工記錄（決議 N-4,§11「用量實測與提醒」）。

**退場後不再有的功能**（範圍外,§15.1）：PCS、每月人工評鑑的提醒、實驗 II 與方法論告警。舊庫的資料（含 2026-05～08 的月封存、PCS 狀態）留在舊庫,不帶進新庫。

**前提**（全部成立才切換）：

1. M5 驗收完成。
2. 新庫的告警都在線上執行過：收集失敗、站台過期、資料品質與部署、儲存庫可見性／規則集／Pages 來源、確認清單覆核（§11）。
3. 外部存活監控「停止回報後確實通知」已驗證（AC-O10）。
4. `RULESET_READ_TOKEN` 已設定,規則集的旁路名單在線上比對過。

**步驟**（依序；每一步完成才做下一步）：

| # | 動作 | 誰做 | 完成的判準 | 回復方式 |
|---|---|---|---|---|
| 1 | 停用舊庫的排程工作流程：`intel-collect`、`collect-failure-alert`、`ruleset-drift`、`evaluation-reminder`、`methodology-alert`（在 Actions 頁面停用,不改檔）。**不停** `validate-methodology` 與 `deploy-pages`：第 4 步的 PR 驗證與部署要靠它們 | 擁有者 | 下一個排程時刻舊庫沒有新的執行 | 重新啟用工作流程 |
| 2 | 停掉寫入舊庫的**庫外排程**（實驗 II 日報的排程對話等不在 Actions 裡、會往舊庫推送或開 PR 的自動化） | 擁有者 | 一天內舊庫沒有新的提交或 PR | 重新啟用該排程 |
| 3 | 舊庫若有自己的外部存活 check：暫停或刪除（停排程後它必然逾時）。新庫的 check 不動 | 擁有者 | 沒有來自舊庫 check 的通知 | 恢復該 check |
| 4 | 舊站台換成轉址頁：首頁只留一段說明並導向新站台；資料檔留著、不再更新。做法受舊庫自己的檢查限制（`tests/smoke_render.mjs`、`tests/test_methodology.py` 會讀首頁,要求有 CSP、不得有行內指令碼、連結不得是絕對網址）：轉址用 `<meta http-equiv="refresh">`,連結用同網域的相對路徑,並在同一張 PR 調整這兩個測試 | 起草：代理人；合併與部署：擁有者 | 開舊站台網址會到新站台 | 還原該提交並重新部署 |
| 5 | 切換後核對：新站台連續兩輪正常更新；舊庫沒有新的排程執行、提交或 PR；新庫的存活 check 正常；兩輪內沒有誤開的告警單 | 代理人（唯讀） | 四項都成立,結果寫進當時的里程碑報告 | 不成立就依 4 → 1 逆序回復 |
| 6 | 刪除舊庫的機密（各來源的金鑰、存活回報網址、規則集讀取權杖）；新庫不沿用的權杖在發行端作廢 | 擁有者 | 舊庫的機密清單是空的 | 需要時重新設定 |
| 7 | 舊庫設為封存（唯讀）。封存後不能再寫入,工作流程也不再執行,所以排在最後 | 擁有者 | 舊庫顯示為已封存；舊站台網址仍會轉到新站台 | 解除封存 |

**切換失敗時**：任何一步的判準不成立就停在那一步,照該列的方式回復；舊庫重新啟用後,資料從停用的那一刻斷開,**不補**中間的輪次。新庫的收集與站台不受任何一步影響（兩庫沒有共用的狀態）。

**尚未驗證的前提**（切換時先確認）：舊站台與新站台在同一個網域之下（相對路徑的連結才有效）；儲存庫封存後 GitHub Pages 仍繼續提供已部署的內容。

**票與交接檔**：自 M3 第 13 張起放在新庫並納入版本控制——票在 `tickets/rebuild-mN/issues/`,交接檔在 `handoffs/`（都不在 `docs/` 之下,不會被發布）。舊庫 `.scratch/` 裡的票原樣保留,不再更新。

---

## 附錄 A：規則代號索引

| 代號 | 優先序 | 位置 |
|---|---|---|
| `R-KEV-RANSOM` | P0 | §6.5 #1 |
| `R-WATCH-RANSOM-CONFIRMED` | P0 | §6.5 #2a、#3 |
| `R-COMPANY-VERIFY` | P1 | §6.5 #2b |
| `R-KEV` | P1 | §6.5 #4 |
| `R-EXPLOITED-AUTH` | P1 | §6.5 #5 |
| `R-WATCH-HIT` | P1 | §6.5 #6 |
| `R-WATCH-VULN` | P2 | §6.5 #7 |
| `R-EPSS-HIGH` | P2 | §6.5 #9 |
| `R-CVSS-EDGE` | P2 | §6.5 #10 |
| `R-TVN-CRITICAL` | P2 | §6.5 #11 |
| `R-OT-ADVISORY` | P2 | §6.5 #12 |
| `R-TW-RANSOM-CONTEXT` | P2 | §6.5 #13 |
| `R-UNVERIFIED` | P3 | §6.5 #8 |
| `R-RESEARCH` | P3 | §6.5 #14 |

## 附錄 B：常數表

| 常數 | 值 | 用途 |
|---|---|---|
| `KEV_WINDOW_DAYS` | 60 | KEV 近期收錄視窗；旗標翻轉補回天數（附錄 E `params.kevWindowDays`） |
| `RANSOM_WINDOW_DAYS` | 14 | 勒索受害者清單視窗（附錄 E `params.ransomWindowDays`） |
| `NEWS_WINDOW_DAYS` | 4 | 新聞／研究預設視窗（附錄 E `params.newsWindowDays`）；TWCERT 公告的視窗另為 7 天（`params.twcertWindowDays`）、每頻道上限 20（`params.twcertChannelCap`） |
| `KPI_WINDOW_DAYS` | 30 | KPI 滾動視窗 |
| `EVENT_RETENTION_DAYS` | 120 | 歷史與封存保留（附錄 E `params.eventRetentionDays`） |
| `CARRY_DAYS` | 30 | 監控名單廠商漏洞自上一輪與封存延續的天數（§6.11；附錄 E `params.carryDays`） |
| `DAILY_KEEP_DAYS` | 120 | `preempt/` 日檔保留 |
| `INCIDENT_MERGE_DAYS` | 7 | 同一件事件合併天數 |
| `CONFIRMATION_LOOKBACK_DAYS` | 30 | 確認前窗 |
| `CONFIRMATION_REACH_DAYS` | 14 | 確認後窗（company） |
| `CONFIRMATION_GROUP_REACH_DAYS` | 45 | 確認後窗（company＋group） |
| `DARKWEB_LIMIT` | 60 | 顯示清單暗網上限（附錄 E `params.darkwebDisplayLimit`） |
| `DEFAULT_STALE_DAYS` | 30 | 來源多久沒有新資料算「長期無新資料」的預設天數（附錄 E `params.sourceStaleDays`） |
| `STALE_DAYS_BY_KEY`、`STALE_DAYS_BY_CATEGORY` | 見 §4.3 S-10 | 各來源、各類別「多久沒有新資料算異常」的天數（附錄 E `params.sourceStaleDaysByKey`、`params.sourceStaleDaysByCategory`） |
| `QUIET_DAYS_BY_CATEGORY` | `filtered_news`：30 | 另看原始 feed 的類別，以及原始在變時「多久沒有新的保留內容算異常」的天數（§4.3 S-10；附錄 E `params.sourceQuietDaysByCategory`；M4 第 40 張） |
| 新聞來源的數量上限 | 30（DataBreaches.net 為 20） | 每個新聞來源過濾後最多收幾則（附錄 E `params.newsSourceCaps`） |
| `SHORT_MIN_SUMMARY` | 10 | 沒有網址且摘要短於此字數算內容不足（§6.4；附錄 E `params.shortSummaryMinChars`） |
| `RUN_BUDGET_SEC` | 540 | 整輪時限 |
| `NONCRITICAL_SOURCE_BUDGET_SEC` | 30 | 非關鍵且未明列的來源的時間預算（§4.1；M4 第 01 張） |
| `MAX_RESPONSE_BYTES` | 10 MiB | 回應大小上限 |
| `EPSS_MIN_COVERAGE` | 0.5 | EPSS 覆蓋率下限 |
| `KEV_FLIP_SUSPECT_THRESHOLD` | 20 | 旗標翻轉可疑門檻（§6.5.1，嚴格大於；附錄 E `params.kevFlipSuspect`） |
| `KEV_FLIP_DAYS` | 60 | 翻轉紀錄保留與舊條目補進的天數（§6.5.1；附錄 E `params.kevFlipDays`） |
| `SITE_STALE_HOURS` | 18 | 公開站台 `latest.json` 的 `generatedAt` 超過這個小時數即告警（§11、INV-54；附錄 E `params.siteStaleHours`） |
| `MIN_SOURCE_RATIO` | 0.7 | 可用來源（總數 − 未設定）中正常的比例低於此值即開 `data-quality` 單（§11；附錄 E `params.minSourceRatio`） |
| `ACTIONS_BUDGET_MINUTES` | 3000 | 連續 30 天的 Actions 用量預算（分鐘；決議 N-4；只算本庫；附錄 E `params.actionsBudgetMinutes`） |
| `ACTIONS_ALERT_MINUTES` | 2400 | 用量嚴格大於此值即開用量提醒單（AC-O09；附錄 E `params.actionsAlertMinutes`） |
| `ACTIONS_WINDOW_DAYS` | 30 | 用量的滑動視窗天數（附錄 E `params.actionsWindowDays`） |
| `ARCHIVE_MONTH_WARN_BYTES` | 20,000,000 | 單一月封存檔的位元組嚴格大於此值即發 `archive-size:` 警示（§11、§14；附錄 E `params.archiveMonthWarnBytes`） |
| `NVD_PAGE_SIZE` | 2000 | NVD 單頁 |
| `NVD_MAX_EXTRA_PAGES` | 4 | NVD 額外頁數 |
| `NVD_PAGE_INTERVAL_SEC` | 6／0.6 | 無／有金鑰 |
| `EUVD_WINDOW_DAYS` | 21 | EUVD 視窗（看遭利用日期；`params.euvdWindowDays`） |
| `CSAF_CAP` | 40 | CISA ICS 上限 |
| `PSIRT_CAP` | 15 | PSIRT 個別列出上限 |
| `history.runs` 保留 | 180 | 輪次摘要 |
| `runsSummary` | 12 | `latest.json` 內輪次摘要 |
| EPSS 優先序門檻 | 0.5 | `R-EPSS-HIGH` |
| CVSS 門檻 | 9.0 | `R-CVSS-EDGE`、`R-TVN-CRITICAL` |

## 附錄 C：來源 `sourceKey` 全表

`cisa_kev`、`twcert`、`twcert_news`、`cisa_ics`、`psirt_msrc`、`psirt_fortinet`、`nvd`、`euvd`、`ransomware_live`、`ransomlook`、`news_bleeping`、`news_therecord`、`news_hackernews`、`news_securityweek`、`news_csn`、`news_reuters`、`news_databreaches`、`research_unit42`、`research_mandiant`、`research_dragos`、`ot_securityweek`、`ot_industrialcyber`、`ot_darkreading`、`research_nozomi`、`research_sansics`、`research_team82`、`cert_jpcert`、`cert_certeu`、`cert_enisa`、`cert_nukib`、`threatfox`、`otx`、`epss`、`greynoise`、`community`。

## 附錄 D：既有實作對照

| 本規格章節 | 既有檔案 | 備註 |
|---|---|---|
| §4 收集 | `collector/collect.py`（`collect_*`、`RSS_SOURCES`、`fetch`、`parse_feed`、`guarded`） | |
| §5.6、§6.3 宣稱與確認 | `collector/claims.py`、`collector/confirmed_incidents.json` | 確認清單移到 `confirmations/`（與程式同在本庫，不上站台） |
| §5.9 來源帳 | `collect.py`：`_load_source_ledger`、`_apply_source_track_record`；`pcs.py`：`_update_source_ledger` | 自動欄位計算已重寫（`collector/source_ledger.py` 的 `next_auto`；M3 第 10 張） |
| §6 判定 | `collect.py`：`classify_priority`、`admiralty_rate`、`assess`、`finalize`、`event_kinds`、`apply_transitions`、`dedupe_items` | |
| §6.8 KPI | `collect.py`：`_incident_starts`、`compute_kpis` | 需泛化為可設定群組 |
| §6.5.1 KEV 翻轉 | `collect.py`：`kev_ransom_flips`、`kev_flag_anomaly`、`apply_kev_ransom_flips` | 快照沿用 `state/kev-ransom-flags.json` |
| §7.2 封存 | `collect.py`：`update_archive`、`_refresh_archived` | |
| §8.1 先制簡報 | `collector/preempt.py` | M5 |
| §8.2 每月評鑑（已移出） | `collector/evaluate.py`、`evaluation/README.md` | 不實作，見 §8.3 |
| §9 前端 | `docs/index.html`、`docs/app.js`、`docs/style.css`、`docs/assets/*.webp` | 移除 PCS 分頁；保留吉祥物輪值（F-13）；文字改讀 `watchlistMeta` |
| §10.1 公開守門 | `collector/tlp_guard.py` | 沿用其正規化與比對手法；比對範圍改為 `docs/` 對 `confirmations/`、`state/`；新增部署後核對；比對時納入 `retracted_reason` |
| §7.4、§11 發布與告警 | `collector/alert_state.py`、`.github/workflows/*.yml` | 既有流程大致沿用；`deploy-pages.yml` 增加部署後核對；新增 `confirmation-review`、`rulesVersion` 檢查、Actions 用量提醒 |
| 驗收 | `tests/test_*.py`、`tests/smoke_render.mjs`、`tests/fixtures/*` | `test_pcs_*`、`test_expii_*`、`tests/expii_gate.py` 不適用 |
| 範圍外 | `collector/pcs.py`、`pcs_config.json`、`expii_*`、`reports/`、`collect_osv`、`evaluate.py`、`evaluation/` | 見 §8.3 |

## 附錄 E：規則表黃金檔內容（`tests/golden/rules-table.json`）

黃金檔由程式內的宣告式規則表序列化而成（§6.13），涵蓋 §5.6、§6.4～§6.9 全部規則表（決議 V-3）。**規則表任一處與此檔不同，測試即失敗**（AC-C03）；每一列的 `probe` 是可執行的最小輸入，由黃金檔驅動測試逐列驗證（AC-C05、AC-C06）。下列為 `rulesVersion = "2026-12-31b"` 的內容,與 `tests/golden/rules-table.json` 逐字相同(由 `tests/test_rules_golden.py` 的 `SpecAppendixETest` 鎖住;黃金檔改動時,把檔案內容整份貼回這裡)。`specRef` 指向本規格書章節。

```json
{
  "schemaVersion": 1,
  "rulesVersion": "2026-12-31b",
  "probeNote": "probe 為判定函式的輸入快照(欄位名同 §5.2);衍生量以直接注入的測試縫提供,使每列只受自己的條件影響。優先序規則列的預期輸出就是該列自己的 key、id、priority;negativeProbes 的預期輸出為 expectKey。",
  "params": {
    "epssHigh": 0.5,
    "cvssCritical": 9.0,
    "iocHighConfidence": 75,
    "iocC2ThreatTypes": [
      "botnet_cc"
    ],
    "kpiWindowDays": 30,
    "incidentMergeDays": 7,
    "confirmationLookbackDays": 30,
    "confirmationReachDays": 14,
    "confirmationGroupReachDays": 45,
    "aggregatorDateToleranceDays": 2,
    "aggregatorVictimSubstringMinLen": 6,
    "eventRetentionDays": 120,
    "carryDays": 30,
    "kevFlipSuspect": 20,
    "kevFlipDays": 60,
    "siteStaleHours": 18,
    "minSourceRatio": 0.7,
    "actionsBudgetMinutes": 3000,
    "actionsAlertMinutes": 2400,
    "actionsWindowDays": 30,
    "archiveMonthWarnBytes": 20000000,
    "kevWindowDays": 60,
    "ransomWindowDays": 14,
    "newsWindowDays": 4,
    "twcertWindowDays": 7,
    "twcertChannelCap": 20,
    "cisaIcsWindowDays": 7,
    "cisaIcsCap": 40,
    "psirtWindowDays": 7,
    "psirtCap": 15,
    "nvdWindowDays": 3,
    "nvdCap": 10,
    "epssMinCoverage": 0.5,
    "euvdWindowDays": 21,
    "darkwebDisplayLimit": 60,
    "sourceStaleDays": 30,
    "shortSummaryMinChars": 10,
    "sourceStaleDaysByKey": {
      "cisa_kev": 1,
      "ransomware_live": 1,
      "ransomlook": 1,
      "epss": 1,
      "nvd": 2,
      "psirt_fortinet": 40
    },
    "sourceStaleDaysByCategory": {
      "filtered_news": 5,
      "mirror_research": 14
    },
    "sourceQuietDaysByCategory": {
      "filtered_news": 30
    },
    "newsSourceCaps": {
      "news_bleeping": 30,
      "news_therecord": 30,
      "news_hackernews": 30,
      "news_securityweek": 30,
      "news_databreaches": 20,
      "news_csn": 30,
      "research_unit42": 10,
      "research_mandiant": 10,
      "ot_securityweek": 8,
      "ot_industrialcyber": 8,
      "cert_jpcert": 8,
      "cert_certeu": 8,
      "cert_nukib": 8,
      "cert_enisa": 8,
      "research_dragos": 10,
      "research_nozomi": 8,
      "research_sansics": 6,
      "research_team82": 10,
      "ot_darkreading": 8
    },
    "newsSourceWindowDays": {
      "research_unit42": 14,
      "research_mandiant": 14,
      "ot_securityweek": 14,
      "ot_industrialcyber": 14,
      "cert_jpcert": 14,
      "cert_certeu": 14,
      "cert_nukib": 30,
      "cert_enisa": 30,
      "research_dragos": 14,
      "research_nozomi": 30,
      "research_sansics": 30,
      "research_team82": 30,
      "ot_darkreading": 14
    }
  },
  "priorityRules": [
    {
      "order": 1,
      "key": "P0-KEV-RANSOM",
      "id": "R-KEV-RANSOM",
      "priority": "P0",
      "when": "kev AND kevRansom",
      "specRef": "6.5 #1",
      "probe": {
        "tags": [
          "kev"
        ],
        "kevRansom": true
      },
      "negativeProbes": [
        {
          "probe": {
            "tags": [
              "kev"
            ],
            "kevRansom": false
          },
          "expectKey": "P1-KEV"
        },
        {
          "probe": {
            "tags": [],
            "kevRansom": true
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 2,
      "key": "P0-CONFIRMED-LEAKSITE",
      "id": "R-WATCH-RANSOM-CONFIRMED",
      "priority": "P0",
      "when": "leak_claim AND NOT is_vuln AND independently_confirmed",
      "specRef": "6.5 #2a",
      "probe": {
        "leakClaim": true,
        "isVuln": false,
        "independentConfirmation": true,
        "matchedCompanies": [
          "c1"
        ],
        "tags": [
          "darkweb",
          "ransom"
        ]
      },
      "negativeProbes": [
        {
          "probe": {
            "leakClaim": true,
            "isVuln": false,
            "independentConfirmation": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "darkweb",
              "ransom"
            ]
          },
          "expectKey": "P1-COMPANY-VERIFY"
        },
        {
          "probe": {
            "leakClaim": true,
            "isVuln": true,
            "independentConfirmation": true,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "darkweb",
              "ransom",
              "vuln"
            ]
          },
          "expectKey": "P2-WATCH-VULN"
        }
      ]
    },
    {
      "order": 3,
      "key": "P1-COMPANY-VERIFY",
      "id": "R-COMPANY-VERIFY",
      "priority": "P1",
      "when": "leak_claim AND NOT is_vuln AND NOT independently_confirmed",
      "specRef": "6.5 #2b",
      "probe": {
        "leakClaim": true,
        "isVuln": false,
        "independentConfirmation": false,
        "matchedCompanies": [
          "c1"
        ],
        "tags": [
          "darkweb",
          "ransom"
        ]
      },
      "negativeProbes": [
        {
          "probe": {
            "leakClaim": false,
            "isVuln": false,
            "independentConfirmation": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "darkweb",
              "ransom"
            ]
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 4,
      "key": "P0-CONFIRMED-INCIDENT",
      "id": "R-WATCH-RANSOM-CONFIRMED",
      "priority": "P0",
      "when": "watch_hit AND ransomish AND NOT is_vuln AND independently_confirmed AND is_incident",
      "specRef": "6.5 #3",
      "probe": {
        "leakClaim": false,
        "matchedCompanies": [
          "c1"
        ],
        "tags": [
          "ransom"
        ],
        "isVuln": false,
        "independentConfirmation": true,
        "isIncident": true,
        "confidence": "confirmed"
      },
      "negativeProbes": [
        {
          "probe": {
            "leakClaim": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "ransom"
            ],
            "isVuln": false,
            "independentConfirmation": true,
            "isIncident": false,
            "confidence": "confirmed"
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "leakClaim": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "ransom"
            ],
            "isVuln": false,
            "independentConfirmation": false,
            "isIncident": true,
            "confidence": "confirmed"
          },
          "expectKey": "P1-WATCH-HIT"
        },
        {
          "probe": {
            "leakClaim": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [],
            "isVuln": false,
            "independentConfirmation": true,
            "isIncident": true,
            "confidence": "confirmed"
          },
          "expectKey": "P1-WATCH-HIT"
        },
        {
          "probe": {
            "leakClaim": false,
            "matchedCompanies": [
              "c1"
            ],
            "tags": [
              "ransom"
            ],
            "isVuln": true,
            "independentConfirmation": true,
            "isIncident": true,
            "confidence": "confirmed"
          },
          "expectKey": "P2-WATCH-VULN"
        }
      ]
    },
    {
      "order": 5,
      "key": "P1-KEV",
      "id": "R-KEV",
      "priority": "P1",
      "when": "kev",
      "specRef": "6.5 #4",
      "probe": {
        "tags": [
          "kev"
        ],
        "kevRansom": false
      },
      "negativeProbes": [
        {
          "probe": {
            "tags": [
              "kev"
            ],
            "kevRansom": true
          },
          "expectKey": "P0-KEV-RANSOM"
        }
      ]
    },
    {
      "order": 6,
      "key": "P1-EXPLOITED",
      "id": "R-EXPLOITED-AUTH",
      "priority": "P1",
      "when": "exploited",
      "specRef": "6.5 #5",
      "probe": {
        "tags": [
          "exploited"
        ]
      },
      "negativeProbes": [
        {
          "probe": {
            "tags": [
              "exploited",
              "kev"
            ],
            "kevRansom": false
          },
          "expectKey": "P1-KEV"
        }
      ]
    },
    {
      "order": 7,
      "key": "P1-WATCH-HIT",
      "id": "R-WATCH-HIT",
      "priority": "P1",
      "when": "watch_hit AND NOT is_vuln AND confidence IN (confirmed, credible) AND is_incident",
      "specRef": "6.5 #6",
      "probe": {
        "matchedCompanies": [
          "c1"
        ],
        "isVuln": false,
        "confidence": "credible",
        "isIncident": true,
        "tags": []
      },
      "negativeProbes": [
        {
          "probe": {
            "matchedCompanies": [
              "c1"
            ],
            "isVuln": true,
            "confidence": "credible",
            "isIncident": true,
            "tags": []
          },
          "expectKey": "P2-WATCH-VULN"
        },
        {
          "probe": {
            "matchedCompanies": [
              "c1"
            ],
            "isVuln": false,
            "confidence": "unverified",
            "isIncident": true,
            "tags": []
          },
          "expectKey": "P3-UNVERIFIED"
        },
        {
          "probe": {
            "matchedCompanies": [
              "c1"
            ],
            "isVuln": false,
            "confidence": "credible",
            "isIncident": false,
            "tags": []
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "matchedCompanies": [],
            "isVuln": false,
            "confidence": "credible",
            "isIncident": true,
            "tags": []
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 8,
      "key": "P2-WATCH-VULN",
      "id": "R-WATCH-VULN",
      "priority": "P2",
      "when": "watch_hit AND is_vuln",
      "specRef": "6.5 #7",
      "probe": {
        "matchedCompanies": [
          "c1"
        ],
        "isVuln": true,
        "tags": [
          "vuln"
        ]
      },
      "negativeProbes": [
        {
          "probe": {
            "matchedCompanies": [
              "c1"
            ],
            "isVuln": false,
            "confidence": "credible"
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "matchedCompanies": [],
            "isVuln": true,
            "tags": [
              "vuln"
            ]
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 9,
      "key": "P3-UNVERIFIED",
      "id": "R-UNVERIFIED",
      "priority": "P3",
      "when": "confidence = unverified",
      "specRef": "6.5 #8",
      "probe": {
        "confidence": "unverified",
        "epss": 0.9
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "credible",
            "epss": 0.9
          },
          "expectKey": "P2-EPSS-HIGH"
        },
        {
          "probe": {
            "confidence": "unverified",
            "epss": 0.9,
            "matchedCompanies": [
              "c1"
            ],
            "isVuln": true
          },
          "expectKey": "P2-WATCH-VULN"
        }
      ],
      "note": "刻意先於 R-EPSS-HIGH(決議 D-1);probe 的 epss=0.9 即鎖住這個順序"
    },
    {
      "order": 10,
      "key": "P2-EPSS-HIGH",
      "id": "R-EPSS-HIGH",
      "priority": "P2",
      "when": "epss >= params.epssHigh",
      "specRef": "6.5 #9",
      "probe": {
        "confidence": "credible",
        "epss": 0.5
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "credible",
            "epss": 0.49
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "credible",
            "epss": "0.9"
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 11,
      "key": "P2-CVSS-EDGE",
      "id": "R-CVSS-EDGE",
      "priority": "P2",
      "when": "cvss >= params.cvssCritical AND edge_keywords hit",
      "specRef": "6.5 #10",
      "probe": {
        "confidence": "credible",
        "cvss": 9.0,
        "edgeKeywordHit": true
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "credible",
            "cvss": 8.9,
            "edgeKeywordHit": true
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "credible",
            "cvss": 9.0,
            "edgeKeywordHit": false
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 12,
      "key": "P2-TVN-CRITICAL",
      "id": "R-TVN-CRITICAL",
      "priority": "P2",
      "when": "sourceKey = twcert AND is_vuln AND cvss >= params.cvssCritical",
      "specRef": "6.5 #11",
      "probe": {
        "confidence": "confirmed",
        "sourceKey": "twcert",
        "isVuln": true,
        "cvss": 9.0,
        "tags": [
          "vuln"
        ]
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "confirmed",
            "sourceKey": "twcert",
            "isVuln": true,
            "cvss": 8.9,
            "tags": [
              "vuln"
            ]
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "confirmed",
            "sourceKey": "news_bleeping",
            "isVuln": true,
            "cvss": 9.0,
            "tags": [
              "vuln"
            ]
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "confirmed",
            "sourceKey": "twcert",
            "isVuln": false,
            "cvss": 9.0
          },
          "expectKey": "P3-RESEARCH"
        }
      ]
    },
    {
      "order": 13,
      "key": "P2-OT-ADVISORY",
      "id": "R-OT-ADVISORY",
      "priority": "P2",
      "when": "ot AND confidence = confirmed AND tier IN (1, 2, 4)",
      "specRef": "6.5 #12",
      "probe": {
        "confidence": "confirmed",
        "tags": [
          "ot"
        ],
        "tier": 4
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "confirmed",
            "tags": [
              "ot"
            ],
            "tier": 3
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "credible",
            "tags": [
              "ot"
            ],
            "tier": 4
          },
          "expectKey": "P3-RESEARCH"
        }
      ],
      "memberProbes": [
        {
          "confidence": "confirmed",
          "tags": [
            "ot"
          ],
          "tier": 1
        },
        {
          "confidence": "confirmed",
          "tags": [
            "ot"
          ],
          "tier": 2
        }
      ]
    },
    {
      "order": 14,
      "key": "P2-TW-RANSOM",
      "id": "R-TW-RANSOM-CONTEXT",
      "priority": "P2",
      "when": "(taiwan_content OR sectors) AND ransomish",
      "specRef": "6.5 #13",
      "probe": {
        "confidence": "credible",
        "tags": [
          "ransom"
        ],
        "taiwanContent": true
      },
      "negativeProbes": [
        {
          "probe": {
            "confidence": "credible",
            "tags": [
              "ransom"
            ],
            "taiwanContent": false,
            "sectors": []
          },
          "expectKey": "P3-RESEARCH"
        },
        {
          "probe": {
            "confidence": "credible",
            "tags": [],
            "taiwanContent": true
          },
          "expectKey": "P3-RESEARCH"
        }
      ],
      "memberProbes": [
        {
          "confidence": "credible",
          "tags": [
            "leak"
          ],
          "sectors": [
            "g1"
          ]
        }
      ]
    },
    {
      "order": 15,
      "key": "P3-RESEARCH",
      "id": "R-RESEARCH",
      "priority": "P3",
      "when": "otherwise",
      "specRef": "6.5 #14",
      "probe": {
        "confidence": "credible"
      },
      "negativeProbes": [
        {
          "probe": {
            "tags": [
              "kev"
            ]
          },
          "expectKey": "P1-KEV"
        }
      ]
    }
  ],
  "admiralty": {
    "shortCircuit": {
      "when": "no url AND summary length < 10",
      "result": {
        "admiralty": "F6",
        "confidence": "unverified"
      },
      "probe": {
        "url": "",
        "summary": "short"
      }
    },
    "sourceReliability": [
      {
        "order": 1,
        "when": "sourceKey IN official",
        "result": "A",
        "members": [
          "cisa_kev",
          "twcert",
          "cisa_ics",
          "cert_jpcert",
          "cert_certeu",
          "cert_enisa",
          "cert_nukib",
          "nvd",
          "euvd"
        ]
      },
      {
        "order": 2,
        "when": "sourceKey startswith psirt_",
        "result": "B",
        "members": [
          "psirt_msrc",
          "psirt_fortinet"
        ]
      },
      {
        "order": 3,
        "when": "sourceKey startswith research_",
        "result": "B",
        "members": [
          "research_unit42",
          "research_mandiant",
          "research_dragos",
          "research_nozomi",
          "research_sansics",
          "research_team82"
        ]
      },
      {
        "order": 4,
        "when": "sourceKey IN securityMedia",
        "result": "B",
        "members": [
          "news_bleeping",
          "news_therecord",
          "news_securityweek",
          "news_hackernews",
          "news_databreaches",
          "ot_securityweek",
          "ot_darkreading"
        ]
      },
      {
        "order": 5,
        "when": "sourceKey IN secondhand",
        "result": "C",
        "members": [
          "news_csn",
          "news_reuters",
          "ot_industrialcyber",
          "twcert_news"
        ]
      },
      {
        "order": 6,
        "when": "sourceKey IN (threatfox, otx)",
        "result": "B",
        "members": [
          "threatfox",
          "otx"
        ]
      },
      {
        "order": 7,
        "when": "sourceKey IN (ransomware_live, ransomlook)",
        "result": "D",
        "members": [
          "ransomware_live",
          "ransomlook"
        ]
      },
      {
        "order": 8,
        "when": "otherwise",
        "result": "C",
        "members": [
          "some_unlisted_source"
        ]
      }
    ],
    "sourceLedgerOverride": {
      "when": "rel != A AND manual_reliability in A-F AND manual_basis non-empty",
      "result": "manual_reliability",
      "probe": {
        "sourceKey": "news_csn",
        "ledger": {
          "manual_reliability": "B",
          "manual_basis": "x"
        }
      },
      "expectRel": "B"
    },
    "infoCredibility": [
      {
        "order": 1,
        "when": "independentConfirmation AND NOT darkweb",
        "result": 1,
        "probe": {
          "tags": [],
          "sourceKey": "news_bleeping",
          "independentConfirmation": true
        }
      },
      {
        "order": 2,
        "when": "victimCountry = TW AND china_markers AND NOT taiwan_keywords AND NOT matchedCompanies AND NOT independentConfirmation",
        "result": 5,
        "probe": {
          "tags": [
            "darkweb"
          ],
          "sourceKey": "ransomware_live",
          "victimCountry": "TW",
          "textChina": true,
          "corroboration": 2,
          "matchedCompanies": []
        },
        "negativeProbes": [
          {
            "probe": {
              "tags": [
                "darkweb"
              ],
              "sourceKey": "ransomware_live",
              "victimCountry": "TW",
              "textChina": true,
              "corroboration": 2,
              "matchedCompanies": [
                "c1"
              ]
            },
            "expectCred": 3
          },
          {
            "probe": {
              "tags": [
                "darkweb"
              ],
              "sourceKey": "ransomware_live",
              "victimCountry": "TW",
              "textChina": true,
              "independentConfirmation": true
            },
            "expectCred": 1
          },
          {
            "probe": {
              "tags": [
                "darkweb"
              ],
              "sourceKey": "ransomware_live",
              "victimCountry": "TW",
              "textChina": true,
              "taiwanKeyword": true,
              "corroboration": 1
            },
            "expectCred": 4
          }
        ],
        "note": "決議 D-3"
      },
      {
        "order": 3,
        "when": "kev",
        "result": 1,
        "probe": {
          "tags": [
            "kev"
          ],
          "sourceKey": "cisa_kev"
        }
      },
      {
        "order": 4,
        "when": "exploited",
        "result": 1,
        "probe": {
          "tags": [
            "exploited"
          ],
          "sourceKey": "euvd"
        }
      },
      {
        "order": 5,
        "when": "sourceKey IN official OR startswith psirt_",
        "result": 2,
        "probe": {
          "tags": [],
          "sourceKey": "cert_jpcert"
        },
        "memberProbesFrom": "admiralty.sourceReliability[1..2].members"
      },
      {
        "order": 6,
        "when": "darkweb AND independentConfirmation",
        "result": 1,
        "probe": {
          "tags": [
            "darkweb"
          ],
          "sourceKey": "ransomware_live",
          "independentConfirmation": true
        }
      },
      {
        "order": 7,
        "when": "darkweb AND corroboration >= 2",
        "result": 3,
        "probe": {
          "tags": [
            "darkweb"
          ],
          "sourceKey": "ransomware_live",
          "corroboration": 2
        }
      },
      {
        "order": 8,
        "when": "darkweb",
        "result": 4,
        "probe": {
          "tags": [
            "darkweb"
          ],
          "sourceKey": "ransomlook",
          "corroboration": 1
        }
      },
      {
        "order": 9,
        "when": "sourceKey IN (threatfox, otx)",
        "result": 3,
        "probe": {
          "tags": [
            "ioc"
          ],
          "sourceKey": "threatfox"
        }
      },
      {
        "order": 10,
        "when": "corroboration >= 2",
        "result": 3,
        "probe": {
          "tags": [],
          "sourceKey": "news_bleeping",
          "corroboration": 2
        }
      },
      {
        "order": 11,
        "when": "otherwise",
        "result": 3,
        "probe": {
          "tags": [],
          "sourceKey": "news_bleeping",
          "corroboration": 1
        }
      }
    ],
    "confidenceMap": {
      "1-2": "confirmed",
      "3": "credible",
      "4-6": "unverified"
    }
  },
  "assessment": {
    "confLevel": [
      {
        "order": 1,
        "when": "cred = 1",
        "result": "高",
        "probe": {
          "cred": 1,
          "rel": "D"
        }
      },
      {
        "order": 2,
        "when": "cred = 2 AND rel IN (A, B)",
        "result": "高",
        "probe": {
          "cred": 2,
          "rel": "B"
        }
      },
      {
        "order": 3,
        "when": "cred = 3 AND rel IN (A, B, C)",
        "result": "中",
        "probe": {
          "cred": 3,
          "rel": "C"
        }
      },
      {
        "order": 4,
        "when": "otherwise",
        "result": "低",
        "probe": {
          "cred": 3,
          "rel": "D"
        }
      }
    ],
    "verify": [
      {
        "order": 1,
        "when": "cred <= 2",
        "result": "已核實",
        "probe": {
          "cred": 2
        }
      },
      {
        "order": 2,
        "when": "cred = 3",
        "result": "需人工覆核",
        "probe": {
          "cred": 3
        }
      },
      {
        "order": 3,
        "when": "otherwise",
        "result": "未核實",
        "probe": {
          "cred": 5
        }
      }
    ],
    "twLevel": [
      {
        "order": 1,
        "when": "matchedCompanies",
        "result": "高",
        "probe": {
          "matchedCompanies": [
            "c1"
          ]
        }
      },
      {
        "order": 2,
        "when": "sourceKey = twcert",
        "result": "高",
        "probe": {
          "sourceKey": "twcert"
        }
      },
      {
        "order": 3,
        "when": "victimCountry = TW AND NOT country_contradiction",
        "result": "高",
        "probe": {
          "victimCountry": "TW",
          "textChina": false
        },
        "negativeProbes": [
          {
            "probe": {
              "victimCountry": "TW",
              "textChina": true
            },
            "expect": "無"
          }
        ],
        "note": "決議 V-1:舊實作直接看 victimCountry"
      },
      {
        "order": 4,
        "when": "taiwan_content",
        "result": "中",
        "probe": {
          "taiwanContent": true
        }
      },
      {
        "order": 5,
        "when": "sourceKey = twcert_news",
        "result": "低",
        "probe": {
          "sourceKey": "twcert_news"
        }
      },
      {
        "order": 6,
        "when": "taiwan tag",
        "result": "中",
        "probe": {
          "tags": [
            "taiwan"
          ]
        }
      },
      {
        "order": 7,
        "when": "sectors",
        "result": "低",
        "probe": {
          "sectors": [
            "semiconductor"
          ]
        }
      },
      {
        "order": 8,
        "when": "otherwise",
        "result": "無",
        "probe": {}
      }
    ],
    "action": [
      {
        "order": 1,
        "when": "priorityRule = R-COMPANY-VERIFY",
        "result": "2h 內複查(不得宣告遭入侵)",
        "probe": {
          "priorityRule": "R-COMPANY-VERIFY",
          "priority": "P1"
        }
      },
      {
        "order": 2,
        "when": "sopCode IN (T-04, T-06)",
        "result": "建議納入日報",
        "probe": {
          "sopCode": "T-04",
          "priority": "P3",
          "cred": 3,
          "twLevel": "無"
        },
        "note": "決議 V-1"
      },
      {
        "order": 3,
        "when": "priority = P0",
        "result": "建議立即告警",
        "probe": {
          "priority": "P0"
        }
      },
      {
        "order": 4,
        "when": "priority = P1",
        "result": "建議納入日報",
        "probe": {
          "priority": "P1"
        }
      },
      {
        "order": 5,
        "when": "priority = P2 AND (twLevel IN (高, 中) OR kev)",
        "result": "建議納入日報",
        "probe": {
          "priority": "P2",
          "twLevel": "高",
          "tags": []
        }
      },
      {
        "order": 6,
        "when": "priority = P2 AND cred >= 3",
        "result": "需交叉驗證",
        "probe": {
          "priority": "P2",
          "twLevel": "無",
          "tags": [],
          "cred": 3
        }
      },
      {
        "order": 7,
        "when": "priority = P2",
        "result": "僅記錄",
        "probe": {
          "priority": "P2",
          "twLevel": "無",
          "tags": [],
          "cred": 2
        }
      },
      {
        "order": 8,
        "when": "priority = P3 AND cred >= 4",
        "result": "需交叉驗證",
        "probe": {
          "priority": "P3",
          "cred": 4,
          "sopCode": "HUNT"
        }
      },
      {
        "order": 9,
        "when": "otherwise",
        "result": "僅記錄",
        "probe": {
          "priority": "P3",
          "cred": 3,
          "sopCode": "HUNT"
        }
      }
    ],
    "srcHealth": [
      {
        "order": 1,
        "when": "sourceStatus IN (ok, derived) OR unknown",
        "result": "OK",
        "probe": {
          "sourceStatus": "ok"
        }
      },
      {
        "order": 2,
        "when": "sourceStatus = unconfigured",
        "result": "Not configured",
        "probe": {
          "sourceStatus": "unconfigured"
        }
      },
      {
        "order": 3,
        "when": "otherwise",
        "result": "Error",
        "probe": {
          "sourceStatus": "error"
        }
      }
    ]
  },
  "sop": [
    {
      "order": 1,
      "when": "priorityRule = R-COMPANY-VERIFY",
      "code": "T-05-VERIFY",
      "owner": "CSIRT / CTI 分析師",
      "sla": "2h 複查",
      "probe": {
        "priorityRule": "R-COMPANY-VERIFY"
      }
    },
    {
      "order": 2,
      "when": "kev AND edge_keywords hit (title + assets)",
      "code": "T-01",
      "owner": "SOC → IT 基礎架構",
      "sla": "24h",
      "probe": {
        "tags": [
          "kev"
        ],
        "edgeKeywordHit": true
      }
    },
    {
      "order": 3,
      "when": "ot AND (kev OR tier IN (1, 4))",
      "code": "T-02",
      "owner": "OT 據點資安窗口",
      "sla": "24h 評估 / 72h 落地",
      "probe": {
        "tags": [
          "ot"
        ],
        "tier": 4
      }
    },
    {
      "order": 4,
      "when": "credential",
      "code": "T-03",
      "owner": "SOC / IAM",
      "sla": "4h",
      "status": "dormant",
      "probe": {
        "tags": [
          "credential"
        ]
      }
    },
    {
      "order": 5,
      "when": "matchedCompanies OR (ransom AND taiwan)",
      "code": "T-05",
      "owner": "CSIRT",
      "sla": "24h",
      "probe": {
        "matchedCompanies": [
          "c1"
        ]
      },
      "memberProbes": [
        {
          "tags": [
            "ransom",
            "taiwan"
          ]
        }
      ]
    },
    {
      "order": 6,
      "when": "kev",
      "code": "T-01",
      "owner": "SOC → IT 基礎架構",
      "sla": "24h",
      "probe": {
        "tags": [
          "kev"
        ]
      }
    },
    {
      "order": 7,
      "when": "darkweb",
      "code": "T-05",
      "owner": "CSIRT(人工複核)",
      "sla": "24h",
      "probe": {
        "tags": [
          "darkweb"
        ]
      }
    },
    {
      "order": 8,
      "when": "ioc AND sourceKey = threatfox AND iocStats.c2HighConfidence > 0",
      "code": "T-06",
      "owner": "SOC L2(Detection Queue)",
      "sla": "24h",
      "probe": {
        "tags": [
          "ioc"
        ],
        "sourceKey": "threatfox",
        "iocStats": {
          "c2HighConfidence": 3
        }
      },
      "note": "決議 D-2、D-6"
    },
    {
      "order": 9,
      "when": "ioc",
      "code": "T-04",
      "owner": "SOC → IT 基礎架構",
      "sla": "24h",
      "probe": {
        "tags": [
          "ioc"
        ],
        "sourceKey": "otx"
      },
      "memberProbes": [
        {
          "tags": [
            "ioc"
          ],
          "sourceKey": "threatfox",
          "iocStats": {
            "c2HighConfidence": 0
          }
        },
        {
          "tags": [
            "ioc"
          ],
          "sourceKey": "threatfox"
        }
      ],
      "note": "決議 D-2、D-6"
    },
    {
      "order": 10,
      "when": "otherwise",
      "code": "HUNT",
      "owner": "SOC L2(Detection Queue)",
      "sla": "本週",
      "probe": {
        "tags": []
      }
    }
  ],
  "kpiClassification": [
    {
      "order": 1,
      "when": "vuln",
      "result": [],
      "probe": {
        "tags": [
          "vuln"
        ],
        "matchedCompanies": [
          "c1"
        ],
        "sectors": [
          "semiconductor"
        ]
      }
    },
    {
      "order": 2,
      "when": "no sectors AND no matchedCompanies",
      "result": [],
      "probe": {
        "tags": [],
        "sectors": [],
        "matchedCompanies": []
      }
    },
    {
      "order": 3,
      "when": "confidence = unverified OR unverifiedClaim",
      "result": [
        "unverified"
      ],
      "probe": {
        "tags": [
          "darkweb"
        ],
        "sectors": [
          "semiconductor"
        ],
        "confidence": "unverified"
      }
    },
    {
      "order": 4,
      "when": "NOT is_incident",
      "result": [],
      "probe": {
        "tags": [
          "ransom"
        ],
        "sectors": [
          "semiconductor"
        ],
        "confidence": "credible",
        "isIncident": false
      }
    },
    {
      "order": 5,
      "when": "ransom OR leak → add ransomLeak",
      "result": [
        "ransomLeak",
        "semi"
      ],
      "probe": {
        "tags": [
          "ransom"
        ],
        "sectors": [
          "semiconductor"
        ],
        "victimGroups": [
          "semiconductor"
        ],
        "confidence": "confirmed",
        "isIncident": true
      }
    },
    {
      "order": 6,
      "when": "add kpiKey of victim groups and keyword sectors",
      "result": [
        "ems"
      ],
      "probe": {
        "tags": [],
        "sectors": [
          "electronics"
        ],
        "victimGroups": [
          "electronics"
        ],
        "confidence": "confirmed",
        "isIncident": true
      }
    },
    {
      "order": 7,
      "when": "group A suppressKeywordOnly B AND victims only in A AND B only by keyword → drop B",
      "result": [
        "big5"
      ],
      "probe": {
        "tags": [],
        "sectors": [
          "big5"
        ],
        "victimGroups": [
          "big5"
        ],
        "keywordSectors": [
          "electronics"
        ],
        "confidence": "confirmed",
        "isIncident": true
      },
      "negativeProbes": [
        {
          "probe": {
            "tags": [],
            "sectors": [
              "big5",
              "electronics"
            ],
            "victimGroups": [
              "big5",
              "electronics"
            ],
            "confidence": "confirmed",
            "isIncident": true
          },
          "expect": [
            "big5",
            "ems"
          ]
        }
      ]
    }
  ],
  "transition": {
    "priorityRank": {
      "P3": 0,
      "P2": 1,
      "P1": 2,
      "P0": 3
    },
    "confidenceRank": {
      "unverified": 0,
      "credible": 1,
      "confirmed": 2
    },
    "compare": "tuple(priorityRank, confidenceRank)",
    "status": {
      "greater": "ESCALATED",
      "less": "DE-ESCALATED",
      "equal": "ONGOING",
      "noPrevious": "NEW"
    },
    "cases": [
      {
        "from": [
          "P2",
          "credible"
        ],
        "to": [
          "P1",
          "credible"
        ],
        "expect": "ESCALATED"
      },
      {
        "from": [
          "P1",
          "credible"
        ],
        "to": [
          "P1",
          "confirmed"
        ],
        "expect": "ESCALATED"
      },
      {
        "from": [
          "P1",
          "confirmed"
        ],
        "to": [
          "P1",
          "confirmed"
        ],
        "expect": "ONGOING"
      },
      {
        "from": [
          "P1",
          "confirmed"
        ],
        "to": [
          "P2",
          "confirmed"
        ],
        "expect": "DE-ESCALATED"
      },
      {
        "from": [
          "P1",
          "confirmed"
        ],
        "to": [
          "P1",
          "credible"
        ],
        "expect": "DE-ESCALATED"
      },
      {
        "from": null,
        "to": [
          "P3",
          "credible"
        ],
        "expect": "NEW"
      }
    ]
  },
  "confirmation": {
    "requiredFields": [
      "evidence_type",
      "evidence_urls"
    ],
    "statusValues": [
      "confirmed",
      "retracted",
      "pending"
    ],
    "evidenceTypes": [
      "VICTIM_STATEMENT",
      "REGULATOR",
      "LAW_ENFORCEMENT",
      "INDEPENDENT_REPORTING"
    ],
    "companyMatchRequiresConfirmedAt": true,
    "windowInclusive": true,
    "cases": [
      {
        "match": "company",
        "itemDate": "T-30d",
        "expect": "hit"
      },
      {
        "match": "company",
        "itemDate": "T-30d-1s",
        "expect": "miss"
      },
      {
        "match": "company",
        "itemDate": "T+14d",
        "expect": "hit"
      },
      {
        "match": "company",
        "itemDate": "T+14d+1s",
        "expect": "miss"
      },
      {
        "match": "company+group",
        "itemDate": "T+45d",
        "expect": "hit"
      },
      {
        "match": "company+group",
        "itemDate": "T+45d+1s",
        "expect": "miss"
      },
      {
        "match": "id",
        "itemDate": "T+400d",
        "expect": "hit"
      },
      {
        "match": "company",
        "confirmedAt": null,
        "expect": "rejected"
      }
    ]
  },
  "reservedSopCodes": [
    "T-07",
    "T-08"
  ]
}
```

**與既有實作的差異**（供回放驗收對照，AC-C02、§13.11）

| 區段 | 差異 |
|---|---|
| `priorityRules` | 規則內容完全沿用；新增唯一的 `key`（`id` 在第 2、4 列重複，測試以 `key` 為索引）與 `probe` |
| `admiralty` | `infoCredibility` 新增第 2 列（D-3）；`epss` 來源列移除（EPSS 不是項目來源，是死列）；F6 由來源可靠度表移至 `shortCircuit` |
| `assessment` | `twLevel` 第 3 列由「直接看 `victimCountry`」改為「國別未與內文矛盾」（V-1）；`action` 新增第 2 列（V-1）；其餘為文件化既有行為 |
| `sop` | 新增第 8、9 列（D-2、D-6）；每列新增 `owner`、`sla`（字串與既有 `assign_action` 相同） |
| `kpiClassification`、`transition`、`confirmation` | 文件化既有行為，無變更；`kpiClassification` 第 6、7 列為泛化後的寫法（§6.8） |

`rulesVersion` 的遞增規則見 §6.13(AC-C03、AC-C08):黃金檔內容有改動就必須遞增,反之亦然。本附錄的內嵌內容曾停在 `2026-11-01`,於 0.8.0 版同步為現行黃金檔。

## 附錄 F：SOP 處置代號表（預設內容；`collector/sop.json` 的覆寫尚未實作）

文字取自既有前端字典；Owner 與 SLA 取自既有 `assign_action`，`T-04`、`T-06` 為決議 D-2 新增並經 D-6 確認。實際輸出的字串以附錄 E 黃金檔為準。

| 代號 | 狀態 | 中文 | English | Owner | SLA |
|---|---|---|---|---|---|
| `T-01` | 啟用 | 針對 KEV 漏洞，24h 內緊急修補或隔離受影響資產 | For KEV vulnerabilities, urgently patch or isolate affected assets within 24h | SOC → IT 基礎架構 | 24h |
| `T-02` | 啟用 | OT 補償控制：zones/conduits 檢視、NDR 規則更新、遠端存取管制；補丁依 OT 維護窗 | OT compensating controls: review zones/conduits, update NDR rules, restrict remote access; patch per OT maintenance window | OT 據點資安窗口 | 24h 評估／72h 落地 |
| `T-03` | 休眠（有觸發條件，目前無來源設定 `credential` 標籤） | 帳號防護：強制重設密碼＋撤銷全部 session/token，調查感染來源 | Account protection: force reset + revoke all sessions/tokens, investigate infection source | SOC／IAM | 4h |
| `T-04` | **啟用（D-2、D-6 確認）** | 建議複核 IOC 後評估郵件、代理伺服器及 DNS 封鎖與下架，本系統未執行封鎖 | Review indicators before considering email, proxy and DNS blocking or takedown (no blocking performed by this system) | SOC → IT 基礎架構 | 24h |
| `T-05` | 啟用 | 先核實第三方關聯及影響，再視需要檢視互聯通道、跨組織帳號及啟動供應鏈應變 | Verify third-party involvement and impact before reviewing interconnections and shared accounts or initiating a supply-chain response | CSIRT（宣稱類為「CSIRT（人工複核）」） | 24h |
| `T-05-VERIFY` | 啟用 | 公司具名早期訊號：保存證據、聯繫內部窗口、2h 內尋找受害者聲明或獨立佐證；驗證前不得宣告遭入侵 | Company-specific early signal: preserve evidence, contact internal owner and seek victim/independent confirmation within 2h; do not claim compromise before verification | CSIRT／CTI 分析師 | 2h 複查 |
| `T-06` | **啟用（D-2、D-6 確認）** | 建議複核高信心 C2 後評估防火牆及 DNS 封鎖，本系統未執行封鎖，SLA 為 24h | Review high-confidence C2 indicators for firewall and DNS blocking (no blocking performed by this system, 24h SLA) | SOC L2（Detection Queue） | 24h |
| `T-07` | **保留，不得指派** | 暴露面收斂：關閉服務或完成風險核可 | Attack-surface reduction: close service or record risk acceptance | — | — |
| `T-08` | **保留，不得指派** | 移交 PSIRT，依 CRA Art.14 通報時限辦理 | Hand over to PSIRT per CRA Art.14 reporting deadlines | — | — |
| `HUNT` | 啟用 | Threat Hunting / Detection Queue 人工判讀 | Threat hunting / Detection-queue manual review | SOC L2（Detection Queue） | 本週 |
