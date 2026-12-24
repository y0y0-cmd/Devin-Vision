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

The API key is **never** stored in the plugin, its synced files, the repo, or logs. The server resolves it in this order:

1. `GEMINI_API_KEY` environment variable
2. `GOOGLE_API_KEY` environment variable
3. Key file: `$GEMINI_VISION_KEY_FILE`, else `~/.config/devin/gemini-vision/api-key`

### Devin CLI / Devin Desktop — configure once per device

Recommended: store the key in the key file, once per machine:

```bash
mkdir -p ~/.config/devin/gemini-vision
printf '%s' "YOUR_GEMINI_KEY" > ~/.config/devin/gemini-vision/api-key
chmod 600 ~/.config/devin/gemini-vision/api-key
```

No shell profile edit and no re-entry per session — every session on that machine finds the file. To rotate or delete the key, edit or remove that file.

Alternative: `export GEMINI_API_KEY=...` in your shell profile (takes precedence over the file).

> Verified locally: plugin `env` interpolation supports `${env:VAR}`, `${file:/abs/path}`, and `${NAME:-default}`, but **not** nested forms like `${file:${env:HOME}/...}` — which is why the key-file path lives in the server code (portable via `Path.home()`) rather than in the synced `mcp.json`.

### Devin Cloud

Cloud sessions run the MCP server on a fresh session VM, so the local key file does not exist there. Options, in order of preference:

1. **Personal secret + repo blueprint (configure once, works every session).** Add `GEMINI_API_KEY` as a *Personal* secret at [app.devin.ai/secrets](https://app.devin.ai/secrets). Then in the repository's blueprint (**Settings → Environment → Blueprints → Secrets/Setup**), add a setup step that materializes the key file inside the snapshot:

   ```bash
   mkdir -p "$HOME/.config/devin/gemini-vision"
   printf '%s' "$GEMINI_API_KEY" > "$HOME/.config/devin/gemini-vision/api-key"
   chmod 600 "$HOME/.config/devin/gemini-vision/api-key"
   ```

   Blueprint steps receive secrets as env vars at build time, so the file exists in every session VM for that repo. *(Requires the session to use that repo's environment; untested — see compatibility table.)*

2. **Personal secret only.** Add `GEMINI_API_KEY` as a Personal cloud secret. Devin binds secrets to commands that need them, but it is **unverified** whether a plugin's stdio MCP server process receives session secrets — the secrets docs state secrets are "not exported into every shell". If a real cloud test shows the server does not see it, use option 1 or 3.

3. **Per-session fallback.** When Devin asks for credentials mid-session, provide the key as a session secret — works for that session only.

**There is no single credential entry that covers local + cloud automatically.** Plugin MCP "Connect" credentials (`${NAME}` placeholders) apply to HTTP servers' `url`/`headers` only; stdio servers take none of those fields (per the plugin MCP docs). Local devices each need the key file (or env var) once; cloud needs a cloud secret plus one of the paths above.

### Missing or invalid key behavior

- **No key anywhere** → the tool returns: `No Gemini API key configured. Set GEMINI_API_KEY ... or store the key in ~/.config/devin/gemini-vision/api-key`. The server still starts; only the tool call fails.
- **Invalid/revoked key** → the tool returns `Gemini API request failed: <ExceptionType>: <message>` (the key is never included in the error).
- **Empty or whitespace-only key file** → treated as missing.
- To rotate: overwrite the key file or env var. To revoke: delete the file / unset the var / delete the cloud secret.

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
| Secret config (`GEMINI_API_KEY`) | ✅ Key file fallback implemented + unit-tested; real key untested | ⚠️ Personal secret documented; injection into stdio MCP env unverified — blueprint key-file path proposed, needs one cloud test |
| `uv` availability on session machine | ✅ Present locally | ❓ Unknown on cloud VM — `pip` fallback documented |

Workable fallbacks: image on another machine → `devin connect`/Local Hands copy (cloud) or user-supplied path; no `uv` → `pip install mcp "google-genai" && python3 server/server.py` as the `command`/`args` in `mcp.json`.
