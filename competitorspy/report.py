"""Weekly report: email-safe HTML, plain text, JSON and a ready .eml (never sent here)."""
from __future__ import annotations

import html as h
import json
from datetime import datetime, timedelta
from email.message import EmailMessage
from email.utils import format_datetime

from .insights import meaning

INK, MUTED, LINE, BG, PANEL = "#1b1f24", "#5b6470", "#e3e6ea", "#f4f2ee", "#ffffff"
ACCENT = "#0f5c4d"
SEV = {"high": ("#b42318", "#fdecea", "Act on this"), "medium": ("#9a6700", "#fff4d6", "Worth a look"),
       "low": ("#475467", "#eef1f4", "For the record")}
SKIP_WORDS = {
    "robots": "the site's robots.txt asks bots not to read this page, so we left it alone",
    "challenge": "the page showed a bot check, and we never try to get past one",
    "sign_in": "the page asks for a sign-in, and we only read public pages",
    "not_registered": "this address is not on the competitor's own site",
}


def week_label(as_of: str) -> str:
    end = datetime.fromisoformat(as_of)
    start = end - timedelta(days=6)
    if start.month == end.month:
        return f"{start.day} to {end.day} {end:%b %Y}"
    return f"{start.day} {start:%b} to {end.day} {end:%b %Y}"


def _skip_text(s):
    return SKIP_WORDS.get(s.reason, s.message)


def _link_list(urls):
    return " · ".join(f'<a href="{h.escape(u)}" style="color:{ACCENT};">{h.escape(u.split("//", 1)[-1])}</a>' for u in urls)


def _badge(sev, label):
    fg, bg, _ = SEV[sev]
    return (f'<span style="display:inline-block;padding:2px 8px;border-radius:10px;font-size:12px;'
            f'font-weight:600;color:{fg};background:{bg};">{h.escape(label)}</span>')


def headline(result) -> str:
    n = len(result.changes)
    high = [c for c in result.changes if c.severity == "high"]
    if result.baseline:
        return "First look saved. Changes start showing from next week."
    if not n:
        return "A quiet week: no changes on the pages we watch."
    lead = high[0] if high else result.changes[0]
    what = lead.summary.split(" (")[0].rstrip(".”“ ")
    what = what[0].lower() + what[1:]
    if "“" in what:
        what = what.split(":")[0]
    return f"{n} changes this week, {len(high)} worth acting on. The biggest: {lead.competitor} {what}."


def render_html(result) -> str:
    client = result.client
    high = [c for c in result.changes if c.severity == "high"]
    by_comp = {name: [c for c in result.changes if c.competitor == name] for name in result.competitors}

    def act_row(c):
        why, todo = meaning(c.kind)
        return (f'<tr><td style="padding:14px 16px;border-top:1px solid {LINE};">'
                f'<div style="font-size:12px;color:{MUTED};text-transform:uppercase;letter-spacing:.06em;">{h.escape(c.competitor)} · {h.escape(c.label)}</div>'
                f'<div style="font-size:16px;font-weight:600;margin:4px 0 6px;color:{INK};">{h.escape(c.summary)}</div>'
                f'<div style="font-size:14px;color:{INK};"><b>What it may mean:</b> {h.escape(why)}</div>'
                f'<div style="font-size:14px;color:{INK};margin-top:2px;"><b>You could:</b> {h.escape(todo)}</div>'
                f'<div style="font-size:12px;margin-top:6px;color:{MUTED};">Seen on {_link_list(c.urls)}</div></td></tr>')

    def comp_block(name, items):
        counts = {}
        for c in items:
            counts[c.label] = counts.get(c.label, 0) + 1
        chips = " ".join(f'<span style="font-size:12px;color:{MUTED};">{v} {h.escape(k.lower())}</span>' for k, v in counts.items())
        rows = "".join(
            f'<tr><td style="padding:10px 0;border-top:1px solid {LINE};vertical-align:top;width:120px;">{_badge(c.severity, c.label)}</td>'
            f'<td style="padding:10px 0 10px 12px;border-top:1px solid {LINE};font-size:14px;color:{INK};">{h.escape(c.summary)}'
            f'<div style="font-size:12px;color:{MUTED};margin-top:3px;">{_link_list(c.urls)}</div></td></tr>' for c in items)
        if not items:
            rows = f'<tr><td style="padding:10px 0;color:{MUTED};font-size:14px;">No changes on the pages we watch.</td></tr>'
        return (f'<h3 style="margin:26px 0 4px;font-size:18px;color:{INK};">{h.escape(name)}</h3>'
                f'<div style="margin-bottom:6px;">{chips}</div>'
                f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0">{rows}</table>')

    skipped = "".join(f'<li style="margin:4px 0;"><a href="{h.escape(s.url)}" style="color:{ACCENT};">{h.escape(s.url.split("//", 1)[-1])}</a>: '
                      f'{h.escape(_skip_text(s))}.</li>' for s in result.skipped)
    stats = [(len(result.changes), "changes"), (len(high), "to act on"), (len(result.competitors), "competitors"),
             (result.pages_read, "pages read")]
    stat_cells = "".join(f'<td style="padding:12px 8px;text-align:center;"><div style="font-size:26px;font-weight:700;color:{INK};">{v}</div>'
                         f'<div style="font-size:12px;color:{MUTED};">{l}</div></td>' for v, l in stats)

    body = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>CompetitorSpy weekly report</title></head>
<body style="margin:0;background:{BG};font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:{INK};">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:{BG};"><tr><td align="center" style="padding:24px 12px;">
<table role="presentation" width="640" cellspacing="0" cellpadding="0" style="max-width:640px;width:100%;background:{PANEL};border-radius:14px;border:1px solid {LINE};">
<tr><td style="padding:24px 28px 8px;">
<div style="font-size:13px;font-weight:700;letter-spacing:.08em;color:{ACCENT};">COMPETITORSPY · WEEKLY REPORT</div>
<h1 style="font-size:24px;line-height:1.25;margin:8px 0 4px;color:{INK};">{h.escape(client['name'])}: {h.escape(week_label(result.as_of))}</h1>
<p style="font-size:16px;line-height:1.5;margin:8px 0 0;color:{INK};">{h.escape(headline(result))}</p>
</td></tr>
<tr><td style="padding:8px 20px;"><table role="presentation" width="100%" style="background:{BG};border-radius:10px;"><tr>{stat_cells}</tr></table></td></tr>
<tr><td style="padding:8px 28px;" id="act-on">
<h2 style="font-size:19px;margin:18px 0 4px;">Act on this week</h2>
<p style="font-size:13px;color:{MUTED};margin:0 0 6px;">The changes most likely to move your sales, with a suggested response.</p>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border:1px solid {LINE};border-radius:10px;">
{''.join(act_row(c) for c in high) or f'<tr><td style="padding:14px 16px;color:{MUTED};">Nothing urgent this week.</td></tr>'}
</table></td></tr>
<tr><td style="padding:8px 28px;" id="all-changes">
<h2 style="font-size:19px;margin:22px 0 0;">Every change, by competitor</h2>
{''.join(comp_block(n, by_comp[n]) for n in result.competitors)}
</td></tr>
<tr><td style="padding:8px 28px 4px;">
<h2 style="font-size:16px;margin:22px 0 4px;">Pages we did not read</h2>
<ul style="font-size:13px;color:{MUTED};padding-left:18px;margin:4px 0;">{skipped or '<li>None this week.</li>'}</ul>
</td></tr>
<tr><td style="padding:16px 28px 24px;font-size:12px;color:{MUTED};line-height:1.5;border-top:1px solid {LINE};">
CompetitorSpy reads only public pages you registered, follows each site's robots.txt, waits between visits and never signs in or gets past a bot check.
Each change links to the page it was seen on; check the page before you act. Prices and offers can change after this report was made on {datetime.fromisoformat(result.as_of):%d %b %Y}.
</td></tr></table></td></tr></table></body></html>"""
    return body


def render_text(result) -> str:
    lines = [f"CompetitorSpy weekly report for {result.client['name']}, {week_label(result.as_of)}", "",
             headline(result), ""]
    high = [c for c in result.changes if c.severity == "high"]
    if high:
        lines.append("ACT ON THIS WEEK")
        for c in high:
            why, todo = meaning(c.kind)
            lines += [f"- {c.competitor}: {c.summary}", f"  What it may mean: {why}", f"  You could: {todo}",
                      *[f"  {u}" for u in c.urls]]
        lines.append("")
    for name in result.competitors:
        items = [c for c in result.changes if c.competitor == name]
        lines.append(name.upper())
        lines += [f"- [{c.label}] {c.summary}\n  " + "\n  ".join(c.urls) for c in items] or ["- No changes."]
        lines.append("")
    if result.skipped:
        lines.append("PAGES WE DID NOT READ")
        lines += [f"- {s.url}: {_skip_text(s)}." for s in result.skipped]
    return "\n".join(lines) + "\n"


def render_json(result) -> str:
    return json.dumps({
        "client": result.client["id"], "as_of": result.as_of, "week": week_label(result.as_of),
        "headline": headline(result), "baseline": result.baseline,
        "changes": [c.to_dict() for c in result.changes],
        "skipped": [s.__dict__ for s in result.skipped], "pages_read": result.pages_read,
    }, ensure_ascii=False, indent=2, default=str)


def render_eml(result, sender: str) -> str:
    msg = EmailMessage()
    names = ", ".join(result.competitors)
    msg["Subject"] = f"Competitor watch {week_label(result.as_of)}: {len(result.changes)} changes at {names}"
    msg["From"] = sender
    msg["To"] = result.client["email"]
    msg["Date"] = format_datetime(datetime.fromisoformat(result.as_of).astimezone())
    msg.set_content(render_text(result))
    msg.add_alternative(render_html(result), subtype="html")
    return msg.as_string()
