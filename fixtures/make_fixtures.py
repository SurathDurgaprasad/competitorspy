"""Builds two made-up competitor sites, each in two versions (week 1 and week 2).

Every business here is invented. Hosts use the reserved .example domain, so
nothing can ever resolve to a real company. Run: python3 fixtures/make_fixtures.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEEKS = {"2026-12-19": "week1", "2026-12-26": "week2"}

NOVA = {
    "week1": {
        "products": [("AF-5", "AirFry Pro 5L", 6499, None), ("MX-1", "Mixer Grinder 750W", 3299, None),
                     ("KT-2", "Electric Kettle 1.5L", 1199, 1499), ("TS-4", "Pop-up Toaster", 1799, None)],
        "promo": "Diwali Sale: flat 20% off on all kettles. Use code DIWALI20.",
        "services": ["Doorstep demo", "2-year warranty"],
        "jobs": [("Senior Product Designer", "Bengaluru"), ("Field Sales Executive", "Hyderabad")],
        "news": ["NovaKitchen wins Best Kitchen Brand 2026", "How to clean your air fryer in 5 minutes"],
        "tagline": "Kitchen appliances built for Indian cooking.",
    },
    "week2": {
        "products": [("AF-5", "AirFry Pro 5L", 5499, 6499), ("MX-1", "Mixer Grinder 750W", 3299, None),
                     ("KT-2", "Electric Kettle 1.5L", 1199, 1499), ("TS-4", "Pop-up Toaster", 1799, None),
                     ("IC-9", "Smart Induction Cooktop", 3999, None)],
        "promo": "New Year Sale: up to 25% off air fryers till 5 January. Free delivery on orders above ₹999.",
        "services": ["Doorstep demo", "2-year warranty", "Free installation in Hyderabad and Bengaluru"],
        "jobs": [("Senior Product Designer", "Bengaluru"), ("Field Sales Executive", "Hyderabad"),
                 ("Head of Growth", "Mumbai")],
        "news": ["Now delivering in Pune and Nagpur", "NovaKitchen wins Best Kitchen Brand 2026",
                 "How to clean your air fryer in 5 minutes"],
        "tagline": "Kitchen appliances built for Indian cooking. Now with same-week delivery in 12 cities.",
    },
}

URBAN = {
    "week1": {
        "products": [("CM-100", "BrewMaster Espresso Machine", 18990), ("GR-20", "Burr Coffee Grinder", 4490),
                     ("FP-3", "French Press 1L", 1290)],
        "services": ["Machine servicing"],
        "jobs": [("Barista Trainer", "Chennai"), ("Customer Support Associate", "Remote")],
        "news": ["Our story: from a Chennai garage to 40,000 homes"],
        "nav": ["Home", "Machines", "Careers", "Blog"],
        "layout": "classic",
    },
    "week2": {
        "products": [("CM-100", "BrewMaster Espresso Machine", 19590), ("GR-20", "Burr Coffee Grinder", 4490)],
        "services": ["Machine servicing", "Monthly bean subscription"],
        "jobs": [("Barista Trainer", "Chennai")],
        "news": ["Introducing UrbanBrew Club: fresh beans every month",
                 "Our story: from a Chennai garage to 40,000 homes"],
        "nav": ["Home", "Machines", "Subscriptions", "Careers", "Blog"],
        "layout": "grid",
    },
}


def rupees(v):
    s = str(v)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        out = ""
        while len(head) > 2:
            out = "," + head[-2:] + out
            head = head[:-2]
        s = head + out + "," + tail
    return "₹" + s


def shell(title, body, nav, extra_head="", layout="classic"):
    navhtml = "".join(f'<a href="/{n.lower() if n != "Home" else ""}">{n}</a>' for n in nav)
    wrap_open = '<div class="container">' if layout == "classic" else '<main class="shell shell--grid"><div class="hero-band"></div>'
    wrap_close = "</div>" if layout == "classic" else "</main>"
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>{title}</title>{extra_head}</head>"
            f"<body><header class='site-header'><nav>{navhtml}</nav></header>{wrap_open}{body}{wrap_close}"
            f"<footer><p>Sample site made for CompetitorSpy tests. Not a real business.</p></footer></body></html>")


def nova_site(d):
    nav = ["Home", "Products", "Careers", "News"]
    jsonld = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "item": {
            "@type": "Product", "name": n, "sku": sku,
            "offers": {"@type": "Offer", "price": str(p), "priceCurrency": "INR"}}}
        for i, (sku, n, p, _) in enumerate(d["products"])]}
    cards = "".join(
        f'<div class="product-card" data-sku="{sku}"><h3>{n}</h3><p>'
        + (f'<span class="price">{rupees(p)}</span> <s>{rupees(w)}</s>' if w else f'<span class="price">{rupees(p)}</span>')
        + "</p></div>" for sku, n, p, w in d["products"])
    services = "".join(f'<li class="service"><h4>{s}</h4></li>' for s in d["services"])
    return {
        "index": shell("NovaKitchen | Home", f"<h1>NovaKitchen</h1><p>{d['tagline']}</p>"
                       f"<div class='offer-banner'><p>{d['promo']}</p></div><ul class='services'>{services}</ul>", nav),
        "products": shell("NovaKitchen | Products", f"<h1>Products</h1><div class='promo-strip'><p>{d['promo']}</p></div>"
                          f"<section class='products-grid'>{cards}</section>", nav,
                          f'<script type="application/ld+json">{json.dumps(jsonld, ensure_ascii=False)}</script>'),
        "careers": shell("NovaKitchen | Careers", "<h1>Careers</h1><ul class='jobs'>" + "".join(
            f'<li class="job"><h3>{t}</h3><span>{loc}</span></li>' for t, loc in d["jobs"]) + "</ul>", nav),
        "news": shell("NovaKitchen | News", "<h1>News</h1>" + "".join(
            f'<article class="post"><h2>{t}</h2></article>' for t in d["news"]), nav),
    }


def urban_site(d):
    nav, layout = d["nav"], d["layout"]
    if layout == "classic":
        cards = "".join(f'<div class="product-card" data-sku="{sku}"><h3>{n}</h3><span class="price">{rupees(p)}</span></div>'
                        for sku, n, p in d["products"])
    else:
        cards = "".join(f'<article class="product-tile tile--elevated" data-sku="{sku}"><div class="tile-body">'
                        f'<h3 class="tile-title">{n}</h3><div class="tile-price"><span class="price">{rupees(p)}</span></div></div></article>'
                        for sku, n, p in d["products"])
    services = "".join(f'<div class="service-item"><h4>{s}</h4></div>' for s in d["services"])
    return {
        "index": shell("UrbanBrew | Coffee machines for home", f"<h1>UrbanBrew</h1><p>Cafe-style coffee at home.</p>{services}", nav, layout=layout),
        "machines": shell("UrbanBrew | Machines", f"<h1>Machines</h1><section>{cards}</section>", nav, layout=layout),
        "careers": shell("UrbanBrew | Careers", "<h1>Careers</h1>" + "".join(
            f'<div class="opening"><h3>{t}</h3><p>{loc}</p></div>' for t, loc in d["jobs"]), nav, layout=layout),
        "blog": shell("UrbanBrew | Blog", "<h1>Blog</h1>" + "".join(
            f'<div class="blog-item"><h2>{t}</h2></div>' for t in d["news"]), nav, layout=layout),
        # both pages below must be skipped by the fetcher
        "wholesale-prices": shell("UrbanBrew | Wholesale", "<h1>Dealer prices</h1><p>₹12,000</p>", nav),
        "offers": "<html><body><h1>Checking your browser</h1><div class='g-recaptcha'></div></body></html>",
    }


def main():
    for week in WEEKS.values():
        for host, pages in (("novakitchen.example", nova_site(NOVA[week])), ("urbanbrew.example", urban_site(URBAN[week]))):
            d = ROOT / week / host
            d.mkdir(parents=True, exist_ok=True)
            for name, html in pages.items():
                (d / f"{name}.html").write_text(html, encoding="utf-8")
        (ROOT / week / "urbanbrew.example" / "robots.txt").write_text(
            "User-agent: *\nDisallow: /wholesale-prices\nCrawl-delay: 5\n", encoding="utf-8")
        (ROOT / week / "novakitchen.example" / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    print("fixtures written to", ROOT)


if __name__ == "__main__":
    main()
