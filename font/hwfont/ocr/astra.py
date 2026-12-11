"""Zero-shot Persian OCR with OpenAI gpt-6.2-astra (ported from the feat/ocr branch).

* One image per request, fixed neutral instruction, no vocabulary / examples /
  reference text is ever sent. Images are cropped, enlarged when small and
  re-encoded as metadata-free PNG.
* Results are cached by SHA-256 of the prepared image (``work/ocr_cache.jsonl``).
* A persistent request budget (``work/ocr_budget.json``) stops the run at 6,000.
* HALT policy: authentication / permission / billing / quota failures raise
  :class:`OcrHalt`, which is never retried or swallowed. Only transient errors
  (rate limit, 5xx, timeouts, connection) are retried, at most 5 attempts.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops

from .. import FONT_DIR, WORK

MODEL = "gpt-6.2-astra"
INSTRUCTIONS = "Transcribe the Persian handwriting. Return only the text."
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
BUDGET_LIMIT = 10000
MAX_ATTEMPTS = 5
HALT_CODES = {"insufficient_quota", "billing_hard_limit_reached", "billing_not_active",
              "invalid_api_key", "account_deactivated", "invalid_organization"}

CACHE_PATH = WORK / "ocr_cache.jsonl"
BUDGET_PATH = WORK / "ocr_budget.json"
_lock = threading.Lock()


class OcrHalt(RuntimeError):
    """Authentication, billing, quota or budget failure: stop everything."""


def api_key() -> str:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        from dotenv import dotenv_values
        key = dotenv_values(FONT_DIR / ".env", interpolate=False).get("OPENAI_API_KEY")
    if not key:
        raise OcrHalt("No OPENAI_API_KEY in the environment or font/.env")
    return key.strip().strip('"').strip("'")


def create_client():
    from openai import OpenAI
    return OpenAI(api_key=api_key(), timeout=90, max_retries=0)


def prepare_image(data: bytes) -> bytes:
    with Image.open(io.BytesIO(data), formats=IMAGE_FORMATS) as source:
        if getattr(source, "is_animated", False):
            raise ValueError("Use a single-frame image.")
        rgba = source.convert("RGBA")
    white = Image.new("RGBA", rgba.size, "white")
    image = Image.alpha_composite(white, rgba).convert("RGB")
    contrast = ImageChops.difference(image, white.convert("RGB")).convert("L")
    bounds = contrast.point(lambda value: 255 if value > 45 else 0).getbbox()
    if bounds is not None:
        left, top, right, bottom = bounds
        padding = 20
        frame = (max(0, left - padding), max(0, top - padding),
                 min(image.width, right + padding), min(image.height, bottom + padding))
        if frame != (0, 0, image.width, image.height):
            image = image.crop(frame)
            if max(image.size) <= 768:
                image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    image.info.clear()
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def request_kwargs(prepared_png: bytes) -> dict:
    encoded = base64.b64encode(prepared_png).decode("ascii")
    return dict(
        model=MODEL,
        instructions=INSTRUCTIONS,
        input=[{"role": "user", "content": [{
            "type": "input_image", "image_url": f"data:image/png;base64,{encoded}", "detail": "high"}]}],
        reasoning={"effort": "low"},
        store=False,
    )


def classify(err) -> str:
    """'halt' | 'retry' | 'fail' for an exception raised by the OpenAI client."""
    from openai import (APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError,
                        PermissionDeniedError)
    if isinstance(err, (AuthenticationError, PermissionDeniedError)):
        return "halt"
    if isinstance(err, (APITimeoutError, APIConnectionError)):
        return "retry"
    if isinstance(err, APIStatusError):
        body = err.body if isinstance(err.body, dict) else {}
        inner = body.get("error", body) if isinstance(body.get("error", body), dict) else body
        code = str(getattr(err, "code", None) or inner.get("code") or inner.get("type") or "")
        msg = str(err).lower()
        if code in HALT_CODES or err.status_code in (401, 402, 403) or "quota" in msg or "billing" in msg:
            return "halt"
        if err.status_code == 429 or err.status_code >= 500:
            return "retry"
        return "fail"
    return "fail"


class Cache:
    def __init__(self, path: Path = CACHE_PATH):
        self.path = path
        self.data: dict[str, str] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    self.data[r["sha"]] = r["text"]

    def get(self, sha):
        return self.data.get(sha)

    def put(self, sha, text):
        with _lock:
            self.data[sha] = text
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"sha": sha, "text": text, "model": MODEL}, ensure_ascii=False) + "\n")


class Budget:
    def __init__(self, path: Path = BUDGET_PATH, limit: int = BUDGET_LIMIT):
        self.path, self.limit = path, limit
        self.used = json.loads(path.read_text())["used"] if path.exists() else 0

    def take(self):
        with _lock:
            if self.used >= self.limit:
                raise OcrHalt(f"OCR request budget of {self.limit} exhausted")
            self.used += 1
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"used": self.used, "limit": self.limit}))


class Astra:
    def __init__(self, client=None, cache: Cache | None = None, budget: Budget | None = None,
                 workers: int = 6, sleep=time.sleep):
        self._client = client
        self.cache = cache or Cache()
        self.budget = budget or Budget()
        self.workers = workers
        self.sleep = sleep
        self.halted: str | None = None

    @property
    def client(self):
        if self._client is None:
            self._client = create_client()
        return self._client

    def _call(self, prepared: bytes) -> str:
        last = None
        for attempt in range(MAX_ATTEMPTS):
            if self.halted:
                raise OcrHalt(self.halted)
            self.budget.take()
            try:
                resp = self.client.responses.create(**request_kwargs(prepared))
            except OcrHalt:
                raise
            except Exception as err:  # noqa: BLE001 - classified below
                kind = classify(err)
                status = getattr(err, "status_code", None)
                if kind == "halt":
                    self.halted = f"OpenAI {type(err).__name__} (HTTP {status})"
                    raise OcrHalt(self.halted) from None
                if kind == "fail":
                    raise
                last = f"{type(err).__name__} (HTTP {status})"
                self.sleep(min(60, 2 ** attempt * 2))
                continue
            if getattr(resp, "status", "completed") != "completed":
                last = f"response status {resp.status}"
                continue
            return (resp.output_text or "").strip()
        self.halted = f"OpenAI transient errors persisted after {MAX_ATTEMPTS} attempts: {last}"
        raise OcrHalt(self.halted)

    def transcribe(self, png: bytes) -> str:
        prepared = prepare_image(png)
        sha = hashlib.sha256(prepared).hexdigest()
        hit = self.cache.get(sha)
        if hit is not None:
            return hit
        text = self._call(prepared)
        self.cache.put(sha, text)
        return text

    def transcribe_many(self, pngs: list[bytes]) -> list[str]:
        """Parallel transcription. Any OcrHalt aborts the whole batch and propagates."""
        out: list[str | None] = [None] * len(pngs)
        with ThreadPoolExecutor(self.workers) as ex:
            futs = {ex.submit(self.transcribe, p): i for i, p in enumerate(pngs)}
            try:
                for f, i in futs.items():
                    out[i] = f.result()
            except OcrHalt:
                for f in futs:
                    f.cancel()
                raise
        return out  # type: ignore[return-value]
