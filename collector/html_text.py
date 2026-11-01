"""網頁轉文字(SPEC §3.3;只用標準函式庫)。

`html_to_text()` 移除標籤、腳本、樣式與註解,並解開字元參照,輸出是純文字:
- 不論輸入多畸形都不拋例外(未閉合的標籤、巢狀錯亂、超長輸入)。
- 輸出不含任何標籤;但「被跳脫的標籤」(`&lt;script&gt;`)會還原成字面文字 `<script>`。
  這是資料而不是標記,**顯示時仍必須跳脫**(F-9)。
"""
import re
from html.parser import HTMLParser

MAX_INPUT = 10 * 1024 * 1024
_SKIP = {"script", "style", "noscript", "template", "iframe", "object", "embed", "svg", "head", "title"}
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "tr", "table", "section", "article", "header", "footer",
          "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "pre", "hr"}
_CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class _Extractor(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in _SKIP:
            self.skip_depth += 1
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_startendtag(self, tag, attrs):
        if tag in _BLOCK and tag not in _SKIP:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in _SKIP:
            self.skip_depth = max(0, self.skip_depth - 1)
        elif tag in _BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def html_to_text(markup, *, max_len=None):
    if not isinstance(markup, str):
        return ""
    parser = _Extractor()
    try:
        parser.feed(markup[:MAX_INPUT])
        parser.close()
    except Exception:  # noqa: BLE001  畸形輸入不得讓收集器中斷
        pass
    text = _CTRL.sub("", "".join(parser.parts))
    text = re.sub(r"[ \t\r\f\v ]+", " ", text)
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"\n{2,}", "\n", text).strip()
    return text[:max_len] if max_len else text
