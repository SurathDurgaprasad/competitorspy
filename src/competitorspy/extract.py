"""Text extraction: strip boilerplate, normalise whitespace, drop volatile noise.

The output (:class:`PageContent`) is a small structured view of a page:
title, headlines, calls-to-action, repeated "items" (plans, products, jobs,
posts, sections) and the remaining visible text lines.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field

from bs4 import BeautifulSoup, NavigableString, Tag
from bs4.element import Comment

# Volatile bits that change on every request and must never show up as a "change".
DEFAULT_IGNORE_PATTERNS: list[str] = [
    # ISO-like timestamps that include a time of day (plain dates are kept).
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?\s*(?:Z|UTC|GMT|[+-]\d{2}:?\d{2})?",
    r"(?i)\b(?:csrf|xsrf)[-_ ]?token\b[:=]?\s*\S*",
    r"(?i)\bsession[-_ ]?id\b[:=]?\s*\S*",
    r"(?i)\brequest[-_ ]?id\b[:=]?\s*\S*",
    r"(?i)\bnonce\b[:=]\s*\S+",
]

DEFAULT_ITEM_SELECTORS: dict[str, str] = {
    "pricing": ".plan, .pricing-plan, .pricing-tier, .tier, [data-plan]",
    "product": ".product, .product-card, [data-product]",
    "careers": ".job, .job-posting, .opening, [data-job]",
    "blog": "article, .post, .blog-post",
    "homepage": "section, .feature",
}
CTA_SELECTOR = "a.cta, a.button, a.btn, button, [data-cta], [role=button]"

_REMOVE_TAGS = ["script", "style", "noscript", "template", "svg", "iframe", "nav", "footer",
                "aside", "input", "select", "textarea", "meta", "link", "head"]
_REMOVE_SELECTORS = ["[role=navigation]", "[role=contentinfo]", "[hidden]", "[aria-hidden=true]",
                     ".cookie-banner", "#cookie-banner"]
_BLOCK_TAGS = {"p", "div", "section", "article", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6",
               "tr", "td", "th", "table", "br", "header", "main", "form", "button", "dt", "dd",
               "blockquote", "pre", "figure", "figcaption", "span", "a"}
_HEADING_TAGS = ["h1", "h2", "h3", "h4", "h5", "h6"]

# ---------------------------------------------------------------- prices
_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "₹": "INR"}
_CODES = "USD|EUR|GBP|JPY|INR|CHF|CAD|AUD"
_NUM = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:[.,]\d{1,2})?"
_PRICE_RE = re.compile(
    rf"(?P<sym>[$€£¥₹])\s?(?P<n1>{_NUM})"
    rf"|\b(?P<code1>{_CODES})\s?(?P<n2>{_NUM})"
    rf"|(?P<n3>{_NUM})\s?(?P<code2>{_CODES})\b"
    rf"|(?P<n4>{_NUM})\s?(?P<sym2>[€£])"
)


@dataclass(frozen=True)
class Price:
    currency: str
    amount: float
    display: str


def _parse_number(raw: str) -> float:
    if "," in raw and "." in raw:
        return float(raw.replace(",", ""))
    if "," in raw:
        if re.fullmatch(r"\d+,\d{1,2}", raw):
            return float(raw.replace(",", "."))
        return float(raw.replace(",", ""))
    return float(raw)


def find_prices(text: str) -> list[Price]:
    """Find currency amounts in text. Plain numbers without a currency are ignored."""
    out: list[Price] = []
    for m in _PRICE_RE.finditer(text):
        g = m.groupdict()
        if g["sym"]:
            cur, num = _SYMBOLS[g["sym"]], g["n1"]
        elif g["code1"]:
            cur, num = g["code1"], g["n2"]
        elif g["code2"]:
            cur, num = g["code2"], g["n3"]
        else:
            cur, num = _SYMBOLS[g["sym2"]], g["n4"]
        out.append(Price(cur, _parse_number(num), m.group(0).strip()))
    return out


# ---------------------------------------------------------------- model
@dataclass
class Item:
    name: str
    lines: list[str] = field(default_factory=list)
    prices: list[Price] = field(default_factory=list)


@dataclass
class PageContent:
    title: str = ""
    headlines: list[str] = field(default_factory=list)
    ctas: list[str] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)
    prices: list[Price] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "PageContent":
        return cls(
            title=d.get("title", ""),
            headlines=list(d.get("headlines", [])),
            ctas=list(d.get("ctas", [])),
            items=[Item(i["name"], list(i.get("lines", [])), [Price(**p) for p in i.get("prices", [])])
                   for i in d.get("items", [])],
            lines=list(d.get("lines", [])),
            prices=[Price(**p) for p in d.get("prices", [])],
        )

    def content_hash(self) -> str:
        blob = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- extraction
class _Cleaner:
    def __init__(self, patterns: list[str]):
        self.patterns = [re.compile(p) for p in patterns]

    def line(self, text: str) -> str:
        text = re.sub(r"\s+", " ", text).strip()
        for p in self.patterns:
            text = p.sub("", text)
        return re.sub(r"\s+", " ", text).strip()

    def lines(self, text: str) -> list[str]:
        out = []
        for raw in text.split("\n"):
            cleaned = self.line(raw)
            if cleaned and re.search(r"\w", cleaned):
                out.append(cleaned)
        return out


def _text_lines(el: Tag, cleaner: _Cleaner) -> list[str]:
    return cleaner.lines(el.get_text(""))


def _outermost(elements: list[Tag]) -> list[Tag]:
    ids = {id(e) for e in elements}
    return [e for e in elements if not any(id(p) in ids for p in e.parents)]


def _item_name(el: Tag, cleaner: _Cleaner) -> str:
    for sel in _HEADING_TAGS + [".name", ".title", "strong", "b"]:
        found = el.select_one(sel)
        if found is not None:
            name = cleaner.line(found.get_text(" "))
            if name:
                return name
    lines = _text_lines(el, cleaner)
    return lines[0][:80] if lines else ""


def _dedupe(seq: list[str]) -> list[str]:
    seen, out = set(), []
    for s in seq:
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def extract_page(html: str, *, page_type: str = "homepage", selectors: list[str] | None = None,
                 item_selector: str | None = None, exclude_selectors: list[str] | None = None,
                 ignore_patterns: list[str] | None = None) -> PageContent:
    """Extract a normalised, noise-free structured view of an HTML page."""
    cleaner = _Cleaner(DEFAULT_IGNORE_PATTERNS if ignore_patterns is None else ignore_patterns)
    soup = BeautifulSoup(html, "html.parser")

    title_tag = soup.find("title")
    title = cleaner.line(title_tag.get_text(" ")) if title_tag else ""

    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for name in _REMOVE_TAGS:
        for t in soup.find_all(name):
            t.decompose()
    for sel in _REMOVE_SELECTORS + list(exclude_selectors or []):
        for t in soup.select(sel):
            t.decompose()

    # Normalise whitespace inside text nodes, then mark block boundaries with newlines.
    for s in list(soup.find_all(string=True)):
        if isinstance(s, NavigableString):
            s.replace_with(re.sub(r"\s+", " ", str(s)))
    for t in soup.find_all(list(_BLOCK_TAGS)):
        t.insert_before("\n")
        t.append("\n")

    if selectors:
        scopes = _outermost([el for sel in selectors for el in soup.select(sel)])
    else:
        scopes = [soup.find("main") or soup.find("body") or soup]

    item_sel = item_selector or DEFAULT_ITEM_SELECTORS.get(page_type, "section")
    item_els = _outermost([el for sc in scopes for el in sc.select(item_sel)])
    item_ids = {id(e) for e in item_els}

    def inside_item(el: Tag) -> bool:
        return id(el) in item_ids or any(id(p) in item_ids for p in el.parents)

    items = []
    for el in item_els:
        name = _item_name(el, cleaner)
        if not name:
            continue
        lines = _text_lines(el, cleaner)
        items.append(Item(name=name, lines=lines, prices=find_prices("\n".join(lines))))

    headlines, ctas, lines = [], [], []
    for sc in scopes:
        for h in sc.find_all(["h1", "h2"]):
            if not inside_item(h):
                text = cleaner.line(h.get_text(" "))
                if text:
                    headlines.append(text)
        for c in sc.select(CTA_SELECTOR):
            text = cleaner.line(c.get_text(" "))
            if text:
                ctas.append(text)
        lines.extend(_text_lines(sc, cleaner))

    return PageContent(title=title, headlines=_dedupe(headlines), ctas=_dedupe(ctas), items=items,
                       lines=lines, prices=find_prices("\n".join(lines)))
