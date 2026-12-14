# M4-33 來源停滯與異常回應回歸紀錄

2026-12-14，DailySOCVitamin-next 工作區，以本機 `8eff088` 的資料及固定回應測試，保留 M4-27～32 的修改。未觸發線上收集、建立 GitHub 議題或部署，未改寫正式情資及狀態檔。

## 稽核發現

[來源契約](../collector/source_contract.py) 過去只要保留至少一筆，就把最後資料時間更新成現在。即使同一批資料持續重播也不會逾期。零筆原本已有超時判定，但非關鍵來源沒有獨立的資料品質警示，且已逾期來源仍算正常。

查閱 2026-12-01 起至 12-14 最新提交的健康列。只有出現該來源的輪次才列入分母。

| 來源 | 回報 ok 且零筆 | 有紀錄輪次 |
|---|---:|---:|
| research_team82 | 27 | 27 |
| news_therecord | 15 | 28 |
| news_hackernews | 9 | 28 |
| cisa_kev | 0 | 28 |
| epss | 0 | 28 |

Team82 首次出現於臺北時間 12-01 19:35，最新資料輪為 12-14 08:57，已過 12 個完整日。當輪 HTTP 200，原始與保留皆 0。未證實上游故障。其餘兩個新聞來源的數字為累計零筆輪數，不能解讀為連續中斷。

## 修正及判讀

- 沿用 [SPEC S-10](../SPEC.md) 的規則表。完整天數嚴格超過門檻才告警。KEV、兩個勒索聚合器、EPSS 為 1 天，NVD 為 2 天，過濾新聞 5 天，鏡像研究 14 天，Fortinet 40 天，其餘 30 天。
- 每個來源先於跨來源合併計算 SHA-256 摘要。排除順序、重複、推定日期及每日彙總卡的日期與 id。只將摘要值存入私有 `state/source-diagnostics.json`。有舊資料卻沒有指紋時，首次取得非空內容才建立比對基準。從未收到資料的來源沿用歷史首次觀察時間。
- [NVD](../collector/nvd.py) 比對重大漏洞編號、評分與發布時間。[EPSS](../collector/epss.py) 優先用來源評分日，避免查詢清單變化造成假更新，無日期才比對 CVE 與分數。沒有 CVE 可查時略過逾期判定。回應非空卻無本批可用分數時該批失敗，舊分數有據才沿用。
- 非空 feed 若沒有任何一筆具備標題及識別碼，嘗試備援。合法空清單或篩選後零筆保留觀察期。未設定及衍生來源不開逾期告警。
- [健康頁與總覽](../docs/app.js) 分列資料逾期。成功收集的狀態值仍為 `ok`，判讀時同看 `staleDays`，逾期不計入 `sourcesOk`。OT 連結與[歷史摘要](../tools/health_history.py) 同步排除逾期。既有站台 LIVE 燈號仍表示整站資料產生時間。
- [資料品質判定](../collector/data_quality.py) 接受 `source-stale:` 與 `source-invalid:`。前者列出逾期來源與原因，後者指出 HTTP 2xx 但處理失敗，不引用回應本文。關鍵來源沿用 `criticalErrors` 和 `criticalStale`。非關鍵來源逾期後改為收集失敗時仍告警。正常更新後由既有每 6 小時看門狗重判，所有品質問題消失才關單。

## 通過證據

1. [跨輪測試](../tests/test_source_progress.py) 在修正前重現內容重播、長期零筆未告警、EPSS 錯批、RSS 資料列失效、失敗誤判恢復等問題。專項 589 項通過，Node 前端 288 項通過（失敗與略過均為 0）。
2. 額外測試 10 種來源設定 × 4 種資料狀態（重播、空回應、過濾後零筆、更新）× 3 個時間點（門檻前一天、當天、後一天）。120 組皆通過並逐組驗證恢復。Team82 實際 27 輪健康資料均未到期，延伸模擬第 14 天 healthy、第 15 天 failing、第 16 天收到新內容 healthy。
3. 以測試用 gh 替身執行真正的 `tools/alert_issue.sh`。第 0 天不開單，第 6 天開單，第 7 天持續失敗時不重複開單或留言，第 8 天恢復後留言並關單。以上是模擬，未操作正式 GitHub。
4. 隔離副本注入 21 個變異，全部觸發測試斷言。涵蓋比較運算、時鐘刷新、摘要持久化、日期與彙總卡、錯批資料、警示前綴及前端統計。
5. Chromium 在最新 JSON 的本機副本模擬 KEV 重播及 Team82 零筆逾期。1280 與 390 像素、中英文、總覽與來源頁共 8 個畫面皆通過。兩個畫面都顯示正常 28、逾期 2，無 JavaScript 錯誤或整頁橫向溢位。
6. 公開守門、32 檔部署包逐檔比對、黃金檔版本紀律及 `git diff --check` 通過。規則表的天數及版本維持原值。
7. Python 全庫實際輸出為 `Ran 2759 tests in 359.978s`、`OK`，結束碼 0。

## 重跑方式

在新庫根目錄使用 Python 3.12 和 Node.js 22。歷史資料指令隨目前分支更新，以上數字截至 `8eff088`。各測試集合有重疊，不加總。

```sh
set -eu
python3 -B tools/health_history.py --since 2026-12-01T00:00+08:00 --all-fields research_team82 news_therecord news_hackernews cisa_kev epss
PYTHONPATH=tests python3 -B -m unittest test_source_progress test_source_contract test_pipeline test_epss test_twcert test_news_rss test_nvd test_psirt test_data_quality test_health_history test_alert_issue
node --test tests/frontend/*.test.js
python3 -B -m unittest discover -s tests -v
python3 -B -m collector.rule_discipline golden --base-ref 8eff088
out=$(mktemp -d)
python3 -B -m publisher stage --docs docs --out "$out/site" --manifest "$out/manifest.json" --require-latest-json
python3 -B -m publisher verify --dir "$out/site" --manifest "$out/manifest.json"
git diff --check
```

### 120 組時間邊界及實際歷史重現

以下片段讀取本機 git 歷史。重現本次筆數時應使用截至 `8eff088` 的資料歷史，後續新增的輪次可能改變筆數。非目標來源用五個正常狀態代替，以確認單一來源異常時即使可用比例高於 70% 仍告警。

```sh
python3 -B - <<'PYTHON'
from collector import source_contract as sc, pipeline, data_quality
from datetime import datetime,timedelta
from pathlib import Path
import json
from itertools import product
import subprocess
history = json.loads(subprocess.check_output([
    'python3', '-B', 'tools/health_history.py', '--since', '2026-12-01T00:00+08:00',
    '--until', '2026-12-14T09:02:00+08:00', '--all-fields', '--json', 'research_team82']))
rows=[r for r in history['rounds'] if r['source']=='research_team82' and r['fields']]
assert len(rows)==27 and all(r['fields']['items']==0 and r['fields']['status']=='ok' for r in rows)
start=datetime.fromisoformat(json.load(open('docs/data/history.json'))['sourceFirstSeen']['research_team82'])
def check(state,now,key,category,raw,items):
 run=sc.Run()
 def collect(ctx):
  ctx.raw=raw
  return items
 run.collect(sc.SourceSpec(key,4,'來源','Source',category=category),collect)
 for idx in range(5):run.record_health('other'+str(idx),1,'正常','OK','ok',items=1)
 stale=sc.update_stale(state,run.health.values(),now)
 status=pipeline.build_run_status(run,stale,'stamp')
 return status,data_quality.decide('{"generatedAt":"stamp"}',json.dumps(status))[0]
state={}
for row in rows:
 now=datetime.fromisoformat(row['time']+'+08:00')
 assert check(state,now,'research_team82','mirror_research',row['fields']['raw'],[])[1]=='healthy'
print('Team82 27 observed rounds',rows[0]['time'],rows[-1]['time'],(now-start).days)
for day,expected in [(14,'healthy'),(15,'failing'),(16,'healthy')]:
 s,decision=check(state,start+timedelta(days=day),'research_team82','mirror_research',0 if day<16 else 1,[] if day<16 else [{'id':'new'}])
 print(day,decision,s['warnings'])
 assert decision==expected
count=0
for (key,category,n),kind,delta in product([('cisa_kev',None,1),('ransomlook',None,1),('ransomware_live',None,1),('nvd',None,2),('twcert',None,30),('epss',None,1),('news','filtered_news',5),('team','mirror_research',14),('psirt_fortinet',None,40),('fallback',None,30)],['replay','empty','filtered','changed'],[-1,0,1]):
 state={}
 old=[{'id':'old'}]
 check(state,start,key,category,12,old)
 raw=0 if kind=='empty' else 12
 items=old if kind=='replay' else [{'id':'new'}] if kind=='changed' else []
 s,out=check(state,start+timedelta(days=n+delta),key,category,raw,items)
 bad=delta>0 and kind!='changed' and not(key=='epss' and raw==0)
 assert (out=='failing')==bad,(key,kind,delta,out)
 assert (key in s['criticalStale'])==(bad and key in sc.CRITICAL_SOURCES)
 assert s['sourcesOk']==6-int(bad)
 assert check(state,start+timedelta(days=n+2),key,category,2,[{'id':'other'}])[1]=='healthy'
 count+=1
print(count,'matrix + recovery OK')
PYTHON
```

## 監控限制

摘要反映可觀察內容的變化，無法證明上游是否仍在維運。正常休刊也可能逾期，舊資料輪替、內容修訂或視窗移除舊項也可能改變摘要。警示供調查，沒有自動停用來源或調整情資評級。舊版資料沒有跨輪指紋，無法回溯證明非空來源過去是否重播。
