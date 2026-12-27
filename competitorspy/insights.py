"""Plain-language 'what it may mean' and 'what you could do' lines per change.

Deterministic templates, so a report never states something the pages don't
show. An optional AI summary layer can sit on top later (see README).
"""

MEANING = {
    "price_down": ("They may be chasing volume or clearing stock.",
                   "Check your price on the same product. Match only if this is a product you win on."),
    "price_up": ("They may have room to raise prices, or their costs went up.",
                 "If your price is now lower, say so in your next ad or WhatsApp message."),
    "new_product": ("They are entering a new segment.",
                    "Decide if you will answer with a similar product, or point buyers to what you do better."),
    "product_removed": ("Buyers of this product may be looking for a new seller.",
                        "If you sell something similar, promote it this week."),
    "product_renamed": ("Usually a branding change.", "No action needed unless the new name targets your buyers."),
    "promotion_started": ("A time-limited offer will pull some of your buyers this week.",
                          "Plan a response before the offer ends, such as a bundle rather than a straight discount."),
    "promotion_ended": ("Their prices go back to normal.", "Good week to run your own offer."),
    "new_service": ("They are adding reasons to buy from them beyond price.",
                    "Compare with what you include, and mention your own service if you already offer it."),
    "service_removed": ("A gap may open in their offer.", "If you offer this, make it visible."),
    "job_posted": ("Hiring shows where they plan to grow.", "Watch the city or team they are hiring for."),
    "job_closed": ("A role was filled or dropped.", "No action needed."),
    "announcement": ("Public news worth knowing.", "Read the post, then decide if it touches your market."),
    "redesign": ("A new look often comes before a push for sales.", "Look at the new pages and their main message."),
    "copy_change": ("They changed how they describe themselves.", "Read the new wording for new claims or promises."),
}


def meaning(kind):
    return MEANING.get(kind, ("", ""))
