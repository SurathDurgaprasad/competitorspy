from pathlib import Path

from competitorspy.extract import DEFAULT_IGNORE_PATTERNS, extract_page, find_prices

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "sites"


def read(site, week, name):
    return (FIX / site / f"week{week}" / name).read_text(encoding="utf-8")


# ---------- prices ----------
def test_find_prices_symbol_prefix_usd():
    prices = find_prices("Starter $9/month, Team $1,299.50 per year")
    assert [(p.currency, p.amount) for p in prices] == [("USD", 9.0), ("USD", 1299.5)]


def test_find_prices_euro_and_code_forms():
    prices = find_prices("€15 per month or EUR 90 per month or 40 GBP")
    assert [(p.currency, p.amount) for p in prices] == [("EUR", 15.0), ("EUR", 90.0), ("GBP", 40.0)]


def test_find_prices_ignores_plain_numbers():
    assert find_prices("1,284 visitors online, 40 regions, 90 days") == []


def test_price_display_keeps_original_text():
    (p,) = find_prices("only £49 today")
    assert p.display == "£49"


# ---------- extraction ----------
def test_strips_nav_footer_scripts_and_hidden_inputs():
    page = extract_page(read("bramblecloud", 1, "index.html"), page_type="homepage")
    text = "\n".join(page.lines)
    assert "Log in" not in text          # nav
    assert "Privacy" not in text         # footer
    assert "analytics" not in text       # script
    assert "f3a9c1d7e2b8" not in text    # csrf hidden input / meta
    assert "Bramblecloud keeps your team's files in sync across every device." in text


def test_volatile_timestamps_and_request_ids_are_removed():
    page = extract_page(read("bramblecloud", 1, "index.html"), page_type="homepage")
    text = "\n".join(page.lines)
    assert "2026-12-14" not in text
    assert "req_b11a" not in text


def test_extra_ignore_pattern_removes_text():
    html = "<main><p>1,284 visitors online now</p><p>Keep me</p></main>"
    page = extract_page(html, page_type="homepage",
                        ignore_patterns=DEFAULT_IGNORE_PATTERNS + [r"[\d,]+ visitors online now"])
    assert page.lines == ["Keep me"]


def test_whitespace_is_normalised():
    page = extract_page("<main><p>  Hello \n\n   world\t !  </p></main>", page_type="homepage")
    assert page.lines == ["Hello world !"]


def test_pricing_page_items_have_names_and_prices():
    page = extract_page(read("bramblecloud", 1, "pricing.html"), page_type="pricing")
    names = [i.name for i in page.items]
    assert names == ["Starter", "Team", "Enterprise"]
    assert [p.display for p in page.items[0].prices] == ["$9"]
    assert page.items[2].prices == []


def test_headlines_and_ctas_detected():
    page = extract_page(read("bramblecloud", 1, "index.html"), page_type="homepage")
    assert "Store everything, safely" in page.headlines
    assert "Start free trial" in page.ctas
    assert "Book a demo" in page.ctas


def test_careers_and_blog_items():
    jobs = extract_page(read("bramblecloud", 2, "careers.html"), page_type="careers")
    assert [i.name for i in jobs.items] == ["Backend Engineer", "Product Designer",
                                             "Senior Site Reliability Engineer"]
    blog = extract_page(read("bramblecloud", 2, "blog.html"), page_type="blog")
    assert blog.items[0].name == "Introducing the Scale plan"


def test_css_selector_restricts_tracking():
    html = "<main><div id='a'><h2>Tracked</h2></div><div id='b'><h2>Ignored</h2></div></main>"
    page = extract_page(html, page_type="homepage", selectors=["#a"])
    assert page.headlines == ["Tracked"]
    assert "Ignored" not in page.lines


def test_custom_item_selector():
    html = "<main><div class='tier'><h4>Gold</h4><span>$5</span></div></main>"
    page = extract_page(html, page_type="pricing", item_selector=".tier")
    assert page.items[0].name == "Gold"


def test_exclude_selectors():
    html = "<main><div class='promo'>Flash sale!</div><p>Real content</p></main>"
    page = extract_page(html, page_type="homepage", exclude_selectors=[".promo"])
    assert page.lines == ["Real content"]


def test_round_trip_dict():
    page = extract_page(read("quillstack", 1, "pricing.html"), page_type="pricing")
    from competitorspy.extract import PageContent
    again = PageContent.from_dict(page.to_dict())
    assert again == page


def test_noise_only_change_gives_identical_content():
    a = extract_page(read("ferntide", 1, "index.html"), page_type="homepage",
                     ignore_patterns=DEFAULT_IGNORE_PATTERNS + [r"[\d,]+ visitors online now"])
    b = extract_page(read("ferntide", 2, "index.html"), page_type="homepage",
                     ignore_patterns=DEFAULT_IGNORE_PATTERNS + [r"[\d,]+ visitors online now"])
    assert a == b
    assert a.content_hash() == b.content_hash()
