---
name: analyze-image
description: Analyze an image with Gemini vision when you cannot see images yourself. Use when the user provides an image path or attachment, pastes an image, or asks you to describe, read, or analyze visual content.
---

Analyze the image at the given path using the `analyze_image` MCP tool.

1. Resolve the image argument the user gave (path or `[Image #N]` attachment reference). If no path was given, ask the user for one.
2. If the path is not readable in your current environment (e.g. you are in a cloud session and the file is on the user's machine), make it accessible first — use `devin connect` / Local Hands to copy it to the session machine, or ask the user for an accessible path.
3. Call `mcp__gemini-vision__analyze_image` with the path and, if the user asked a specific question, pass it as `question`.
4. Present the analysis to the user, noting it was produced by Gemini and that uncertain details were flagged by the tool.

Notes:
- The image is sent to Google's Gemini API; quota or charges may apply.
- If the tool reports a missing API key, tell the user to configure it once per device via `~/.config/devin/gemini-vision/api-key` (or `GEMINI_API_KEY` env var; see the plugin README for per-surface setup including cloud).
- If the tool reports the file is unreadable or too large, relay the error and ask for a different file.
