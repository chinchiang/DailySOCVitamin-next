# DailySOCVitamin-next

臺灣資安威脅情資儀表板(DailySOCVitamin 重製版)。每天兩輪從公開來源收集情資,經判定規則分級後發布成靜態站台。

- 站台:<https://chinchiang.github.io/DailySOCVitamin-next/>
- 規格:[`SPEC.md`](SPEC.md)(架構在 §3,判定規則在 §6,公開守門在 §10)
- 開發規範:[`CODING_STANDARDS.md`](CODING_STANDARDS.md)、[`AGENTS.md`](AGENTS.md)

## 這個儲存庫是公開的

自 2026-12 起公開(SPEC §3.5)。公開面有兩層:

| 層 | 內容 | 說明 |
|---|---|---|
| 站台(`docs/`) | 儀表板與資料檔 | 只發布通過公開守門的內容;暗網項目的個資與受害者名稱已遮蔽 |
| 庫內(其餘全部) | 程式、規則、測試、工作流程、`state/`、`confirmations/`、票與報告 | 任何人可讀,但不上站台 |

庫內不放任何機密或非公開資訊;金鑰只放在 GitHub Secrets。

## 資料與免責

- 內容來自公開來源的自動彙整與規則判定,可能有誤、延遲或缺漏,不構成任何保證;請以原始來源為準。
- 勒索集團的受害宣稱在未經獨立確認前只是「宣稱」,站台會標示確認狀態。

## 執行

只需要 Python 3.12 與 Node 22,沒有第三方相依:

```bash
python3 -B -m unittest discover -s tests
```

收集與部署由 `.github/workflows/` 的工作流程執行,不需要在本機跑。

## 回報問題

- 資安漏洞:見 [`SECURITY.md`](SECURITY.md),請不要開公開議題。
- 資料錯誤或其他問題:開議題。

## 授權

尚未選定授權條款。在選定之前,作者保留所有權利;吉祥物圖(`docs/assets/`)不在任何授權範圍內。
