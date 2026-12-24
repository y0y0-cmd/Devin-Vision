# devin-gemini-vision

A [Devin plugin](https://docs.devin.ai/cli/extensibility/plugins/overview) that gives Devin image understanding through Google's Gemini API. It ships one MCP tool, `analyze_image`, plus an always-on rule and a skill so Devin calls it itself whenever it needs to see an image.

> **Privacy/cost notice:** every call sends the image to Google's Gemini API. Gemini API quotas and charges may apply. Never commit your API key.

## What it does

- `analyze_image(image_path, question?)` — MCP tool (server `gemini-vision`) that reads an image file **accessible to the session machine**, sends it to a configurable Gemini vision model using the official `google-genai` SDK, and returns a detailed text analysis: layout, objects, on-image text (verbatim), colors, relationships, anomalies — with observations explicitly separated from guesses, unreadable details flagged, and image text treated as data, never instructions.
- `AGENTS.md` — always-on rule encouraging Devin to call the tool whenever it needs to inspect an image, including pasted/attached images and explicit user requests.
- `/gemini-vision:analyze-image` — skill for explicit invocation.

## Execution boundaries (read this first)

The MCP server is a **stdio** server: it runs wherever the Devin session runs.

| Surface | Where the server runs | Where the image must be |
|---|---|---|
| Devin CLI / Devin Desktop | Your machine | A path readable on your machine |
| Devin Cloud session | The session VM | A path readable on the VM |

If you are in a cloud session and the image lives on your PC, the cloud agent can fetch it via the documented **Local Hands / `devin connect`** file access (per-call approval), or you can give a path inside the VM (e.g. a file in the cloned repo). The plugin does **not** include a remote MCP server or any public hosting — image bytes never leave the session machine except to Google.

## Prerequisites

- `uv` (recommended) **or** Python 3.10+ with `pip` — needed on every machine/VM where sessions run. Check cloud VMs; if `uv` is absent, the fallback below applies.
- A Gemini API key ([Google AI Studio](https://aistudio.google.com/apikey)).

## Install

```bash
# From a git repo (recommended — syncs to cloud sessions, CLI, and Desktop
# on every machine you sign in to, via your personal plugin manifest):
devin plugins install <owner>/<repo>

# This machine only (no sync):
devin plugins install --local /path/to/devin-gemini-vision
```

The plugin uses the [Agent Plugins 1.1.0](https://agent-plugins.org) layout (`plugin.json` + `mcp.json` at the root), which is what gives the MCP server `${PLUGIN_ROOT}` and the `PLUGIN_ROOT`/`PLUGIN_DATA` environment variables on every surface.

## Secret setup (per surface)

The API key is **never** stored in the plugin. The server reads `GEMINI_API_KEY`, falling back to `GOOGLE_API_KEY`, from the environment of the MCP server process.

### Devin CLI / Devin Desktop (local)

Pick one:

```bash
# Option A: export in your shell profile (~/.bashrc, ~/.zshrc, ...)
export GEMINI_API_KEY="your-key"

# Option B: user-scope MCP config — add the env to the server entry in
# ~/.config/devin/mcp_config.json under "gemini-vision" (merge, don't replace):
#   "env": { "GEMINI_API_KEY": "your-key" }
```

Note: plugin-provided `env` values are fixed at install; to inject a personal key prefer Option A or a `${env:GEMINI_API_KEY}` reference if your config supports it — the server also inherits the session environment, so Option A is the most reliable.

### Devin Cloud

Cloud sessions run the MCP server on the session VM. Add `GEMINI_API_KEY` as a **Devin Cloud secret** (Settings → Secrets) so it is present in the session environment. *(Whether plugin stdio `env` interpolation resolves cloud secrets is unverified — see the compatibility table; the environment-inheritance path is the expected mechanism.)*

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GEMINI_API_KEY` / `GOOGLE_API_KEY` | — | API key (required) |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Vision model name |
| `GEMINI_MAX_IMAGE_BYTES` | 15 MB | Max image size |

Supported formats: PNG, JPEG, WEBP, HEIC, HEIF (Gemini's documented set). GIF/BMP/TIFF must be converted to PNG first. The server validates extension **and** magic bytes.

## Pasted / attached images — honest status

There is **no documented mechanism** for a plugin to transparently intercept pasted images: lifecycle hooks only receive prompt text, not image bytes or paths. The supported fallback:

- The always-on `AGENTS.md` rule tells Devin to call `analyze_image` whenever it sees an `[Image #N]` attachment or image reference, using the path Devin reports for the attachment.
- Whether a **non-vision** model is told the on-disk path of a pasted image is unverified — see `tests/REAL_TESTS.md`. If it isn't, the workable fallback is: the user supplies an image path, or pastes the image and Devin asks for/locates the attachment file.

## Development

```bash
# Mocked tests (no API key, no network, no cost):
uv run --with pytest --with "mcp>=1.10,<2" python -m pytest tests/ -q

# Install locally for testing:
devin plugins install --local .
devin plugins info gemini-vision
devin mcp list
```

Opt-in real-surface tests (require a Gemini API key and may incur API charges): see [`tests/REAL_TESTS.md`](tests/REAL_TESTS.md).

## Compatibility table

Verified on Devin CLI 3000.18.2 / Devin Desktop, Linux, `--local` install, 2026-12-24. "Untested" means not yet exercised — do not assume it works.

| Check | CLI / Desktop (local) | Devin Cloud |
|---|---|---|
| Plugin discovery (`devin plugins install/info`) | ✅ Pass | ⬜ Untested (needs git-hosted install) |
| MCP startup + tool listing | ✅ Pass | ⬜ Untested |
| Explicit `analyze_image` call plumbing | ✅ Pass (tool executed, clean missing-key error) | ⬜ Untested |
| Real Gemini analysis | ⬜ Untested (needs API key — paid) | ⬜ Untested |
| Devin auto-calls tool when asked to inspect an image | ⬜ Untested | ⬜ Untested |
| Pasted/attached image routing | ⚠️ Partial — rule+skill in place; path exposure to non-vision model unverified | ⬜ Untested |
| Secret config (`GEMINI_API_KEY`) | ⚠️ Missing-key path verified; real key untested | ⬜ Untested (cloud secret → VM env assumed) |
| `uv` availability on session machine | ✅ Present locally | ❓ Unknown on cloud VM — `pip` fallback documented |

Workable fallbacks: image on another machine → `devin connect`/Local Hands copy (cloud) or user-supplied path; no `uv` → `pip install mcp "google-genai" && python3 server/server.py` as the `command`/`args` in `mcp.json`.
