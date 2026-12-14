# M2 第 17 張:舊封存回放報告(2026-11-21)

依據:SPEC §13.11 第 1、2 點、§15.3(M1 列的前提)、AC-W02、AC-C02;M1 遺留 L1-01(`reports/m1-acceptance.md`)。
決議:新庫 `.scratch/m2-17/decisions.md`(Q1～Q6)。

## 結論

- 5694 筆封存紀錄中,舊系統判定與新系統重判**不同的有 264 筆**:
  §13.11 預期差異 (a) 258 筆(ThreatFox/OTX,留待 M4)、(b) 1 筆;其餘 **5 筆逐筆說明如下**,都是舊封存自身前後不一致所致,不是判定規則的差異。
- 屬 M3/M4 來源的差異:**0 筆**(補上舊封存缺漏或空的 `sourceTags` 之後;見「輸入處理」)。
- **AC-W02:通過。** 預設三群組回放 2026-10 封存,KPI 鍵(`ransomLeak`、`big5`、`semi`、`ems`、`unverified`)與數值和舊系統一致,**KPI 差異 0**。
  兩邊都是 ransomLeak 0、big5 0、semi 0、ems 0、unverified 2;三個群組鍵都是 0,群組比對只驗到「窗口內都沒有命中」(見「KPI 口徑」)。
- §13.11 第 2 點:同一組輸入跑兩次,輸出位元組相同(`cmp` 無差異)。
- L1-01 的核心來源回放完成;最終一致性(預期差異 (a) 的 ThreatFox/OTX 來源)在 M4 依 §13.11 驗收。

## 輸入

取自舊庫 `chinchiang/DailySOCVitamin` 提交 **`30874a0`**(2026-10-19 19:33 CST 的排程收集,當天最後一輪;決議 Q1)。
5～9 月的封存在 10/19 之後仍被舊系統改寫,所以六個月份都取自這個提交。

| 檔案 | 筆數 | SHA-256 |
|---|---|---|
| `docs/data/archive/2026-05.json` | 15 | `33e22d846cfa8ac29d7967e5f0af11476fcb6fbf1ecd41d9bf80660a99f1dcd8` |
| `docs/data/archive/2026-06.json` | 31 | `7df8330832add789ec71c4d318c77e9697280d86cd1f934a38977697bbaf29ed` |
| `docs/data/archive/2026-07.json` | 1180 | `7fe5510ada8ad1d3792b9b54091b28a07fc6bbd5356b9740807d5f22942d14c2` |
| `docs/data/archive/2026-08.json` | 1765 | `467d0b344d1bdebc6fe94b51cb7b9d635805debed485bad32242e6ff360c623d` |
| `docs/data/archive/2026-09.json` | 1556 | `1892c95e28e7a8daa95ec2914462b98bbabdd30b2a32d7fe8992286443ec1a1b` |
| `docs/data/archive/2026-10.json` | 1147 | `c9ef966ae25f808420a113ae17a2ad3548f62c463849635bd9c42d149458ec23` |
| `docs/data/latest.json`(舊 KPI、`generatedAt`) | — | `2190c84eba4011d7266546b48e61a6b784f6693ac0dd88d08fcfbe106b06497e` |

重現指令(新庫根目錄;`舊庫` 換成舊庫的本機路徑):

```
mkdir -p .scratch/m2-17/legacy-archive
for m in 05 06 07 08 09 10; do
  git -C 舊庫 show 30874a0:docs/data/archive/2026-$m.json > .scratch/m2-17/legacy-archive/2026-$m.json
done
git -C 舊庫 show 30874a0:docs/data/latest.json > .scratch/m2-17/legacy-latest.json
python3 -B tools/legacy_replay.py --archive .scratch/m2-17/legacy-archive --legacy-latest .scratch/m2-17/legacy-latest.json
```

指令原始輸出:`reports/evidence/m2-17/replay-output.txt`(277 行,SHA-256 `0234a66a2f54dc4323296a086a757ae0f36fd177eef9309a14ad8adb92798935`)。

## 比法

- 「之前」= 舊系統寫在封存裡的判定;「之後」= 新系統以 `rejudge.record` 重判同一筆(`tools/legacy_replay.py`,重判沿用 `collector.replay.rejudge_tree`)。
  確認清單與來源狀態一律為空(同第 16 張的封存模式)。
- 比對欄位:`priority`、`priorityRule`、`admiralty`、`confidence`、`action`、`owner`、`sla`、`assessment.*`(含 `twNote*`)。
- **`transitionStatus` 不比**(決議 Q2):舊值是「對上一輪收集」的升降級,新版重判的值是「封存原判定 → 重判結果」,意義不同,比了只會產生假差異。
  判定改變的紀錄已經逐筆列在上面的欄位差異裡。
- KPI:「之前」= 舊 `latest.json` 的 `kpis`;「之後」= 新版以重判結果建事件、計數,30 天窗口結束在舊 `latest.json` 的 `generatedAt`(2026-10-19T19:32:17+08:00)。
- 名單:新版預設 `collector/watchlist.json`。與舊庫同一提交的 `docs/data/watchlist.json` 逐欄比對:41 家公司的中英別名、排除詞、網域、
  股票代號相同(只是欄位改名 `en_aliases` → `aliases_en`、`zh_aliases` → `aliases_zh`),六組關鍵字表與兩組子產業也相同。

## 輸入處理:補上 `sourceTags`(4523 筆)

舊封存 5694 筆中有 4386 筆寫入時還沒有 `sourceTags` 欄位,另有 137 筆是空串列。新版重判會依 SPEC §6.1 剝掉衍生標籤,沒有 `sourceTags` 時,
來源預設的 `ot`/`taiwan` 也被剝掉;舊系統在這種情況下以 `_source_default_tags` 推回來源預設。
工具重判前照抄舊庫 `30874a0` 的這張表與語意(`set(sourceTags or []) or _source_default_tags(rec)`,空串列也退回預設)補上(決議 Q5)。
137 筆空串列的來源,舊預設都是空集合,補了也不改變結果。不補的話會多出 319 筆假差異:
318 筆 OT 來源(`ot_industrialcyber`、`cisa_ics`、`research_*`、`ot_*`)`T-02 → HUNT`,以及 1 筆 `444f7cb3ee1cb5b7`(TWCERT 轉載的 Gunra 預警,`T-05 → HUNT`)。

新庫自己的封存(451 筆)每筆都有 `sourceTags`,正式運作不受影響。

## KPI 口徑

- 舊 KPI:舊系統 `compute_kpis(history)`,吃 `docs/data/history.json` 的事件。該提交的 `history.json` 只有 5 個事件,窗口內 2 個(都是 `unverified`)。
- 新 KPI:新版以全部重判後的封存紀錄建事件、計數(同第 16 張的封存模式)。
- 兩者來源不同,但結果相同:窗口內新版也只建出 2 件 `unverified`,三個群組鍵與 `ransomLeak` 都是 0。
  因為窗口內(2026-09-20～10-19)沒有監控名單公司的事件,這次的 AC-W02 驗到的是「鍵相同、都沒有命中」,
  群組命中後的計數要靠單元測試(`tests/test_events.py`)與日後有命中時的回放。

## 差異歸類

| 類別 | 筆數 | 說明 |
|---|---|---|
| §13.11 預期差異 (a)(留待 M4) | 258 | 全部是 ThreatFox/OTX 彙總卡,變動欄位與值正好是 (a) 列的四欄:`action` HUNT → T-04、`owner`、`sla` 本週 → 24h、`assessment.action` 僅記錄 → 建議納入日報。沒有 `T-06`(封存沒有 `iocStats`) |
| §13.11 預期差異 (b) | 1 | `5787050de02e8b8b`(Intron Technology Holdings),變動欄位與值正好是 (b) 列的那幾欄;`assessment.confLevel`、`action` 不變 |
| 屬 M3/M4 來源 | 0 | — |
| 需說明 | 5 | 見下 |

歸類規則(`tools/legacy_replay.classify`,先比對先贏):(a)/(b) 要變動欄位與新舊值**完全相符**才算預期差異,來源或 id 對上但欄位不符的不算;
`sourceKey` 不是新系統目前收集的來源(取自各來源模組的規格)歸「屬 M3/M4 來源」;其餘歸「需說明」。

核心來源取自新系統實際註冊的來源:`cisa_kev`、`twcert`、`twcert_news`、`ransomware_live`、`ransomlook` 與 5 個新聞 RSS
(`news_bleeping`、`news_therecord`、`news_hackernews`、`news_securityweek`、`news_databreaches`)。
盤點時一度把 `news_csn`、`news_reuters` 列為核心,實作時發現新系統 M1 沒有收這兩個,屬 §15.1 M4 的「其餘 RSS」,改歸 M4;它們在本次回放沒有差異。

## 需說明(5 筆)

兩種情況都是**舊系統用同一個 id 收到兩個來源的項目**:舊系統把本輪即時項目的判定寫回封存,封存的來源欄位卻留著最早封存的那一邊。
新版只看封存紀錄本身,所以照它留下的來源欄位重判。佐證取自舊庫同一提交的 `docs/data/latest.json`(即時項目)。

### 3 筆 RansomLook:臺灣相關性「高」→「中」

| id | 受害者 | 差異 |
|---|---|---|
| `095e028ed70cbc80` | Ability Enterprise | `assessment.twLevel` 高 → 中;`twNote*`「來源標記受害者位於臺灣」→「內文含臺灣關鍵字」 |
| `7c0e1eec07bc01a3` | Jentech Precision Industrial | 同上 |
| `8b31bf3d64e11482` | Gatetech Technology | 同上,另 `priority` P2 → P3、`priorityRule` R-TW-RANSOM-CONTEXT → R-RESEARCH、`assessment.action` 建議納入日報 → 僅記錄 |

- 封存紀錄:`sourceKey = ransomlook`、`victimCountry = null`。
- 舊 `latest.json` 同 id 的即時項目:`sourceKey = ransomware_live`、`victimCountry = TW`、`twLevel = 高`。
- 舊判定的「來源標記受害者位於臺灣」(`twLevel` 第 3 列)只可能來自 `victimCountry = TW`,但這個值沒有寫進封存。
  **M4-31 更正（2026-12-14）**：先前把三筆都歸為只有標籤，忽略了封存摘要。以舊庫 `30874a0` 封存的標題、摘要與受影響產品逐欄核對，
  `095e028ed70cbc80`、`7c0e1eec07bc01a3` 的摘要命中臺灣關鍵字，屬 §6.7 第 4 列。
  只有 `8b31bf3d64e11482` 三欄均未命中，依 §7.2 暗網例外沿用的 `taiwan` 標籤落在第 6 列。
  上表保留原始回放輸出，修正後的理由見 [M4-31 回歸紀錄](m4-31-regression.md)。
- `8b31bf3d64e11482` 的 `R-TW-RANSOM-CONTEXT` 條件是 `(taiwan_content OR sectors) AND ransomish`,`taiwan_content` 不看標籤(§6.5):
  內文沒有臺灣關鍵字、沒有產業字,原本靠的是國別,所以降回 `R-RESEARCH`。
- 如果新系統收到同樣的即時項目(`ransomware_live`、`victimCountry = TW`),臺灣相關性會是「高」;差異來自封存的輸入,不是規則。

### 2 筆 SecurityWeek:`T-02` → `HUNT`

| id | 標題 | 差異 |
|---|---|---|
| `5fb3764987e3d0c7` | AI Agents Navigate Unfamiliar OT Systems … | `action` T-02 → HUNT;`owner` OT 據點資安窗口 → SOC L2(Detection Queue);`sla` 24h 評估 / 72h 落地 → 本週 |
| `60617c19895bb0cc` | ICS Patch Tuesday: Siemens Issues 17 Advisories … | 同上 |

- 封存紀錄:`sourceKey = news_securityweek`、`tier = 6`,`mergedIds` 各有一個舊 id(舊系統的跨來源同網址合併)。
- 舊 `latest.json` 同 id 的即時項目:`sourceKey = ot_securityweek`、`tier = 4`、`action = T-02`。
- 舊庫歷史:兩筆在 10/15 最初封存時是 `HUNT`,之後才變成 `T-02`。
- `T-02` 的條件是 `ot AND (kev OR tier IN (1, 4))`(新舊相同)。封存留下的 tier 是 6,所以新版判 `HUNT`;
  `T-02` 是 `ot_securityweek`(tier 4)即時項目的判定被寫回封存的結果。

## 對照票項

| 票項 | 結果 |
|---|---|
| 回放輸入是舊庫 2026-05～10 的月封存,10 月取 2026-10-19 當時的版本(註明取自哪個提交) | 舊庫 `30874a0`,見「輸入」 |
| 差異報告逐筆列出,每筆歸類;「需說明」附原因 | `reports/evidence/m2-17/replay-output.txt` 逐筆列出 264 筆;5 筆需說明見上 |
| AC-W02:預設三群組回放 2026-10 封存,KPI 鍵與數值與舊系統一致 | 一致,KPI 差異 0 |
| 報告與指令輸出存進新庫 `reports/` | 本檔與 `reports/evidence/m2-17/` |

## 已知限制

- 第 13 張(宣稱 id 遷移)尚未完成;重判沿用封存的 id,本回放不受影響。
- (a) 的 258 筆只驗證到「新規則對舊封存的效果」;ThreatFox/OTX 來源本身在 M4 才接上,屆時依 §13.11 再驗一次。

## 補記:第 24 張之後(2026-11-28)

M2 第 24 張讓 `tools/legacy_replay.py` 產生報告時只拿得到遮蔽過的紀錄(`for_report`);**重判仍用原文**,所以回放結果不變。

- 以同一組輸入(舊庫 `30874a0`,六個月封存與 `latest.json` 的 SHA-256 與上表相同)重跑,輸出與 `reports/evidence/m2-17/replay-output.txt`
  **逐位元組相同**(SHA-256 `0234a66a…`):回放差異 264 筆、KPI 差異 0。
- 為什麼不是「先遮蔽再重判」:試跑過,差異會變成 267 筆——遮蔽會把未命中監控名單的暗網項目的簡介清空,而判定會讀簡介的文字。
  多出來的是 `0c7c4a8b6c15c0dd`、`440e339f2e0fd147`、`8b25b11197371ade`(P2 `R-TW-RANSOM-CONTEXT` → P3 `R-RESEARCH`),
  `5787050de02e8b8b` 也不再是 §13.11 預期差異 (b) 的樣子。這些差異來自輸入被削減,不是判定規則;所以回放的口徑維持用原文。
- 報告全文對照輸入裡兩千七百多個長度 6 以上的相異受害者原名(以完整字串比對):只有 1 個字串出現:有一筆的名稱剛好是一個一般英文單字,
  而判定欄位的固定說明文字裡本來就有這個單字;出現處是那段固定文字,不是名稱外洩(這裡不寫出是哪個字)。
