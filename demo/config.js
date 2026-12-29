// Settings for the CompetitorSpy landing page. Edit this file in a fork; no build step needed.
//
// CompetitorSpy has no web backend. The crawler runs on your computer or in GitHub Actions, and
// the only AI step on this page (the Monday brief) calls Claude straight from the visitor's
// browser with the visitor's own API key. So there is no API base URL to set here.
window.COMPETITORSPY_CONFIG = {
  // Where "Star on GitHub" and "Read the setup guide" point.
  repoUrl: "https://github.com/SurathDurgaprasad/competitorspy",
  // Default model for the brief; the same default as the command line (summarize.py).
  model: "claude-opus-5-5",
  // Models offered in the picker. The first entry that equals `model` is preselected.
  models: ["claude-opus-5-5", "claude-opus-5-6", "claude-sonnet-5-6", "claude-haiku-5-5"],
  // The official Anthropic TypeScript SDK as an ES module. Pin a version here if you like,
  // for example "https://esm.sh/@anthropic-ai/sdk@<version>".
  sdkUrl: "https://esm.sh/@anthropic-ai/sdk",
};
