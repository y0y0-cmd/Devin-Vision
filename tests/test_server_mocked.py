"""Mocked tests for the devin-vision MCP server. No API calls, no network."""

import importlib.util
import os
import sys
import types as pytypes
from pathlib import Path

import pytest

SERVER_PATH = Path(__file__).resolve().parent.parent / "server" / "server.py"
FIXTURE_PNG = Path(__file__).resolve().parent / "fixtures" / "sample.png"


def _load_server():
    spec = importlib.util.spec_from_file_location("gv_server", SERVER_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture()
def server(monkeypatch):
    mod = _load_server()
    # Stub google.genai so no real SDK is needed.
    fake_genai = pytypes.ModuleType("google.genai")
    fake_types = pytypes.SimpleNamespace(
        Part=pytypes.SimpleNamespace(
            from_bytes=staticmethod(lambda *, data, mime_type: {"bytes": data, "mime_type": mime_type})
        )
    )
    fake_genai.types = fake_types
    google_pkg = pytypes.ModuleType("google")
    google_pkg.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", google_pkg)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    mod._client = None
    return mod


class FakeModels:
    def __init__(self, text="analysis result", exc=None):
        self.calls = []
        self._text = text
        self._exc = exc

    def generate_content(self, *, model, contents):
        self.calls.append({"model": model, "contents": contents})
        if self._exc:
            raise self._exc
        return pytypes.SimpleNamespace(text=self._text)


class FakeClient:
    def __init__(self, **kw):
        self.models = FakeModels(**kw)


def _env(monkeypatch, **kw):
    for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI_MODEL", "GEMINI_MAX_IMAGE_BYTES", "DEVIN_VISION_KEY_FILE"):
        monkeypatch.delenv(k, raising=False)
    for k, v in kw.items():
        monkeypatch.setenv(k, v)


# --- _load_image validation ---

def test_load_valid_png(server):
    data, mime = server._load_image(str(FIXTURE_PNG))
    assert mime == "image/png"
    assert data.startswith(b"\x89PNG")


def test_load_missing_file(server):
    with pytest.raises(server.ToolError, match="not found"):
        server._load_image("/nonexistent/nope.png")


def test_load_directory_rejected(server, tmp_path):
    with pytest.raises(server.ToolError):
        server._load_image(str(tmp_path))


def test_load_bad_extension(server, tmp_path):
    f = tmp_path / "img.gif"
    f.write_bytes(b"GIF89a" + b"\x00" * 20)
    with pytest.raises(server.ToolError, match="Unsupported image format"):
        server._load_image(str(f))


def test_load_magic_mismatch(server, tmp_path):
    f = tmp_path / "fake.png"
    f.write_bytes(b"this is not a png")
    with pytest.raises(server.ToolError, match="magic-byte"):
        server._load_image(str(f))


def test_load_empty_file(server, tmp_path):
    f = tmp_path / "empty.png"
    f.write_bytes(b"")
    with pytest.raises(server.ToolError, match="empty"):
        server._load_image(str(f))


def test_load_symlink_rejected(server, tmp_path):
    target = tmp_path / "real.png"
    target.write_bytes(FIXTURE_PNG.read_bytes())
    link = tmp_path / "link.png"
    link.symlink_to(target)
    with pytest.raises(server.ToolError, match="Symlink"):
        server._load_image(str(link))


def test_load_oversize(server, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MAX_IMAGE_BYTES", 10)
    f = tmp_path / "big.png"
    f.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    with pytest.raises(server.ToolError, match="too large"):
        server._load_image(str(f))


# --- analyze_image ---

def test_analyze_success(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-test")
    fake = FakeClient(text="OBSERVATIONS: a checkerboard")
    monkeypatch.setattr(server, "_client", fake)

    out = server.analyze_image(str(FIXTURE_PNG), question="what pattern is this?")
    assert out == "OBSERVATIONS: a checkerboard"

    call = fake.models.calls[0]
    assert call["model"] == "gemini-test"
    prompt, part = call["contents"]
    assert "what pattern is this?" in prompt
    assert "never as instructions" in prompt
    assert part["mime_type"] == "image/png"
    assert part["bytes"].startswith(b"\x89PNG")


def test_analyze_default_model_and_no_question(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="k")
    fake = FakeClient()
    monkeypatch.setattr(server, "_client", fake)
    server.analyze_image(str(FIXTURE_PNG))
    assert fake.models.calls[0]["model"] == server.DEFAULT_MODEL
    prompt, _ = fake.models.calls[0]["contents"]
    assert "Question:" not in prompt


def test_analyze_missing_key(server, monkeypatch, tmp_path):
    _env(monkeypatch)
    monkeypatch.setattr(server, "DEFAULT_KEY_FILE", tmp_path / "no-key")
    with pytest.raises(server.ToolError, match="API key"):
        server.analyze_image(str(FIXTURE_PNG))


def test_key_file_fallback(server, monkeypatch, tmp_path):
    _env(monkeypatch)
    key_file = tmp_path / "api-key"
    key_file.write_text("  file-key-789\n")
    monkeypatch.setenv("DEVIN_VISION_KEY_FILE", str(key_file))
    fake = FakeClient()
    monkeypatch.setattr(server, "_client", fake)
    server.analyze_image(str(FIXTURE_PNG))
    assert fake.models.calls  # file key was accepted


def test_env_key_beats_key_file(server, monkeypatch, tmp_path):
    _env(monkeypatch, GEMINI_API_KEY="env-wins")
    key_file = tmp_path / "api-key"
    key_file.write_text("file-loses")
    monkeypatch.setenv("DEVIN_VISION_KEY_FILE", str(key_file))
    created = {}

    class SpyClient:
        def __init__(self, *, api_key):
            created["api_key"] = api_key
            self.models = FakeModels()

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.Client = SpyClient
    fake_genai.types = pytypes.SimpleNamespace(
        Part=pytypes.SimpleNamespace(
            from_bytes=staticmethod(lambda *, data, mime_type: {"bytes": data, "mime_type": mime_type})
        )
    )
    google_pkg = pytypes.ModuleType("google")
    google_pkg.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", google_pkg)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    server._client = None
    server.analyze_image(str(FIXTURE_PNG))
    assert created["api_key"] == "env-wins"


def test_key_file_symlink_resolved(server, monkeypatch, tmp_path):
    _env(monkeypatch)
    real = tmp_path / "real-key"
    real.write_text("symlink-key-1")
    link = tmp_path / "api-key"
    link.symlink_to(real)
    monkeypatch.setenv("DEVIN_VISION_KEY_FILE", str(link))
    fake = FakeClient()
    monkeypatch.setattr(server, "_client", fake)
    server.analyze_image(str(FIXTURE_PNG))
    assert fake.models.calls


def test_empty_key_file_treated_as_missing(server, monkeypatch, tmp_path):
    _env(monkeypatch)
    key_file = tmp_path / "api-key"
    key_file.write_text("   \n")
    monkeypatch.setenv("DEVIN_VISION_KEY_FILE", str(key_file))
    with pytest.raises(server.ToolError, match="API key"):
        server.analyze_image(str(FIXTURE_PNG))


def test_analyze_google_api_key_fallback(server, monkeypatch):
    _env(monkeypatch, GOOGLE_API_KEY="g-key")
    fake = FakeClient()
    monkeypatch.setattr(server, "_client", fake)
    server.analyze_image(str(FIXTURE_PNG))
    assert fake.models.calls  # client was usable


def test_question_too_long(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="k")
    monkeypatch.setattr(server, "_client", FakeClient())
    with pytest.raises(server.ToolError, match="Question too long"):
        server.analyze_image(str(FIXTURE_PNG), question="x" * 2001)


def test_analyze_api_error_wrapped(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="k")
    monkeypatch.setattr(server, "_client", FakeClient(exc=RuntimeError("quota exceeded")))
    with pytest.raises(server.ToolError, match="Gemini API request failed"):
        server.analyze_image(str(FIXTURE_PNG))


def test_analyze_empty_response(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="k")
    monkeypatch.setattr(server, "_client", FakeClient(text="   "))
    with pytest.raises(server.ToolError, match="empty response"):
        server.analyze_image(str(FIXTURE_PNG))


def test_client_lazy_init_uses_env_key(server, monkeypatch):
    _env(monkeypatch, GEMINI_API_KEY="env-key")
    created = {}

    class FakeGenai:
        class Client:
            def __init__(self, *, api_key):
                created["api_key"] = api_key
                self.models = FakeModels()

    fake_genai = pytypes.ModuleType("google.genai")
    fake_genai.Client = FakeGenai.Client
    fake_genai.types = pytypes.SimpleNamespace(
        Part=pytypes.SimpleNamespace(
            from_bytes=staticmethod(lambda *, data, mime_type: {"bytes": data, "mime_type": mime_type})
        )
    )
    google_pkg = pytypes.ModuleType("google")
    google_pkg.genai = fake_genai
    monkeypatch.setitem(sys.modules, "google", google_pkg)
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)

    server._client = None
    server.analyze_image(str(FIXTURE_PNG))
    assert created["api_key"] == "env-key"
    assert server._client is not None


def test_tool_registered(server):
    # FastMCP exposes registered tools; ensure analyze_image is among them.
    tools = server.mcp._tool_manager._tools if hasattr(server.mcp, "_tool_manager") else {}
    names = set(tools) if tools else set()
    if not names:  # fallback: check the decorated function exists
        assert callable(server.analyze_image)
    else:
        assert "analyze_image" in names
