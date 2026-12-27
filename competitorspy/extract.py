"""Turn a public HTML page into structured facts we can compare week to week.

Standard library only. The parser builds a small element tree, then pulls out:
products and prices (schema.org JSON-LD first, then product/plan cards),
job openings, promotion lines, services, announcements, visible text, and a
layout signature that changes on a redesign but not on a copy edit.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

SKIP_TAGS = {"script", "style", "noscript", "template", "svg"}
VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link",
             "meta", "param", "source", "track", "wbr"}
BLOCK_TAGS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
              "header", "footer", "main", "aside", "nav", "td", "th", "tr", "dd", "dt",
              "blockquote", "figcaption", "span", "a", "s", "del", "strike", "button"}
LINE_TAGS = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "main",
             "aside", "tr", "dd", "dt", "blockquote", "figcaption", "ul", "ol", "table", "form", "br"}
STRUCK_TAGS = {"s", "del", "strike"}
CARD_HINTS = ("product", "plan", "pricing-card", "price-card", "tier", "package", "item-card")
JOB_HINTS = ("job", "opening", "position", "vacanc", "career-item", "role")
SERVICE_HINTS = ("service",)
NEWS_HINTS = ("news", "post", "announcement", "press", "blog-item", "update")

CURRENCY_PATTERNS = [
    ("INR", re.compile(r"(?:₹|\bRs\.?|\bINR)\s?([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)),
    ("USD", re.compile(r"(?:US\$|\$|\bUSD)\s?([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)),
    ("EUR", re.compile(r"(?:€|\bEUR)\s?([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)),
    ("GBP", re.compile(r"(?:£|\bGBP)\s?([0-9][0-9,]*(?:\.[0-9]+)?)", re.I)),
]
PROMO_RE = re.compile(
    r"(\d{1,2}\s?%\s?off|\bsale\b|\bdiscount|\bcoupon|\bpromo(?:tion)?\s?code|\buse code\b|"
    r"\bflat\s+(?:₹|rs\.?)?\s?\d|\bbuy\s+\d+\s+get\b|\bbogo\b|\blimited[- ]time\b|\bfree\s+(?:shipping|delivery|trial)\b|"
    r"\bcashback\b|\bclearance\b)", re.I)


def parse_price(text: str):
    """Return (currency, amount) for the first price in text, or None."""
    best = None
    for cur, pat in CURRENCY_PATTERNS:
        m = pat.search(text or "")
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), cur, float(m.group(1).replace(",", "")))
    return None if best is None else (best[1], best[2])


@dataclass
class Node:
    tag: str
    attrs: dict
    parent: "Node | None" = None
    children: list = field(default_factory=list)  # Node or str

    @property
    def cls(self) -> str:
        return (self.attrs.get("class") or "").lower()

    def text(self, skip_struck: bool = False) -> str:
        out = []
        for c in self.children:
            if isinstance(c, str):
                out.append(c)
            elif c.tag in SKIP_TAGS or (skip_struck and c.tag in STRUCK_TAGS):
                continue
            else:
                out.append(" " + c.text(skip_struck) + " ")
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def lines(self) -> list[str]:
        """Visible text, one line per block element, leaving out nav, header and footer."""
        out, buf = [], []

        def flush():
            t = re.sub(r"\s+", " ", "".join(buf)).strip()
            if t:
                out.append(t)
            buf.clear()

        def walk(n):
            for c in n.children:
                if isinstance(c, str):
                    buf.append(c)
                elif c.tag in SKIP_TAGS or c.tag in ("nav", "header", "footer"):
                    continue
                elif c.tag in LINE_TAGS:
                    flush()
                    walk(c)
                    flush()
                else:
                    buf.append(" ")
                    walk(c)
                    buf.append(" ")
        walk(self)
        flush()
        return out

    def iter(self):
        yield self
        for c in self.children:
            if isinstance(c, Node):
                yield from c.iter()

    def find_all(self, pred):
        return [n for n in self.iter() if n is not self and pred(n)]


class _TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root", {})
        self.cur = self.root
        self.json_ld: list[str] = []
        self._in_jsonld = False

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "") for k, v in attrs}
        node = Node(tag, a, self.cur)
        self.cur.children.append(node)
        if tag == "script" and a.get("type", "").lower() == "application/ld+json":
            self._in_jsonld = True
        if tag not in VOID_TAGS:
            self.cur = node

    def handle_startendtag(self, tag, attrs):
        self.cur.children.append(Node(tag, {k: (v or "") for k, v in attrs}, self.cur))

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent
        if tag == "script":
            self._in_jsonld = False

    def handle_data(self, data):
        if self._in_jsonld:
            self.json_ld.append(data)
        self.cur.children.append(data)


@dataclass
class Product:
    name: str
    key: str
    price: float | None = None
    currency: str | None = None
    was_price: float | None = None

    def to_dict(self):
        return self.__dict__.copy()


@dataclass
class Job:
    title: str
    location: str = ""

    def to_dict(self):
        return self.__dict__.copy()


@dataclass
class PageData:
    url: str
    title: str = ""
    text: str = ""
    products: list = field(default_factory=list)
    jobs: list = field(default_factory=list)
    promotions: list = field(default_factory=list)
    services: list = field(default_factory=list)
    announcements: list = field(default_factory=list)
    headings: list = field(default_factory=list)
    nav: list = field(default_factory=list)
    layout_signature: str = ""

    def to_dict(self):
        d = self.__dict__.copy()
        d["products"] = [p.to_dict() for p in self.products]
        d["jobs"] = [j.to_dict() for j in self.jobs]
        return d

    @classmethod
    def from_dict(cls, d):
        d = dict(d)
        d["products"] = [Product(**p) for p in d.get("products", [])]
        d["jobs"] = [Job(**j) for j in d.get("jobs", [])]
        return cls(**d)


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _heading(node: Node) -> str:
    for n in node.iter():
        if n.tag in ("h1", "h2", "h3", "h4", "h5", "h6") or "title" in n.cls or "name" in n.cls:
            t = n.text()
            if t:
                return t
    return ""


def _json_ld_items(raw_blocks):
    for raw in raw_blocks:
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            item = stack.pop(0)
            if not isinstance(item, dict):
                continue
            if "@graph" in item:
                stack.extend(item["@graph"])
            if item.get("@type") == "ItemList":
                stack.extend(e.get("item", e) for e in item.get("itemListElement", []) if isinstance(e, dict))
            yield item


def _has_hint(node: Node, hints) -> bool:
    c = node.cls
    return any(h in c for h in hints) or any(h in node.attrs.get("data-type", "").lower() for h in hints)


def _outermost(nodes):
    keep = set(map(id, nodes))
    out = []
    for n in nodes:
        p, inside = n.parent, False
        while p is not None:
            if id(p) in keep:
                inside = True
                break
            p = p.parent
        if not inside:
            out.append(n)
    return out


def _layout_signature(root: Node) -> str:
    parts = []

    def walk(n, depth):
        if n.tag in SKIP_TAGS or depth > 12:
            return
        if n.tag != "#root":
            classes = " ".join(sorted(n.cls.split()))
            parts.append(f"{depth}:{n.tag}.{classes}")
        for c in n.children:
            if isinstance(c, Node):
                walk(c, depth + 1)

    walk(root, 0)
    # collapse repeated siblings so adding a 5th product card is not a "redesign"
    dedup = []
    for p in parts:
        if not dedup or dedup[-1] != p:
            dedup.append(p)
    return hashlib.sha256("\n".join(sorted(set(dedup))).encode()).hexdigest()[:16]


def extract_page(html: str, url: str) -> PageData:
    tb = _TreeBuilder()
    tb.feed(html or "")
    tb.close()
    root = tb.root
    page = PageData(url=url)

    titles = root.find_all(lambda n: n.tag == "title")
    page.title = titles[0].text() if titles else ""
    body = (root.find_all(lambda n: n.tag == "body") or [root])[0]
    page.text = "\n".join(body.lines())

    seen = set()
    # 1. schema.org JSON-LD
    for item in _json_ld_items(tb.json_ld):
        t = item.get("@type")
        types = t if isinstance(t, list) else [t]
        if "Product" in types or "Service" in types and item.get("offers"):
            offers = item.get("offers") or {}
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            price = offers.get("price") or offers.get("lowPrice")
            name = (item.get("name") or "").strip()
            if not name:
                continue
            key = str(item.get("sku") or item.get("productID") or _slug(name))
            p = Product(name=name, key=key,
                        price=float(str(price).replace(",", "")) if price not in (None, "") else None,
                        currency=offers.get("priceCurrency"))
            page.products.append(p)
            seen.add(_slug(name))
        elif "JobPosting" in types:
            loc = item.get("jobLocation") or {}
            if isinstance(loc, list):
                loc = loc[0] if loc else {}
            city = ((loc.get("address") or {}).get("addressLocality", "")) if isinstance(loc, dict) else ""
            page.jobs.append(Job(title=item.get("title", "").strip(), location=city))

    # 2. product / plan cards
    cards = _outermost(body.find_all(lambda n: n.tag not in ("span", "a") and _has_hint(n, CARD_HINTS)
                                     and not n.cls.startswith("products") and parse_price(n.text())))
    for card in cards:
        name = _heading(card)
        if not name or _slug(name) in seen:
            continue
        current = parse_price(card.text(skip_struck=True))
        struck = [s for s in card.find_all(lambda n: n.tag in STRUCK_TAGS or "was" in n.cls.split() or "mrp" in n.cls)]
        was = parse_price(struck[0].text()) if struck else None
        key = card.attrs.get("data-sku") or card.attrs.get("data-id") or _slug(name)
        page.products.append(Product(name=name, key=key,
                                     price=current[1] if current else None,
                                     currency=current[0] if current else None,
                                     was_price=was[1] if was else None))
        seen.add(_slug(name))

    # 3. jobs
    if not page.jobs:
        for job in _outermost(body.find_all(lambda n: n.tag in ("li", "div", "article", "tr") and _has_hint(n, JOB_HINTS)
                                            and not any(h in n.cls for h in ("jobs", "openings", "positions")))):
            title = _heading(job)
            if not title:
                continue
            rest = job.text().replace(title, "", 1).strip(" -|·,")
            page.jobs.append(Job(title=title, location=rest.split("  ")[0][:60]))

    # 4. services and announcements
    for n in _outermost(body.find_all(lambda n: n.tag in ("li", "div", "article", "section") and _has_hint(n, SERVICE_HINTS)
                                      and n.cls.strip() not in ("services", "service-list"))):
        name = _heading(n) or n.text()[:80]
        if name and name not in page.services:
            page.services.append(name)
    for n in _outermost(body.find_all(lambda n: n.tag in ("li", "div", "article") and _has_hint(n, NEWS_HINTS)
                                      and not _has_hint(n, CARD_HINTS))):
        head = _heading(n) or n.text()[:100]
        if head and head not in page.announcements:
            page.announcements.append(head)

    # 5. promotions: smallest block whose own text matches
    blocks = body.find_all(lambda n: n.tag in BLOCK_TAGS - {"span", "a", "s", "del", "strike"})
    hits = [b for b in blocks if PROMO_RE.search(b.text())]
    leaves = [b for b in hits if not any(PROMO_RE.search(c.text()) for c in b.find_all(lambda x: x in hits))]
    for b in leaves:
        t = b.text()
        if t and len(t) <= 240 and t not in page.promotions:
            page.promotions.append(t)

    page.headings = [h.text() for h in body.find_all(lambda n: n.tag in ("h1", "h2")) if h.text()]
    page.nav = [a.text() for nav in body.find_all(lambda n: n.tag == "nav") for a in nav.find_all(lambda n: n.tag == "a") if a.text()]
    page.layout_signature = _layout_signature(body)
    return page
