# Real (opt-in) tests — require a Gemini API key and may incur API charges

Run these only with explicit approval. They make real Gemini API calls (paid/quota-limited).

Prereq: `GEMINI_API_KEY` reachable by the MCP server — locally via `~/.config/devin/gemini-vision/api-key` or env var; in cloud via personal secret and/or blueprint key-file step (see README → Secret setup).

Fixture: `tests/fixtures/sample.png` (8×8 red/blue checkerboard). For more meaningful tests, add a richer image (screenshot, diagram, photo) under `tests/fixtures/`.

## Per surface: CLI / Devin Desktop (local)

1. **Plugin discovery** — `devin plugins list` shows `gemini-vision`; `devin plugins info gemini-vision` lists the skill, rule, and MCP server.
2. **MCP startup** — `devin mcp list` / `devin mcp get gemini-vision`; in a session ask "list the tools on the gemini-vision MCP server" → `analyze_image` appears.
3. **Explicit analysis** — ask Devin: "Call analyze_image on tests/fixtures/sample.png". Expected: a detailed OBSERVATIONS/INFERENCES-style description mentioning the checkerboard pattern. Record latency and output.
4. **Devin chooses to call it** — in a fresh session, ask something like "I have a screenshot at /path/to/img.png, what's wrong with this UI?" *without* naming the tool. Pass if Devin calls `analyze_image` on its own (the AGENTS.md rule should trigger it).
5. **Pasted/attached image** — paste an image into the prompt (Ctrl+V) and ask "describe this". Pass if Devin locates the attachment and calls the tool. **Key unknown:** whether a non-vision model is told the attachment's on-disk path. If Devin cannot find the path, that is a documented limitation, not a bug — fallback is the user supplying the path.
6. **Secret config** — with no key file/env var, call the tool → clean "No Gemini API key" error. Store a key in `~/.config/devin/gemini-vision/api-key` → analysis succeeds. Delete the file → error returns (proves no cached credential).

## Per surface: Devin Cloud

Requires the plugin installed from a git remote (personal scope) so it syncs, plus `GEMINI_API_KEY` as a cloud secret.

1. Start a cloud session; confirm plugin + MCP server loaded (ask the agent to list MCP tools).
2. Explicit analysis on an image that exists **on the VM** (e.g. committed to the repo or created in-session).
3. Image on the user's PC → verify the agent uses Local Hands / `devin connect` to copy it to the VM, then analyzes it.
4. Verify `uv` exists on the cloud VM (`which uv`); if not, document the `pip` fallback in `mcp.json`.
5. **Secret config (the open question)** — add `GEMINI_API_KEY` as a Personal cloud secret, start a session, call `analyze_image`:
   - If it works → secrets do reach plugin stdio MCP env; done.
   - If "No Gemini API key" → secrets are NOT injected into MCP server processes. Then apply the blueprint key-file step from the README (configure once per repo environment) and retest.
   - Also verify `which uv` on the VM; if absent, document the `pip` fallback in `mcp.json`.

## Recording results

Fill in the compatibility table in `README.md` with observed results only. Mark anything not run as "Untested".
