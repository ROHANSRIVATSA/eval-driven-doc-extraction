from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from hospital990.scans import NoiseConfig, add_scan_noise, page_seed

ROOT = Path(__file__).resolve().parents[1]


def _page() -> Image.Image:
    img = Image.new("L", (400, 520), 255)
    d = ImageDraw.Draw(img)
    for y in range(40, 500, 24):
        d.text((30, y), "12 Total revenue ... 736,485,460", fill=0)
    return img


def test_config_file_loads() -> None:
    cfg = NoiseConfig.from_toml(ROOT / "config" / "scan_noise.toml")
    assert cfg.dpi == 150
    assert cfg.jpeg_quality == (35, 70)


def test_same_seed_same_scan() -> None:
    cfg = NoiseConfig()
    a, pa = add_scan_noise(_page(), cfg, seed=7)
    b, pb = add_scan_noise(_page(), cfg, seed=7)
    assert pa == pb
    assert np.array_equal(np.asarray(a), np.asarray(b))


def test_parameters_stay_in_configured_ranges() -> None:
    cfg = NoiseConfig()
    for seed in range(20):
        _, p = add_scan_noise(_page(), cfg, seed=seed)
        assert cfg.rotation_deg[0] <= p["rotation_deg"] <= cfg.rotation_deg[1]
        assert cfg.jpeg_quality[0] <= p["jpeg_quality"] <= cfg.jpeg_quality[1]


def test_noise_changes_page_but_keeps_size() -> None:
    clean = _page()
    noisy, _ = add_scan_noise(clean, NoiseConfig(), seed=1)
    assert noisy.size == clean.size
    diff = np.abs(np.asarray(noisy, dtype=int) - np.asarray(clean, dtype=int)).mean()
    assert diff > 1.0


def test_page_seed_is_stable() -> None:
    assert page_seed("202431369349304843", 0) == page_seed("202431369349304843", 0)
    assert page_seed("202431369349304843", 0) != page_seed("202431369349304843", 1)
