import unittest
from competitorspy.extract import extract_page, parse_price

PRICING_HTML = """<html><head><title>Plans | NovaKitchen</title>
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"AirFry Pro 5L","sku":"AF-5","offers":{"@type":"Offer","price":"6499","priceCurrency":"INR"}}</script>
</head><body><nav><a href="/">Home</a><a href="/products">Products</a></nav>
<div class="product-card" data-sku="MX-1"><h3>Mixer Grinder 750W</h3><span class="price">₹3,299</span></div>
<div class="product-card" data-sku="KT-2"><h3>Electric Kettle 1.5L</h3><p>Now <span class="price">Rs. 1,199</span> <s>₹1,499</s></p></div>
<div class="banner">Diwali Sale: flat 20% off on all kettles! Use code DIWALI20</div>
<script>var x = "₹99999";</script>
</body></html>"""

CAREERS_HTML = """<html><body><h1>Careers</h1>
<ul class="jobs"><li class="job"><h3>Senior Product Designer</h3><span>Bengaluru</span></li>
<li class="job"><h3>Field Sales Executive</h3><span>Hyderabad</span></li></ul></body></html>"""


class ParsePriceTest(unittest.TestCase):
    def test_rupee_symbol_with_commas(self):
        self.assertEqual(parse_price("₹3,299"), ("INR", 3299.0))

    def test_rs_prefix(self):
        self.assertEqual(parse_price("Rs. 1,199"), ("INR", 1199.0))

    def test_dollar(self):
        self.assertEqual(parse_price("$49.99/mo"), ("USD", 49.99))

    def test_no_price(self):
        self.assertIsNone(parse_price("Free shipping"))


class ExtractPageTest(unittest.TestCase):
    def setUp(self):
        self.page = extract_page(PRICING_HTML, url="https://novakitchen.example/pricing")

    def test_title(self):
        self.assertEqual(self.page.title, "Plans | NovaKitchen")

    def test_products_from_json_ld_and_cards(self):
        names = {p.name: p for p in self.page.products}
        self.assertEqual(set(names), {"AirFry Pro 5L", "Mixer Grinder 750W", "Electric Kettle 1.5L"})
        self.assertEqual(names["AirFry Pro 5L"].price, 6499.0)
        self.assertEqual(names["Mixer Grinder 750W"].price, 3299.0)

    def test_card_uses_first_price_not_struck_price(self):
        kettle = [p for p in self.page.products if p.name == "Electric Kettle 1.5L"][0]
        self.assertEqual(kettle.price, 1199.0)
        self.assertEqual(kettle.was_price, 1499.0)

    def test_product_key_prefers_sku(self):
        keys = {p.key for p in self.page.products}
        self.assertIn("MX-1", keys)
        self.assertIn("AF-5", keys)

    def test_promotions_found(self):
        self.assertEqual(len(self.page.promotions), 1)
        self.assertIn("20% off", self.page.promotions[0])

    def test_script_text_ignored(self):
        self.assertNotIn("99999", self.page.text)

    def test_layout_fingerprint_is_stable_across_text_edits(self):
        other = extract_page(PRICING_HTML.replace("Mixer Grinder", "Mixer Grinder Plus"), url="x")
        self.assertEqual(self.page.layout_signature, other.layout_signature)

    def test_layout_fingerprint_changes_on_redesign(self):
        redesigned = PRICING_HTML.replace('<div class="product-card"', '<article class="tile grid-item"')
        redesigned = redesigned.replace("</div>\n<div class=\"product-card\"", "</article>\n<article class=\"tile grid-item\"")
        other = extract_page(redesigned, url="x")
        self.assertNotEqual(self.page.layout_signature, other.layout_signature)


class JobsExtractTest(unittest.TestCase):
    def test_jobs_listed(self):
        page = extract_page(CAREERS_HTML, url="https://novakitchen.example/careers")
        self.assertEqual([j.title for j in page.jobs], ["Senior Product Designer", "Field Sales Executive"])
        self.assertEqual(page.jobs[0].location, "Bengaluru")


if __name__ == "__main__":
    unittest.main()


class TextLinesTest(unittest.TestCase):
    def test_text_has_one_line_per_block_and_skips_nav_and_footer(self):
        html = ("<body><header><nav><a>Home</a><a>Shop</a></nav></header><h1>Hello</h1>"
                "<p>First para.</p><div><p>Second para.</p></div><footer><p>© 2026</p></footer></body>")
        page = extract_page(html, url="x")
        self.assertEqual(page.text.splitlines(), ["Hello", "First para.", "Second para."])
