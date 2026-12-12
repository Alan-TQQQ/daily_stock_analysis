"""Traditional Chinese conversion at presentation boundaries for this fork.

Never apply these helpers to analysis models, routing keys or raw API payloads.
Markup conversion preserves URLs, code, HTML attributes and hidden metadata.
"""

from __future__ import annotations

import re
import threading
import uuid
from functools import wraps
from html.parser import HTMLParser
from typing import Any

from opencc import OpenCC


_LOCAL = threading.local()
_HAN = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
_PROTECTED = re.compile(
    r"(```[^\n]*\n[\s\S]*?```|~~~[^\n]*\n[\s\S]*?~~~|"
    r"`+[^`\n]*`+|https?://(?:[^\s<>\"'()\[\]]+|\([^()\s<>\"']*\))*|"
    r"(?m:^\[[^\]\n]+\]:[^\n]*$))"
)
_TEXT_FIELDS = frozenset({"content", "text", "title", "subtitle", "placeholder"})
_REFERENCE_LINK = re.compile(r"\[([^\]\n]+)\]\[([^\]\n]*)\]")
_DISPLAY_ATTRIBUTE = re.compile(
    r"((?<![-:\w])(?:alt|title|aria-label)\s*=\s*)([\"'])(.*?)(\2)", re.IGNORECASE | re.DOTALL
)

TRADITIONAL_LANGUAGE_INSTRUCTION = """
## 輸出語言要求
- 所有面向使用者的自然語言內容與標題，必須使用繁體中文，優先使用臺灣用語。
- JSON 鍵名、股票代號、URL、數值及 schema 規定的列舉值必須保持原樣。
- 不得翻譯 decision_type、action、signal 等機器讀取欄位的規定值。
- 英文新聞標題或摘要若需呈現在報告中，請提供忠實的繁體中文翻譯；
  公司正式名稱、股票代號與來源連結保留，不得虛構翻譯或資料。
"""


def traditional_text(text: str) -> str:
    """Convert display copy without changing ASCII identifiers or numbers."""
    if not text or not _HAN.search(text):
        return text
    if not hasattr(_LOCAL, "converter"):
        _LOCAL.converter = OpenCC("s2twp.json")
    return "\x00".join(_LOCAL.converter.convert(part) for part in text.split("\x00"))


def _markdown_text(text: str) -> str:
    return "".join(
        part if index % 2 else traditional_text(part)
        for index, part in enumerate(_PROTECTED.split(text))
    )


class _TraditionalHTML(HTMLParser):
    """Preserve markup byte-for-byte while converting its visible text."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self.literal_tags: list[str] = []

    def handle_starttag(self, tag, attrs):
        self.parts.append(self._start_tag())
        if tag in {"script", "style", "code"}:
            self.literal_tags.append(tag)

    def handle_startendtag(self, tag, attrs):
        self.parts.append(self._start_tag())

    def _start_tag(self):
        return _DISPLAY_ATTRIBUTE.sub(
            lambda match: match[1] + match[2] + traditional_text(match[3]) + match[4],
            self.get_starttag_text(),
        )

    def handle_endtag(self, tag):
        self.parts.append(f"</{tag}>")
        if self.literal_tags and tag == self.literal_tags[-1]:
            self.literal_tags.pop()

    def handle_data(self, data):
        self.parts.append(data if self.literal_tags else _markdown_text(data))

    def handle_entityref(self, name):
        self.parts.append(f"&{name};")

    def handle_charref(self, name):
        # Numeric entities can contain Simplified Chinese too.
        from html import escape, unescape

        entity = f"&#{name};"
        decoded = unescape(entity)
        converted = traditional_text(decoded) if not self.literal_tags else decoded
        self.parts.append(escape(converted, quote=False) if converted != decoded else entity)

    def handle_comment(self, data):
        self.parts.append(f"<!--{data}-->")

    def handle_decl(self, decl):
        self.parts.append(f"<!{decl}>")

    def handle_pi(self, data):
        self.parts.append(f"<?{data}>")


def traditional_markup(text: str) -> str:
    """Convert Markdown/HTML text, preserving links, code and protocol markup."""
    if not text or (not _HAN.search(text) and "&#" not in text):
        return text
    # Mask Markdown literals before HTML parsing so code containing '<' is safe.
    protected: list[str] = []
    marker = f"DSALITERAL{uuid.uuid4().hex}X"

    def protect(value):
        protected.append(value)
        return f"{marker}{len(protected) - 1}END"

    masked = _PROTECTED.sub(lambda match: protect(match.group(0)), text)
    # Reference identifiers are protocol values, including collapsed references.
    masked = _REFERENCE_LINK.sub(
        lambda match: protect(f"[{traditional_text(match[1])}][{match[2] or match[1]}]"), masked
    )
    parser = _TraditionalHTML()
    parser.feed(masked)
    parser.close()
    result = "".join(parser.parts)
    return re.sub(
        re.escape(marker) + r"(\d+)END",
        lambda match: protected[int(match.group(1))],
        result,
    )


def traditional_payload(value: Any) -> Any:
    """Copy a presentation card, converting only whitelisted display fields."""
    if isinstance(value, list):
        return [traditional_payload(item) for item in value]
    if isinstance(value, tuple):
        return tuple(traditional_payload(item) for item in value)
    if isinstance(value, dict):
        return {
            key: traditional_markup(item) if key in _TEXT_FIELDS and isinstance(item, str)
            else traditional_payload(item)
            for key, item in value.items()
        }
    return value


def traditional_result(function):
    """Localize a final rendering result; retain the wrapped public signature."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        result = function(*args, **kwargs)
        return traditional_markup(result) if isinstance(result, str) else traditional_payload(result)

    return wrapped
