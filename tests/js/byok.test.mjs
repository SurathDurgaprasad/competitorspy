// Tests for demo/byok.js with a tiny fake DOM. No packages needed: node --test tests/js
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const SOURCE = readFileSync(join(ROOT, "demo", "byok.js"), "utf8");
const FAKE_KEY = "sk-ant-test-not-a-real-key-0000";

class Storage {
  constructor() { this.m = new Map(); }
  getItem(k) { return this.m.has(k) ? this.m.get(k) : null; }
  setItem(k, v) { this.m.set(k, String(v)); }
  removeItem(k) { this.m.delete(k); }
}

class El {
  constructor(id) {
    this.id = id; this.textContent = ""; this.value = ""; this.hidden = false; this.checked = false;
    this.disabled = false; this.children = []; this.attrs = {}; this.dataset = {}; this.handlers = {};
    this.className = ""; this.href = ""; this.options = [];
    const cls = new Set();
    this.classList = { toggle: (c, on) => (on ? cls.add(c) : cls.delete(c)), contains: (c) => cls.has(c) };
  }
  set innerHTML(v) { if (v === "") { this.children = []; this.options = []; } else throw new Error("innerHTML with content"); }
  addEventListener(t, f) { this.handlers[t] = f; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  removeAttribute(k) { delete this.attrs[k]; }
  getAttribute(k) { return this.attrs[k]; }
  focus() { globalThis.__focused = this.id; }
  append(...els) { this.children.push(...els); }
  add(opt) { this.options.push(opt); if (opt.selected) this.value = opt.value; }
  remove() { this.parent && (this.parent.children = this.parent.children.filter((c) => c !== this)); }
  querySelectorAll(sel) { return sel === "p" ? this.children.filter((c) => c.tag === "p") : []; }
  querySelector(sel) {
    const m = sel.match(/data-i="(\d+)"/);
    return this.children.find((c) => c.dataset.i == m[1]);
  }
  get texts() { return this.children.filter((c) => c.tag === "p").map((c) => c.textContent); }
}

function makeDom(brief) {
  const ids = ["apiKey", "keyErr", "remember", "keyState", "keyForm", "forget", "model", "starLink",
    "guideLink", "briefs", "briefMsg", "briefSrc", "write", "reportFile", "briefData"];
  const els = Object.fromEntries(ids.map((id) => [id, new El(id)]));
  els.briefData.textContent = JSON.stringify(brief);
  const origAppend = El.prototype.append;
  return {
    els,
    document: {
      getElementById: (id) => els[id],
      createElement: (tag) => {
        const e = new El(""); e.tag = tag;
        e.append = function (...kids) { for (const k of kids) k.parent = this; origAppend.apply(this, kids); };
        return e;
      },
    },
  };
}

const BRIEF = {
  week: "2026-W52", previous_week: "2026-W51",
  competitors: [
    { name: "Bramblecloud", score: 100, level: "high", summary: "Template text for Bramblecloud.",
      changes: [{ label: "Pricing change", title: "Starter: $9 → $12", old: "$9", new: "$12", detail: "+33.3%", score: 83, page_url: "http://127.0.0.1:8101/pricing.html" }] },
    { name: "Ferntide Labs", score: 0, level: "none", summary: "No meaningful changes detected.", changes: [] },
  ],
};

let n = 0;
async function load({ sdk, local, session } = {}) {
  const { els, document } = makeDom(BRIEF);
  globalThis.document = document;
  globalThis.Option = class { constructor(t, v, d, s) { this.text = t; this.value = v; this.selected = s; } };
  globalThis.sessionStorage = session || new Storage();
  globalThis.localStorage = local || new Storage();
  const logs = [];
  for (const k of ["log", "info", "warn", "error", "debug"]) console[k] = (...a) => logs.push(a.join(" "));
  globalThis.window = globalThis;
  window.COMPETITORSPY_CONFIG = { sdkUrl: sdk || "data:text/javascript,throw new Error('offline')" };
  const url = "data:text/javascript;base64," + Buffer.from(SOURCE + `\n//${n++}`).toString("base64");
  await import(url);
  return { els, logs };
}

function fakeSdk(behaviour) {
  // a stand-in for @anthropic-ai/sdk that records what it was given
  return "data:text/javascript," + encodeURIComponent(`
    export default class Anthropic {
      constructor(opts) { globalThis.__sdk = { opts, calls: [] }; this.messages = { create: async (req) => {
        globalThis.__sdk.calls.push(req);
        ${behaviour}
      } }; }
    }`);
}

const submit = (els) => els.keyForm.handlers.submit({ preventDefault() {} });

test("starts in template mode with the template summaries and no prefilled key", async () => {
  const { els } = await load();
  assert.equal(els.keyState.textContent, "Template mode: add your Claude key for AI-written results");
  assert.equal(els.apiKey.value, "");
  assert.equal(els.remember.checked, false);
  assert.deepEqual(els.briefs.children[0].texts, ["Template text for Bramblecloud.", "Template summary"]);
  assert.equal(els.model.value, "claude-opus-5-5");
});

test("save keeps the key in sessionStorage by default and clears the field", async () => {
  const session = new Storage(), local = new Storage();
  const { els, logs } = await load({ session, local });
  els.apiKey.value = FAKE_KEY;
  submit(els);
  assert.equal(session.getItem("competitorspy.claudeKey"), FAKE_KEY);
  assert.equal(local.getItem("competitorspy.claudeKey"), null);
  assert.equal(els.apiKey.value, "");
  assert.match(els.keyState.textContent, /^Using your key/);
  assert.deepEqual(logs, []);
});

test("remember on this device uses localStorage, remove forgets everywhere", async () => {
  const session = new Storage(), local = new Storage();
  const { els } = await load({ session, local });
  els.apiKey.value = FAKE_KEY;
  els.remember.checked = true;
  submit(els);
  assert.equal(local.getItem("competitorspy.claudeKey"), FAKE_KEY);
  assert.equal(session.getItem("competitorspy.claudeKey"), null);
  els.forget.handlers.click();
  assert.equal(local.getItem("competitorspy.claudeKey"), null);
  assert.equal(session.getItem("competitorspy.claudeKey"), null);
  assert.equal(els.keyState.textContent, "Template mode: add your Claude key for AI-written results");
});

test("an empty or malformed key is refused at the field", async () => {
  const session = new Storage();
  const { els } = await load({ session });
  els.apiKey.value = "   ";
  submit(els);
  assert.equal(els.keyErr.hidden, false);
  assert.equal(els.apiKey.attrs["aria-invalid"], "true");
  els.apiKey.value = "hello";
  submit(els);
  assert.match(els.keyErr.textContent, /start with sk-ant-/);
  assert.equal(session.getItem("competitorspy.claudeKey"), null);
});

test("without a key, writing the brief stays in template mode and calls nothing", async () => {
  const { els } = await load({ sdk: fakeSdk("throw new Error('must not be called')") });
  globalThis.__sdk = undefined;
  await els.write.handlers.click();
  assert.equal(globalThis.__sdk, undefined);
  assert.match(els.keyErr.textContent, /Add your Claude API key first/);
  assert.equal(globalThis.__focused, "apiKey");
});

test("with a key, the SDK gets the visitor's key, only the change list, and the text is shown", async () => {
  const session = new Storage();
  session.setItem("competitorspy.claudeKey", FAKE_KEY);
  const { els, logs } = await load({ session,
    sdk: fakeSdk(`return { stop_reason: "end_turn", content: [{ type: "text", text: "Bramblecloud raised Starter to $12." }] };`) });
  await els.write.handlers.click();
  const sdk = globalThis.__sdk;
  assert.equal(sdk.opts.apiKey, FAKE_KEY);
  assert.equal(sdk.opts.dangerouslyAllowBrowser, true);
  assert.equal(sdk.calls.length, 1); // Ferntide has no changes: no call
  assert.equal(sdk.calls[0].model, "claude-opus-5-5");
  assert.match(sdk.calls[0].messages[0].content, /Starter: \$9 → \$12/);
  assert.doesNotMatch(JSON.stringify(sdk.calls), /sk-ant-/);
  assert.deepEqual(els.briefs.children[0].texts, ["Bramblecloud raised Starter to $12.", "Written by Claude (claude-opus-5-5)"]);
  assert.equal(els.write.disabled, false);
  assert.deepEqual(logs, []);
});

test("an API error falls back to the template and never shows the key", async () => {
  const session = new Storage();
  session.setItem("competitorspy.claudeKey", FAKE_KEY);
  const { els, logs } = await load({ session, sdk: fakeSdk(`throw new Error("bad request for ${FAKE_KEY}");`) });
  await els.write.handlers.click();
  const li = els.briefs.children[0];
  assert.equal(li.texts[0], "Template text for Bramblecloud.");
  assert.match(li.texts[1], /could not write this one/);
  const shown = JSON.stringify([li.texts, els.briefMsg.textContent, els.keyState.textContent]);
  assert.doesNotMatch(shown, /sk-ant-test/);
  assert.deepEqual(logs, []);
});

test("a rejected key (401) stops and says so", async () => {
  const session = new Storage();
  session.setItem("competitorspy.claudeKey", FAKE_KEY);
  const { els } = await load({ session, sdk: fakeSdk(`const e = new Error("unauthorized"); e.status = 401; throw e;`) });
  await els.write.handlers.click();
  assert.match(els.briefMsg.textContent, /did not accept this key/);
  assert.equal(els.write.disabled, false);
});
