# M4-32 情資判定理由與證據一致性稽核

2026-12-14。新庫基準 `8eff088`，含工作區 M4-27～31。Python 3.12.14、Node.js 22.24.0。使用固定輸入及本機資料，未修改已發布 JSON 或觸發收集、部署。

## 稽核發現與修正

| 範圍 | 原本的問題 | 修正及測試依據 |
|---|---|---|
| §6.5 優先序 | 卡片只有規則代號。兩條已確認事件路徑共用一個代號，臺灣或產業命中也可能落在同一規則 | 依等級與規則代號顯示中英文共同依據，避免將其中一種路徑寫成唯一原因。未知或不相符組合只留原值。[前端測試](../tests/frontend/tabs.test.js) 逐列核對黃金檔 15 列、14 個不同規則代號。 |
| §6.4 可信度 | 單靠 exploited 標籤就聲稱特定機構已獨立確認，預設評分稱已與既有資訊比對，F6 誤指來源來歷不明 | [評鑑](../collector/admiralty.py) 僅敘述命中的來源分類、標籤、確認或佐證條件。F6 明列缺網址與摘要過短。[測試](../tests/test_admiralty.py) 核對 8 種來源、11 種資訊可信度條件、F6 和人工覆核。 |
| §7.2 封存 | 同為 3 級，佐證由 1 變 3 時沿用舊說明。舊 R3 為避免每輪來源帳統計觸發寫入而限制換分才更新，現行 §6.4.1 已禁止公開這些統計 | [封存重判](../collector/rejudge.py) 同步兩軸理由。只在結果不同時標記變動，保留原來源健康。[回歸案例](../tests/test_rejudge.py) 驗證同分換證據、文字過期及二次重判穩定。 |
| §6.6 SOP | 最新卡中 80 張 T-01 有 67 張走一般 KEV 列，沒有命中邊界設備條件。T-05 共用文字易讓人以為已確認供應鏈事故，IOC 建議容易和執行結果混淆 | [附錄 F](../SPEC.md) 與[卡片](../docs/app.js) 同步。T-01 指受影響資產，T-05 標示監控名單、勒索與臺灣標籤或暗網複核，T-04／06 明示未執行封鎖。保留原代號、Owner 及 SLA，T-06 維持 24h。[SOP 測試](../tests/test_sop_assessment.py) 核對規則順序、邊界及保留代號。 |
| 手機顯示 | 390 像素時 10 張卡片的長摘要橫向溢位 | [樣式](../docs/style.css) 允許在必要時換行，保留完整字串。 |

## 資料回放

`collector.replay.NOT_REPLAYED` 排除了 `admiraltyBasis`，故另逐欄比較兩版的完整物件，並對新版以相同輸入重算。以空來源帳及空確認清單執行封存回放，人工確認及來源覆核另由固定測試驗證。檢查涵蓋優先序、規則、兩軸評級及中英理由、信心、待驗證狀態、SOP、Owner、SLA、評估信心、核實狀態及建議行動。依 §7.2，舊資料未帶待驗證旗標時視同 false。

| 輸入 | 筆數 | 評鑑文字更新 | 重算後不一致 | KPI 差異 |
|---|---:|---:|---:|---:|
| 固定輸入 | 19 | 19 | 0 | 不計 |
| 新庫封存 | 2,359 | 2,359 | 0 | 0 |
| 舊庫 `30874a0` | 5,694 | 5,694 | 0 | 0 |
| 舊庫 `973abd2` | 8,807 | 8,807 | 0 | 0 |

新庫最新 275 張與封存 2,359 筆也直接依既有資料重算，除評鑑文字外，上述欄位一致。不同資料窗口可能重疊，表中更新數是文字刷新範圍，不能當作誤判筆數。相較基準，另有前票 M4-31 的 `assessment.twNoteZh/En` 變化，依表序各 1、1、3、2 筆。所有輸入的等級、優先序、信心、SOP 與時限皆未改變。首次正式重判預期會刷新大批封存文字，未重判的舊 JSON 仍帶舊版評鑑理由。

## 測試證據

- 測試先行。同級更新 2 項、評鑑文字 5 項、前端優先序、SOP、異常欄位與長摘要案例均曾在修正前失敗。
- Python 判定、重判與回放相關測試 414 項通過。Node 前端 287 項通過，失敗與略過均為 0。不同測試集合有重疊，不加總。
- 隔離變異測試的 3 個封存、7 個評鑑與 12 個卡片錯誤全由測試斷言攔截，另以沒有換行設定的版本重現溢位。涵蓋同分不更新、理由錯列、佐證數寫死、等級與規則錯配、誤報封鎖、共用處置條件及異常名單。
- Chromium 使用本機站台程式，攔截資料請求，將最新 275 張刷新理由後同時供給清單及模擬月份。1280 與 390 像素、中英雙語，每種組合檢查 P0/P1 清單 83 張及載入全部分頁的封存 275 張，共 1,432 次。展開評鑑後比對兩軸理由、優先序、規則、SOP、Owner、SLA，無卡片橫向溢位或 JavaScript 錯誤。
- 首輪打包與前端修改重疊，守門偵測發布樹變動，拒絕打包。重跑 Python 全庫得到 `Ran 2743 tests in 165.484s`、`OK`。因最後換行修正發生於全庫執行期間，完成後另跑前端、發布器、公開守門 120 項，`Ran 120 tests in 33.239s`、`OK`，並重跑 Node 全套及打包。最終部署包 32 個檔案與守門樹一致。黃金檔版本檢查及直接傳入工作區判定檔清單的 `body_problems` 檢查通過。未執行線上驗收。

## 重跑方式

在新庫根目錄執行。基準指本次稽核使用的版本。

```sh
set -eu
python3 -B -m unittest discover -s tests -v
PYTHONPATH=tests python3 -B -m unittest test_priority test_admiralty test_sop_assessment test_rejudge test_rules_golden test_replay test_legacy_replay test_pr_body_check
PYTHONPATH=tests python3 -B -m unittest test_frontend test_publisher test_public_gate
node --test tests/frontend/*.test.js
python3 -B -m collector.rule_discipline golden --base-ref 8eff088
python3 -B -m collector.replay --base-ref 8eff088
python3 -B -m collector.replay --archive docs/data/archive --base-ref 8eff088
out=$(mktemp -d)
python3 -B -m publisher stage --docs docs --out "$out/site" --manifest "$out/manifest.json" --require-latest-json
python3 -B -m publisher verify --dir "$out/site" --manifest "$out/manifest.json"
git diff --check
```

補充逐欄核對。將新庫 `8eff088` 匯出到暫存目錄，舊庫兩批資料從同層 DailySOCVitamin 取得。舊庫僅讀取資料檔。

```sh
export audit_root=$(mktemp -d)
mkdir "$audit_root/base"
git archive 8eff088 | tar -x -C "$audit_root/base"
for rev in 30874a0 973abd2; do
  mkdir "$audit_root/$rev"
  git -C ../DailySOCVitamin archive "$rev" docs/data/archive docs/data/latest.json | tar -x -C "$audit_root/$rev"
done
python3 -B - <<'PY'
from datetime import datetime
import json, os
from pathlib import Path
from collector import replay, admiralty, priority, sop, assessment, judgment
from collector.source_ledger import Ledger
from collector.watchlist import Watchlist
from tools.legacy_replay import backfill_source_tags
root = Path(os.environ['audit_root'])
ctx = judgment.JudgmentContext(Watchlist.load(), Ledger({}))
for rev in ('current', '30874a0', '973abd2'):
    path = (Path.cwd() if rev == 'current' else root / rev) / 'docs/data'
    records = replay.read_archive(path / 'archive')
    if rev != 'current':
        records, _ = backfill_source_tags(records)
    now = datetime.fromisoformat(json.loads((path / 'latest.json').read_text())['generatedAt'])
    a, b = [replay.rejudge_tree(records, tree, watchlist=None, now=now)
            for tree in (root / 'base', Path.cwd())]
    assert a['kpis'] == b['kpis'] and a['items'].keys() == b['items'].keys()
    for key, item in b['items'].items():
        before = a['items'][key]
        assert {k for k in before.keys() | item.keys() if before.get(k) != item.get(k)} <= {'admiraltyBasis', 'assessment'}
        for axis in ('rel', 'cred'):
            assert before['admiraltyBasis'][axis] == item['admiraltyBasis'][axis]
        out = sop.assign(priority.judge_priority(admiralty.rate(item, ctx), ctx), ctx)
        out = assessment.assess(out, ctx, {})
        for k in ('admiraltyBasis', 'admiralty', 'confidence', 'priority', 'priorityRule', 'action', 'owner', 'sla'):
            assert item[k] == out[k], (key, k)
        assert item.get('unverifiedClaim', False) == out['unverifiedClaim']
        for k in ('confLevel', 'verify', 'action'):
            assert item['assessment'][k] == out['assessment'][k]
    assert all(set(r['changes']) == {'assessment.twNoteZh', 'assessment.twNoteEn'}
               for r in replay.diff_items(a['items'], b['items']))
    print(rev, len(b['items']), b['kpis'])
PY
```
