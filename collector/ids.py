"""項目識別碼(SPEC §5.2 `id`;只用標準函式庫)。

沿用現行系統的雜湊(SHA-1 取前 16 個十六進位字元),使重製後的 id 與舊封存一致,
回放比對(§13.11)才不會把「id 不同」當成差異。這裡的雜湊只用來產生穩定識別碼,不涉及安全性。

**以項目 id 比對的模組**(改動 id 的產生方式、或新增合併規則時逐一檢查;去重被併入的 id 記在 `mergedIds`):
- `pipeline`:上一輪索引 `Previous.by_id`、無日期項目回填(`prepare_items`)、寫出前的最後一道同 id 去重(`_unique_by_id`)。
- `confirmations.ConfirmationBook._applies`:`match.id`、舊 id 別名表、`mergedIds`。
- `transition`:升降級的比較基準與 `isNew`(自己的 id 優先,再查 `mergedIds`)。
- `events.update`:歷史事件以 id 為鍵;移除 `mergedIds` 的事件。
- `archive.merge`、`archive.last_judgements`:同 id 留在原月份;`mergedIds` 取聯集。
- `rejudge.archive`、`rejudge.carried`:本輪 id 不重判;延續以 id 去重。
- `claims.claim_id`:leak-site 宣稱的 id 不分聚合器(`make_id("rlive", 集團, 受害者)`),兩個聚合器才對得上。
- `id_migration`:正規化規則改變時,上一輪、封存、歷史的宣稱 id 遷到 `claims.claim_id_of`;別名表供確認清單以舊 id 命中,
  `history.idAliases` 只留確認引用的舊 id(M2 第 13 張)。改 `claim_id` 的組法就會觸發這裡的遷移。
- `darkweb_cross.cross`:同一輪以 id 把兩個聚合器的同一宣稱合成一張;`prior_corroboration`:隔輪以 id 與 `mergedIds` 從上一輪與封存延續佐證。
- `cisa_kev.KevFlagRound`:翻轉補進以 `make_id("kev", cve)` 找上一輪與封存的原項目。
- `dedupe`:產生 `mergedIds`。
- `source_ledger.next_auto`:來源帳的已確認筆數以項目 id 加 `mergedIds` 跨輪去重(`confirmed_claim_ids`),存的 id 沿別名表追到現行 id。
- `judge_chain.judge_batch`、`replay`:判定結果以 id 為鍵,回放輸入與差異以 id 對齊。
"""
import hashlib


def make_id(*parts):
    return hashlib.sha1("||".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]
