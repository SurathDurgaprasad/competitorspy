"""Mailer (Resend HTTP API) with a fake HTTP call: nothing leaves the machine."""
import json

import pytest

from competitorspy.mailer import RESEND_URL, Mailer, SendDisabled


class FakeHTTP:
    def __init__(self, status=200):
        self.calls, self.status = [], status

    def __call__(self, url, headers, body):
        self.calls.append((url, headers, json.loads(body)))
        return self.status, '{"id":"m_1"}'


MSG = dict(to="owner@shop.example", subject="Weekly", html="<p>hi</p>", text="hi")
ON = {"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"}


@pytest.mark.parametrize("env", [
    {"CS_RESEND_API_KEY": "k", "CS_MAIL_FROM": "r@cs.example"},   # sending switched off
    {"CS_SEND_ENABLED": "1", "CS_MAIL_FROM": "r@cs.example"},     # no key
    {"CS_SEND_ENABLED": "1", "CS_RESEND_API_KEY": "k"},           # no sender
    {**ON, "CS_SEND_ONLY_TO": "me@mine.example"},                 # recipient not on the allow-list
])
def test_refuses_without_every_switch(env):
    http = FakeHTTP()
    with pytest.raises(SendDisabled):
        Mailer(env, http=http).send(**MSG)
    assert http.calls == []


def test_sends_through_resend_api():
    http = FakeHTTP()
    assert Mailer(ON, http=http).send(**MSG) == "m_1"
    url, headers, body = http.calls[0]
    assert url == RESEND_URL == "https://api.resend.com/emails"
    assert headers["Authorization"] == "Bearer k"
    assert body == {"from": "r@cs.example", "to": ["owner@shop.example"], "subject": "Weekly",
                    "html": "<p>hi</p>", "text": "hi"}


def test_allow_list_lets_listed_recipient_through():
    http = FakeHTTP()
    Mailer({**ON, "CS_SEND_ONLY_TO": "Owner@Shop.example, me@mine.example"}, http=http).send(**MSG)
    assert len(http.calls) == 1


def test_api_error_raises():
    with pytest.raises(RuntimeError, match="422"):
        Mailer(ON, http=FakeHTTP(422)).send(**MSG)
