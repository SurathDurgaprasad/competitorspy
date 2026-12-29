from pathlib import Path

from competitorspy.diff import diff_pages, overall_score, significance_level
from competitorspy.extract import extract_page

FIX = Path(__file__).resolve().parent.parent / "fixtures" / "sites"


def both(site, name, page_type):
    out = []
    for wk in (1, 2):
        html = (FIX / site / f"week{wk}" / name).read_text(encoding="utf-8")
        out.append(extract_page(html, page_type=page_type))
    return out


def kinds(changes):
    return sorted(c.kind for c in changes)


def test_price_increase_detected_with_old_and_new():
    old, new = both("bramblecloud", "pricing.html", "pricing")
    changes = diff_pages(old, new, "pricing")
    pc = [c for c in changes if c.kind == "pricing_change"]
    assert len(pc) == 1
    assert pc[0].item == "Starter"
    assert pc[0].old == "$9" and pc[0].new == "$12"
    assert "+33.3%" in pc[0].detail
    assert "$9 → $12" in pc[0].title


def test_new_plan_detected_as_new_product():
    old, new = both("bramblecloud", "pricing.html", "pricing")
    changes = diff_pages(old, new, "pricing")
    np = [c for c in changes if c.kind == "new_product"]
    assert [c.item for c in np] == ["Scale"]
    assert "$79" in np[0].detail


def test_price_decrease_in_euros():
    old, new = both("quillstack", "pricing.html", "pricing")
    changes = diff_pages(old, new, "pricing")
    assert kinds(changes) == ["pricing_change"]
    assert changes[0].old == "€40" and changes[0].new == "€35"
    assert "-12.5%" in changes[0].detail


def test_new_and_removed_products():
    old, new = both("quillstack", "products.html", "product")
    changes = diff_pages(old, new, "product")
    assert {(c.kind, c.item) for c in changes} == {
        ("new_product", "Quill AI Assist"), ("removed_product", "Quill Archive")}


def test_new_job_posting():
    old, new = both("bramblecloud", "careers.html", "careers")
    changes = diff_pages(old, new, "careers")
    assert [(c.kind, c.item) for c in changes] == [("new_job", "Senior Site Reliability Engineer")]


def test_new_blog_post():
    old, new = both("bramblecloud", "blog.html", "blog")
    changes = diff_pages(old, new, "blog")
    assert [(c.kind, c.item) for c in changes] == [("new_blog_post", "Introducing the Scale plan")]


def test_headline_cta_and_new_section_on_homepage():
    old, new = both("bramblecloud", "index.html", "homepage")
    changes = diff_pages(old, new, "homepage")
    by_kind = {c.kind: c for c in changes}
    assert by_kind["headline_change"].old == "Store everything, safely"
    assert by_kind["headline_change"].new == "Storage that scales with you"
    assert by_kind["cta_change"].old == "Start free trial"
    assert by_kind["cta_change"].new == "Get started free"
    assert by_kind["new_section"].item == "Edge caching"


def test_identical_pages_have_no_changes():
    old, _ = both("quillstack", "careers.html", "careers")
    assert diff_pages(old, old, "careers") == []


def test_removed_job():
    new, old = both("bramblecloud", "careers.html", "careers")  # reversed
    changes = diff_pages(old, new, "careers")
    assert [(c.kind, c.item) for c in changes] == [("removed_job", "Senior Site Reliability Engineer")]


def test_text_only_change_is_low_significance():
    a = extract_page("<main><p>We ship weekly.</p></main>", page_type="homepage")
    b = extract_page("<main><p>We ship daily.</p></main>", page_type="homepage")
    (c,) = diff_pages(a, b, "homepage")
    assert c.kind == "text_change"
    assert c.score < 20


def test_pricing_scores_above_blog_scores():
    old, new = both("bramblecloud", "pricing.html", "pricing")
    pricing = max(c.score for c in diff_pages(old, new, "pricing"))
    old, new = both("bramblecloud", "blog.html", "blog")
    blog = max(c.score for c in diff_pages(old, new, "blog"))
    assert pricing > blog


def test_bigger_price_moves_score_higher():
    a = extract_page("<main><div class='plan'><h3>X</h3>$10</div></main>", page_type="pricing")
    small = extract_page("<main><div class='plan'><h3>X</h3>$11</div></main>", page_type="pricing")
    big = extract_page("<main><div class='plan'><h3>X</h3>$20</div></main>", page_type="pricing")
    assert diff_pages(a, big, "pricing")[0].score > diff_pages(a, small, "pricing")[0].score


def test_page_level_prices_without_items():
    a = extract_page("<main><p>Only $5 a month</p></main>", page_type="pricing", item_selector=".none")
    b = extract_page("<main><p>Only $7 a month</p></main>", page_type="pricing", item_selector=".none")
    changes = diff_pages(a, b, "pricing")
    assert any(c.kind == "pricing_change" and c.old == "$5" and c.new == "$7" for c in changes)


def test_overall_score_and_levels():
    assert overall_score([]) == 0
    assert overall_score([90, 50, 10]) == min(100, round(90 + 0.25 * 60))
    assert significance_level(0) == "none"
    assert significance_level(10) == "low"
    assert significance_level(40) == "medium"
    assert significance_level(75) == "high"
