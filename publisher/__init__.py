"""發布層(SPEC §3.5 R-1~R-4、§7.4、§10.1;只用標準函式庫,INV-70)。

對外只暴露**一個動作**:`publish(tree, out_dir)` ——「把守門通過的發布樹交給發布器」。
現行發布器是 `pages-artifact`;日後拆庫時新增 `push-public-repo` 實作即可,不動收集層與判定層
(R-2)。判定層與收集層(`collector/`)不得引用本套件或任何部署細節,由
`tests/test_publisher.py` 的分層測試鎖住。

`publish()` 的步驟(順序不得調換):
  1. 取發布樹的指紋;
  2. 公開守門(`collector.public_gate`,檢查 1–4);任何一項失敗即丟 `GateFailed`,**什麼都不產出**;
  3. 再取一次指紋,必須與守門前相同,否則丟 `TreeChanged`(守門看的就是要交出去的那一份);
  4. 交給發布器實作 `deliver()`;
  5. 回傳 `PublishResult`(含逐檔雜湊清單,供上傳前再核對)。

重複執行是冪等的:每次都從頭處理完整的樹(R-3、INV-54),不做增量。
"""
from dataclasses import dataclass, field
from pathlib import Path

from collector import public_gate
from publisher.tree import hash_tree

__all__ = ["publish", "Publisher", "GatedTree", "PublishResult", "PublishError", "GateFailed", "TreeChanged"]


class PublishError(Exception):
    """發布流程的失敗(基底)。"""


class GateFailed(PublishError):
    def __init__(self, findings):
        self.findings = list(findings)
        super().__init__(f"公開守門失敗:{len(self.findings)} 項")


class TreeChanged(PublishError):
    pass


@dataclass(frozen=True)
class GatedTree:
    """通過守門的發布樹:根目錄與逐檔雜湊。"""
    root: Path
    files: dict


@dataclass
class PublishResult:
    publisher: str
    files: dict = field(default_factory=dict)


class Publisher:
    """發布器介面。實作只負責把守門通過的樹交出去,不得自己做內容判斷。"""
    name = ""

    def deliver(self, gated: GatedTree, out_dir: Path) -> None:
        raise NotImplementedError


def _registry() -> dict:
    # 延遲匯入:避免匯入套件時就載入具體實作
    from publisher.pages_artifact import PagesArtifactPublisher
    return {PagesArtifactPublisher.name: PagesArtifactPublisher}


def publish(tree, out_dir, *, private_dirs=None, publisher: str = "pages-artifact") -> PublishResult:
    """把守門通過的發布樹交給發布器。失敗時丟 `PublishError` 的子類,且不留下半成品。"""
    impls = _registry()
    if publisher not in impls:
        raise PublishError(f"未知的發布器:{publisher!r}(可用:{sorted(impls)})")
    tree = Path(tree)
    if private_dirs is None:
        private_dirs = [public_gate.ROOT / "confirmations", public_gate.ROOT / "state"]

    before = hash_tree(tree)
    findings = public_gate.check_public_tree(tree, private_dirs)
    if findings:
        raise GateFailed(findings)
    after = hash_tree(tree)
    if before != after:
        raise TreeChanged("守門期間發布樹被改動;拒絕發布")

    gated = GatedTree(root=tree, files=after)
    impls[publisher]().deliver(gated, Path(out_dir))
    return PublishResult(publisher=publisher, files=dict(after))
