"""Sends a finished report by email through Resend's HTTP API.

Off unless CS_SEND_ENABLED=1. CS_SEND_ONLY_TO (comma list) limits recipients,
for a first live run that should reach only the owner. The API key comes from
the environment (CS_RESEND_API_KEY), never from a file in the repository.
The HTTP call is injectable, so tests never reach the network.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

RESEND_URL = "https://api.resend.com/emails"


class SendDisabled(RuntimeError):
    pass


def _http_post(url, headers, body):
    req = urllib.request.Request(url, data=body.encode(), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 fixed https URL
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


class Mailer:
    def __init__(self, env, http=_http_post):
        self.env = env
        self.http = http

    @property
    def enabled(self) -> bool:
        return self.env.get("CS_SEND_ENABLED") == "1"

    def send(self, to: str, subject: str, html: str, text: str) -> str:
        if not self.enabled:
            raise SendDisabled("sending is off (set CS_SEND_ENABLED=1 to turn it on)")
        key, sender = self.env.get("CS_RESEND_API_KEY"), self.env.get("CS_MAIL_FROM")
        if not key or not sender:
            raise SendDisabled("CS_RESEND_API_KEY and CS_MAIL_FROM must both be set")
        only = [a.strip().lower() for a in self.env.get("CS_SEND_ONLY_TO", "").split(",") if a.strip()]
        if only and to.lower() not in only:
            raise SendDisabled(f"{to} is not in CS_SEND_ONLY_TO")
        body = json.dumps({"from": sender, "to": [to], "subject": subject, "html": html, "text": text})
        status, resp = self.http(RESEND_URL, {"Authorization": f"Bearer {key}",
                                              "Content-Type": "application/json"}, body)
        if status >= 300:
            raise RuntimeError(f"mail provider answered {status}: {resp[:200]}")
        return json.loads(resp).get("id", "")
