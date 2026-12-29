from types import SimpleNamespace

from competitorspy.summarize import (AnthropicSummarizer, DeterministicSummarizer, DEFAULT_MODEL,
                                     get_summarizer)

CHANGES = [
    {"kind": "pricing_change", "label": "Pricing change", "title": "Starter: $9 → $12", "detail": "+33.3% (USD)",
     "score": 83, "page_url": "http://localhost/pricing.html"},
    {"kind": "new_job", "label": "New job posting", "title": "New job posting: SRE", "detail": "", "score": 25,
     "page_url": "http://localhost/careers.html"},
]


class FakeMessages:
    def __init__(self, response=None, exc=None):
        self.response, self.exc, self.calls = response, exc, []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        return self.response


def fake_client(response=None, exc=None):
    msgs = FakeMessages(response, exc)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def ok_response(text):
    return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)])


def test_deterministic_summary_mentions_counts_and_top_changes():
    s = DeterministicSummarizer().summarize("Bramblecloud", CHANGES, "2026-W52")
    assert "2 changes" in s
    assert "Starter: $9 → $12" in s
    assert "Starter: $9 → $12, +33.3% (USD)" in s
    assert "((" not in s and "))" not in s


def test_deterministic_summary_no_changes():
    s = DeterministicSummarizer().summarize("Ferntide", [], "2026-W52")
    assert "No meaningful changes" in s


def test_deterministic_is_stable():
    d = DeterministicSummarizer()
    assert d.summarize("A", CHANGES, "w") == d.summarize("A", CHANGES, "w")


def test_anthropic_summarizer_uses_client_and_returns_text():
    client, msgs = fake_client(ok_response("Bramblecloud raised Starter pricing."))
    s = AnthropicSummarizer(client=client)
    out = s.summarize("Bramblecloud", CHANGES, "2026-W52")
    assert out == "Bramblecloud raised Starter pricing."
    call = msgs.calls[0]
    assert call["model"] == DEFAULT_MODEL == "claude-opus-5-5"
    prompt = call["messages"][0]["content"]
    assert "Starter: $9 → $12" in prompt
    assert s.source == "llm"


def test_anthropic_refusal_falls_back_to_deterministic():
    client, _ = fake_client(SimpleNamespace(stop_reason="refusal", content=[]))
    s = AnthropicSummarizer(client=client)
    out = s.summarize("Bramblecloud", CHANGES, "2026-W52")
    assert out == DeterministicSummarizer().summarize("Bramblecloud", CHANGES, "2026-W52")
    assert s.source.startswith("deterministic")


def test_anthropic_error_falls_back_to_deterministic():
    client, _ = fake_client(exc=RuntimeError("boom"))
    s = AnthropicSummarizer(client=client)
    out = s.summarize("Bramblecloud", CHANGES, "2026-W52")
    assert "Starter: $9 → $12" in out
    assert "boom" in s.source


def test_no_changes_skips_llm_call():
    client, msgs = fake_client(ok_response("x"))
    AnthropicSummarizer(client=client).summarize("A", [], "w")
    assert msgs.calls == []


def test_get_summarizer_defaults_to_deterministic():
    assert isinstance(get_summarizer(False, env={"ANTHROPIC_API_KEY": "k"}), DeterministicSummarizer)
    assert isinstance(get_summarizer(True, env={}), DeterministicSummarizer)


def test_get_summarizer_llm_when_requested_and_key_present():
    made = []

    def factory():
        made.append(1)
        return fake_client(ok_response("x"))[0]

    s = get_summarizer(True, env={"ANTHROPIC_API_KEY": "placeholder"}, client_factory=factory)
    assert isinstance(s, AnthropicSummarizer) and made == [1]


def test_model_override_from_env():
    s = get_summarizer(True, env={"ANTHROPIC_API_KEY": "p", "COMPETITORSPY_LLM_MODEL": "claude-haiku-5-5"},
                       client_factory=lambda: fake_client(ok_response("x"))[0])
    assert s.model == "claude-haiku-5-5"


def test_error_text_in_the_report_never_carries_the_key(monkeypatch):
    fake_key = "sk-ant-test-not-a-real-key-0000"
    monkeypatch.setenv("ANTHROPIC_API_KEY", fake_key)
    client, _ = fake_client(exc=RuntimeError(f"rejected {fake_key} and sk-ant-other-key-1111"))
    s = AnthropicSummarizer(client=client)
    s.summarize("Bramblecloud", CHANGES, "2026-W52")
    assert "sk-ant-" not in s.source and "[key]" in s.source
