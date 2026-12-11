import io
from types import SimpleNamespace
from unittest.mock import Mock

import httpx2 as httpx
import openai
import pytest
from PIL import Image, PngImagePlugin

from hwfont.ocr import astra
from hwfont.ocr.astra import Astra, Budget, Cache, OcrHalt


def _png(meta=None, width=70):
    data = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    if meta:
        info.add_text("Comment", meta)
    im = Image.new("RGB", (200, 80), "white")
    im.paste((0, 0, 0), (50, 30, 50 + width, 40))
    im.save(data, format="PNG", pnginfo=info)
    return data.getvalue()


def _err(cls, status, code=None, message="boom"):
    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    resp = httpx.Response(status, request=req)
    body = {"error": {"message": message, "code": code, "type": code}}
    return cls(message, response=resp, body=body)


def _astra(tmp_path, client):
    return Astra(client=client, cache=Cache(tmp_path / "c.jsonl"),
                 budget=Budget(tmp_path / "b.json", limit=50), workers=2, sleep=lambda s: None)


def test_request_is_zero_shot_and_strips_metadata(tmp_path):
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="completed", output_text=" کتاب ")
    a = _astra(tmp_path, client)
    assert a.transcribe(_png("PNG_METADATA_SENTINEL")) == "کتاب"
    kw = client.responses.create.call_args.kwargs
    assert kw["model"] == "gpt-6.2-astra"
    assert kw["instructions"] == "Transcribe the Persian handwriting. Return only the text."
    assert kw["store"] is False
    (msg,) = kw["input"]
    (part,) = msg["content"]
    assert part["type"] == "input_image" and part["detail"] == "high"
    assert "PNG_METADATA_SENTINEL" not in str(kw)
    import base64
    raw = base64.b64decode(part["image_url"].split(",", 1)[1])
    assert b"PNG_METADATA_SENTINEL" not in raw


def test_cache_avoids_second_request(tmp_path):
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="completed", output_text="الف")
    a = _astra(tmp_path, client)
    a.transcribe(_png())
    a.transcribe(_png())
    assert client.responses.create.call_count == 1
    assert Cache(tmp_path / "c.jsonl").data  # persisted


@pytest.mark.parametrize("make", [
    lambda: _err(openai.AuthenticationError, 401, "invalid_api_key"),
    lambda: _err(openai.PermissionDeniedError, 403, None),
    lambda: _err(openai.RateLimitError, 429, "insufficient_quota", "You exceeded your current quota"),
    lambda: _err(openai.APIStatusError, 402, "billing_hard_limit_reached"),
])
def test_auth_and_billing_errors_halt_without_retry(tmp_path, make):
    client = Mock()
    client.responses.create.side_effect = make()
    a = _astra(tmp_path, client)
    with pytest.raises(OcrHalt):
        a.transcribe(_png())
    assert client.responses.create.call_count == 1
    with pytest.raises(OcrHalt):  # stays halted
        a.transcribe(_png(width=30))
    assert client.responses.create.call_count == 1


def test_transient_rate_limit_is_retried(tmp_path):
    client = Mock()
    client.responses.create.side_effect = [
        _err(openai.RateLimitError, 429, "rate_limit_exceeded", "Rate limit reached"),
        SimpleNamespace(status="completed", output_text="ب")]
    assert _astra(tmp_path, client).transcribe(_png()) == "ب"
    assert client.responses.create.call_count == 2


def test_persistent_transient_errors_halt(tmp_path):
    client = Mock()
    client.responses.create.side_effect = _err(openai.InternalServerError, 500)
    with pytest.raises(OcrHalt):
        _astra(tmp_path, client).transcribe(_png())
    assert client.responses.create.call_count == astra.MAX_ATTEMPTS


def test_budget_halts(tmp_path):
    client = Mock()
    client.responses.create.return_value = SimpleNamespace(status="completed", output_text="ب")
    a = Astra(client=client, cache=Cache(tmp_path / "c.jsonl"), budget=Budget(tmp_path / "b.json", limit=1))
    a.transcribe(_png())
    with pytest.raises(OcrHalt):
        a.transcribe(_png(width=30))
