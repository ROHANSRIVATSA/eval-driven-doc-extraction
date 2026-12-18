"""Synthetic scans: render a clean IRS page and add realistic scan noise.

The XML labels still apply to the noisy page, so scans get ground truth for free.
"""

from __future__ import annotations

import hashlib
import io
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
from pydantic import BaseModel

Range = tuple[float, float]


class NoiseConfig(BaseModel):
    dpi: int = 150
    rotation_deg: Range = (-1.5, 1.5)
    blur_radius: Range = (0.3, 1.0)
    contrast: Range = (0.65, 0.95)
    brightness: Range = (0.95, 1.12)
    shading_strength: Range = (0.0, 0.15)
    speckle_density: Range = (0.0005, 0.003)
    jpeg_quality: Range = (35, 70)

    @classmethod
    def from_toml(cls, path: Path) -> NoiseConfig:
        return cls.model_validate(tomllib.loads(path.read_text()))


def page_seed(filing_id: str, page: int) -> int:
    """Stable seed per filing and page, independent of Python's hash randomization."""
    digest = hashlib.sha256(f"{filing_id}:{page}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def render_page(pdf_path: Path, page: int, dpi: int) -> Image.Image:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        return doc[page].render(scale=dpi / 72).to_pil().convert("L")
    finally:
        doc.close()


def add_scan_noise(img: Image.Image, cfg: NoiseConfig, seed: int) -> tuple[Image.Image, dict]:
    """Return the noisy grayscale page and the parameters drawn for it."""
    rng = np.random.default_rng(seed)

    def draw(r: Range) -> float:
        return float(rng.uniform(r[0], r[1]))

    params = {
        "rotation_deg": draw(cfg.rotation_deg),
        "blur_radius": draw(cfg.blur_radius),
        "contrast": draw(cfg.contrast),
        "brightness": draw(cfg.brightness),
        "shading_strength": draw(cfg.shading_strength),
        "shading_side": int(rng.integers(4)),
        "speckle_density": draw(cfg.speckle_density),
        "jpeg_quality": round(draw(cfg.jpeg_quality)),
    }
    out = img.convert("L")
    out = out.rotate(
        params["rotation_deg"], resample=Image.Resampling.BICUBIC, expand=False, fillcolor=255
    )
    out = out.filter(ImageFilter.GaussianBlur(params["blur_radius"]))
    out = ImageEnhance.Contrast(out).enhance(params["contrast"])
    out = ImageEnhance.Brightness(out).enhance(params["brightness"])

    arr = np.asarray(out, dtype=np.float32)
    h, w = arr.shape
    ramp = np.linspace(0.0, 1.0, w if params["shading_side"] < 2 else h, dtype=np.float32)
    if params["shading_side"] % 2:
        ramp = ramp[::-1]
    shade = 1.0 - params["shading_strength"] * ramp
    arr = arr * (shade[None, :] if params["shading_side"] < 2 else shade[:, None])
    mask = rng.random(arr.shape) < params["speckle_density"]
    arr[mask] = rng.choice(np.array([20.0, 235.0], dtype=np.float32), size=int(mask.sum()))
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="L")

    buf = io.BytesIO()
    out.save(buf, format="JPEG", quality=params["jpeg_quality"])
    buf.seek(0)
    return Image.open(buf).convert("L"), params
