"""Neural OCR engines (CPU). Registered into ``engines.ENGINES`` on import."""

from __future__ import annotations

import importlib.util
import json
import re

import torch
from huggingface_hub import snapshot_download
from PIL import Image

from .engines import ENGINES, Engine, crop_ink

torch.set_num_threads(max(1, torch.get_num_threads()))


class PersianOCR(Engine):
    """WeightedAI/Persian_OCR: CNN + Transformer + CTC, no language model."""

    name = "persian_ocr"
    repo = "WeightedAI/Persian_OCR"

    def __init__(self, height=64, max_width=1600, batch=16):
        path = snapshot_download(self.repo)
        spec = importlib.util.spec_from_file_location("persian_ocr_model", f"{path}/model.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        vocab = json.load(open(f"{path}/vocab.json", encoding="utf-8"))
        self.idx_to_char = {int(k): v for k, v in vocab["idx_to_char"].items()}
        cfg = json.load(open(f"{path}/config.json"))
        self.model = mod.CNN_Transformer_OCR(cfg["num_classes"], cfg["d_model"], cfg["nhead"], cfg["num_layers"])
        sd = torch.load(f"{path}/pytorch_model.bin", map_location="cpu", weights_only=True)
        self.model.load_state_dict(sd)
        self.model.eval()
        self.height, self.max_width, self.batch = height, max_width, batch

    def _tensor(self, img):
        img = crop_ink(img, pad=8)
        w, h = img.size
        nw = min(self.max_width, max(1, int(w * self.height / h)))
        img = img.resize((nw, self.height), Image.BICUBIC)
        canvas = Image.new("L", (self.max_width, self.height), 255)
        canvas.paste(img, (0, 0))
        t = torch.frombuffer(bytearray(canvas.tobytes()), dtype=torch.uint8).float().view(1, self.height, self.max_width)
        return (t / 255.0 - 0.5) / 0.5

    def _decode(self, out):
        texts = []
        for seq in out.argmax(2):
            prev, chars = -1, []
            for idx in seq.tolist():
                if idx != prev and idx != 0:
                    chars.append(self.idx_to_char.get(idx, ""))
                prev = idx
            texts.append("".join(chars))
        return texts

    @torch.inference_mode()
    def recognize(self, images):
        res = []
        for i in range(0, len(images), self.batch):
            x = torch.stack([self._tensor(im) for im in images[i:i + self.batch]])
            res += self._decode(self.model(x))
        return [r.strip() for r in res]


class TrOCRFa(Engine):
    """hezarai/trocr-base-fa-v2 via the hezar library."""

    name = "trocr_fa"

    def __init__(self, batch=8):
        from hezar.models import Model
        self.model = Model.load("hezarai/trocr-base-fa-v2", device="cpu")
        self.batch = batch

    @torch.inference_mode()
    def recognize(self, images):
        out = []
        for i in range(0, len(images), self.batch):
            imgs = [crop_ink(im).convert("RGB") for im in images[i:i + self.batch]]
            preds = self.model.predict(imgs)
            for p in preds:
                if isinstance(p, dict):
                    p = p.get("text", "")
                elif isinstance(p, list):
                    p = p[0]["text"] if p and isinstance(p[0], dict) else " ".join(map(str, p))
                out.append(str(p).strip())
        return out


class VLM(Engine):
    """Generic transformers image-text-to-text OCR (Qwen-VL family)."""

    repo = ""
    prompt = ""
    max_side = 768
    min_height = 64

    def __init__(self, batch=8, max_new_tokens=48, min_height=None):
        if min_height:
            self.min_height = min_height
        from transformers import AutoModelForImageTextToText, AutoProcessor
        self.processor = AutoProcessor.from_pretrained(self.repo)
        self.processor.tokenizer.padding_side = "left"
        self.model = AutoModelForImageTextToText.from_pretrained(self.repo, dtype=torch.bfloat16)
        self.model.eval()
        self.batch, self.max_new_tokens = batch, max_new_tokens
        tok = self.processor.tokenizer
        eos = {tok.convert_tokens_to_ids(t) for t in ("<|im_end|>", "<|endoftext|>") if t in tok.get_vocab()}
        if tok.eos_token_id is not None:
            eos.add(tok.eos_token_id)
        self.eos = sorted(eos)
        self.pad = tok.pad_token_id if tok.pad_token_id is not None else self.eos[0]

    def _prep(self, img):
        img = crop_ink(img, pad=16).convert("RGB")
        w, h = img.size
        scale = min(1.0, self.max_side / max(w, h))
        if scale < 1:
            img = img.resize((int(w * scale), int(h * scale)), Image.BICUBIC)
        # Qwen-VL needs >= 32px per side after patch merge
        w, h = img.size
        if h < self.min_height:
            s = self.min_height / h
            img = img.resize((max(64, int(w * s)), self.min_height), Image.BICUBIC)
        return img

    @torch.inference_mode()
    def recognize(self, images):
        out = []
        for i in range(0, len(images), self.batch):
            imgs = [self._prep(im) for im in images[i:i + self.batch]]
            msgs = [[{"role": "user", "content": [{"type": "image"}, {"type": "text", "text": self.prompt}]}]
                    for _ in imgs]
            texts = [self.processor.apply_chat_template(m, tokenize=False, add_generation_prompt=True) for m in msgs]
            inputs = self.processor(text=texts, images=imgs, return_tensors="pt", padding=True)
            gen = self.model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False,
                                      eos_token_id=self.eos, pad_token_id=self.pad)
            gen = gen[:, inputs["input_ids"].shape[1]:]
            for t in self.processor.batch_decode(gen, skip_special_tokens=True):
                t = re.sub(r"<[^>]+>", " ", t)
                out.append(" ".join(t.split()))
        return out


class SuryaFaHW(VLM):
    name = "surya_fa_hw"
    repo = "Reza2kn/surya-ocr-2-persian-handwriting-369k"
    prompt = "OCR this Persian document image. Return only the complete transcription in reading order."


class QwenFa(VLM):
    name = "qwen3vl_fa"
    repo = "mohajesmaeili/Qwen3-VL-2B-Persian-Arabic-Ocr-v1.0"
    prompt = "Extract the text from this image."
    min_height = 128


class Qwen8B(VLM):
    name = "qwen3vl_8b"
    repo = "Qwen/Qwen3-VL-8B-Instruct"
    prompt = ("This image shows one handwritten Persian (Farsi) word or compound word. "
              "Transcribe it exactly in Persian script. Output only the word.")
    min_height = 128


for cls in (PersianOCR, TrOCRFa, SuryaFaHW, QwenFa, Qwen8B):
    ENGINES[cls.name] = cls
