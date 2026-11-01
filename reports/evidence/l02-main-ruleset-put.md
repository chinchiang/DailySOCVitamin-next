# L-02:對正式規則集 `main-require-pr-and-ci`(`26299446`)套用 `pull_request` 旁路

| 項目 | 內容 |
|---|---|
| 時間 | 2026-11-01 19:01:53–19:01:54(臺北時間,UTC+8);`PUT` 送出於 11:01:53Z,規則集 `updated_at` 為 `2026-11-01T19:01:54.339+08:00` |
| 授權 | 擁有者明確同意:「同意對 main-require-pr-and-ci(26299446)做 PUT,把管理員旁路從 always 改成 pull_request」 |
| 變更 | 管理員旁路模式 `always` → `pull_request`(`RepositoryRole` 5);其餘欄位不變 |
| 依據 | 規格決議 N-8(`SPEC.md` 0.7.2)、探針 `l02-pull-request-bypass-probe.md`、演練 `runbook-window-drill.md` |
| 前後 JSON | `l02-main-ruleset-before.json`(`always`,`sha256` 前 16 碼 `39f37e31762f7117`)、`l02-main-ruleset-after.json`(`pull_request`,`3e68e20d92f57965`)。皆為 `gh api repos/.../rulesets/26299446` 的原始回應,未編輯 |
| 送出的定義檔 | `.github/rulesets/main-require-pr-and-ci.json`,取自 `origin/main`(`df63d3e`),`sha256` 前 16 碼 `0ccd8dbd4d01298c` |

## 流程(照 `reports/emergency-runbook.md` §5.1 區塊 1 的形式)

1. 前置:`main` = `df63d3e`(與擁有者說的一致);定義檔範圍 `~DEFAULT_BRANCH`、旁路 `pull_request`,通過檢查;**只有一個規則集**,沒有開啟中的拉取請求。
2. 備份線上 JSON(1290 位元組)。
3. **送出前的差異檢查**:線上與定義檔的差異必須只有旁路模式那一行,否則整份取代會順便改到別的東西。實際差異恰為 2 行(一行 `always`、一行 `pull_request`),通過。
4. `gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --input /tmp/put/def.json >/dev/null`,結束碼 0。
5. 讀回比對;**內建自動還原**:讀回只要有任何欄位不符,立刻把備份 `PUT` 回去。結果沒有觸發。

## 終端機輸出的轉錄

**注意:這是當時終端機輸出的轉錄,不是檔案重導向的原始輸出**(當時沒有把輸出存檔)。可以獨立複驗的是上面的兩個 JSON 檔與下一節「存檔時重新讀回」。

```
main: df63d3ee3ffe3f641d42a14c89087ad8a3b59f97          = 與你說的 df63d3e 相符
定義檔: 名稱 main-require-pr-and-ci | 範圍 ['~DEFAULT_BRANCH'] | enforcement active
        旁路 [{'actor_id': 5, 'actor_type': 'RepositoryRole', 'bypass_mode': 'pull_request'}]
        規則 ['deletion', 'non_fast_forward', 'pull_request', 'required_status_checks']
線上現況: enforcement = active | 旁路 = always | current_user_can_bypass = always | updated_at = 2026-11-01T11:37:26.866+08:00
差異(線上 vs 定義檔):
6c6
<             "bypass_mode": "always"
---
>             "bypass_mode": "pull_request"
差異行數: 2 → 差異恰為旁路模式 always → pull_request,可以送出

時間: 2026-11-01T11:01:53Z
$ gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --input /tmp/put/def.json >/dev/null
[PUT 結束碼 0]
讀回比對: name / target / enforcement / conditions / rules / bypass_actors 皆「相同」
current_user_can_bypass = pull_requests_only (預期 pull_requests_only)
旁路 = [{'actor_id': 5, 'actor_type': 'RepositoryRole', 'bypass_mode': 'pull_request'}]
enforcement = active
updated_at: 2026-11-01T11:37:26.866+08:00 → 2026-11-01T19:01:54.339+08:00
id/建立時間不變: True
RESULT=OK

規則集清單: 26299446 main-require-pr-and-ci active(只有這一條)
套用到 main 的規則來源: [26299446]
套用到 main 的規則種類: ["deletion","non_fast_forward","pull_request","required_status_checks"]
main 的提交: df63d3ee3ffe3f641d42a14c89087ad8a3b59f97   => main 與 PUT 之前相同(df63d3e)
最近一次部署: 41278307334(與 PUT 之前相同,沒有新部署)
開啟中拉取請求: 0

手冊 §1 的比對指令(用 origin/main 的定義檔):無輸出 → 線上與定義檔逐欄位一致
main 最近的規則評估: 全為 pass(PUT 本身沒有產生旁路紀錄)
```

## 存檔時重新讀回(獨立佐證)

存檔時(同一天稍後)重新 `gh api repos/.../rulesets/26299446`:六個可寫欄位**與 `l02-main-ruleset-after.json` 完全相同,連 `updated_at` 也相同**,代表 `PUT` 之後沒有人再動過這條規則集;`current_user_can_bypass` 仍是 `pull_requests_only`;`main` 仍是 `df63d3e`。

## 沒有做、以及限制

- **沒有對 `main` 做真實的直推測試**:如果 `PUT` 沒生效,那個測試會把東西寫進 `main`,風險不值得。判斷依據是平台自己算出的 `current_user_can_bypass: pull_requests_only`,以及同樣設定在臨時規則集(`probe/*`)上的實測(`l02-pull-request-bypass-probe.md`、`runbook-window-drill.md`)。
- **緊急停用視窗對 `26299446` 本身仍未實測**:本次 `PUT` 是「整份取代」(`enforcement` 維持 `active`);「停用 → 恢復」只在臨時規則集上演練過。
- 合併頁面上的旁路選項字樣仍未取得。

## 還原

```bash
python3 - reports/evidence/l02-main-ruleset-before.json active <<'PY' | gh api -X PUT repos/chinchiang/DailySOCVitamin-next/rulesets/26299446 --input - >/dev/null
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
out = {k: d[k] for k in ("name", "target", "conditions", "rules", "bypass_actors")}
out["enforcement"] = sys.argv[2]
print(json.dumps(out, ensure_ascii=False))
PY
```

(即手冊 §5.1 區塊 0;`before.json` 的旁路是 `always`。)還原後記得同步定義檔、規格與測試,否則會又出現線上與定義檔不一致。
