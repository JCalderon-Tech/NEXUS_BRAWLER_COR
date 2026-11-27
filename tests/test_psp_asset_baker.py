"""TDD tests for tools.psp_asset_baker on real and synthetic PSP assets."""

from __future__ import annotations

import json
from pathlib import Path
import wave

import numpy as np
from PIL import Image
import pytest

from tools.psp_asset_baker import (
    GU_PSM_4444,
    GU_PSM_5551,
    GU_PSM_T4,
    GU_PSM_T8,
    PSP_AUDIO_RING_BUFFER_BYTES,
    PSP_RAM_BUDGET_BYTES,
    PSP_VRAM_BUDGET_BYTES,
    bake_assets,
    bake_audio_stream,
    bake_localization,
    encode_rgba4444,
    encode_rgba5551,
    is_power_of_two,
    pack_pspanim,
    pack_psptex,
    psp_swizzle,
    psp_unswizzle,
    quantize_clut4,
    quantize_clut8,
    read_psploc,
    tile_image_for_psp,
    unpack_pspanim,
    unpack_psptex,
)
from tools.unpacker import decode_bof, extract_audio_package, parse_gamedata_fat, decompress_gamedata_entry, parse_texture_bundle

ORIGIN_ROOT = Path(r"D:\Scott Pilgrim vs The World\Scott Pilgrim vs The World CE")
FINAL_DIR = ORIGIN_ROOT / "Final"


@pytest.mark.parametrize(
    ("width", "height", "bpp_bytes"),
    [
        (64, 64, 1.0),
        (128, 64, 0.5),
        (256, 256, 2.0),
        (512, 512, 1.0),
    ],
)
def test_psp_swizzle_unswizzle_roundtrip(width: int, height: int, bpp_bytes: float) -> None:
    row_bytes = int(width * bpp_bytes)
    rng = np.random.default_rng(42)
    linear = rng.integers(0, 256, size=row_bytes * height, dtype=np.uint8).tobytes()

    swizzled = psp_swizzle(linear, row_bytes, height)
    assert len(swizzled) == len(linear)
    assert swizzled != linear
    unswizzled = psp_unswizzle(swizzled, row_bytes, height)
    assert unswizzled == linear


@pytest.mark.skipif(not FINAL_DIR.exists(), reason="Requires local read-only game origin files")
def test_real_1024x1024_texture_tiles_losslessly_and_bakes_clut() -> None:
    gd_path = FINAL_DIR / "gamedata"
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_path.stat().st_size)
    entry = next(e for e in fat_entries if e.resource_id == 0x0061B591)
    with gd_path.open("rb") as fh:
        tex = parse_texture_bundle(decompress_gamedata_entry(fh, entry))

    orig_img = Image.frombytes("RGBA", (tex["width"], tex["height"]), tex["rgba_pixels"])
    tiles = tile_image_for_psp(orig_img, max_dim=512)
    assert len(tiles) == 4

    # Reassemble 2x2 512x512 tiles and verify lossless match against original
    reassembled = Image.new("RGBA", (1024, 1024))
    for tile in tiles:
        assert is_power_of_two(tile.pot_w) and tile.pot_w <= 512
        assert is_power_of_two(tile.pot_h) and tile.pot_h <= 512
        reassembled.paste(tile.image, (tile.x_offset, tile.y_offset))

        blob, metrics = pack_psptex(tile, resource_id=0x0061B591, prefer_clut=True)
        assert metrics["swizzled"] is True
        assert metrics["psm"] in (GU_PSM_T4, GU_PSM_T8)
        assert metrics["pixel_reduction_pct"] >= 75.0

        decoded = unpack_psptex(blob)
        assert decoded["width"] == 512
        assert decoded["height"] == 512
        assert decoded["resource_id"] == 0x0061B591
        assert decoded["swizzled"] is True

    assert reassembled.tobytes() == orig_img.tobytes()


def test_clut4_and_16bit_pixel_encoders() -> None:
    # 64x64 image with <= 8 colors should auto-select GU_PSM_T4 (87.5% reduction)
    arr = np.zeros((64, 64, 4), dtype=np.uint8)
    arr[:, :32] = [255, 40, 80, 255]
    arr[:, 32:] = [20, 200, 220, 255]
    img = Image.fromarray(arr, mode="RGBA")

    tiles = tile_image_for_psp(img)
    blob, metrics = pack_psptex(tiles[0], resource_id=0x1234, prefer_clut=True)
    assert metrics["psm"] == GU_PSM_T4
    assert metrics["pixel_reduction_pct"] == 87.5
    unpacked = unpack_psptex(blob)
    assert unpacked["clut_count"] == 16
    assert len(unpacked["linear_pixels"]) == (64 * 64) // 2

    # 16-bit formats and CLUT8 direct checks
    assert len(encode_rgba4444(img)) == 64 * 64 * 2
    assert len(encode_rgba5551(img)) == 64 * 64 * 2
    px4, clut4 = quantize_clut4(img)
    px8, clut8 = quantize_clut8(img)
    assert len(px4) == (64 * 64) // 2 and len(clut4) == 64
    assert len(px8) == 64 * 64 and len(clut8) == 1024
    assert GU_PSM_4444 != GU_PSM_5551


@pytest.mark.skipif(not FINAL_DIR.exists(), reason="Requires local read-only game origin files")
def test_bake_real_audio_and_localization_and_budget(tmp_path: Path) -> None:
    extracted = tmp_path / "extracted"
    baked = tmp_path / "baked"
    (extracted / "textures").mkdir(parents=True)
    (extracted / "localization").mkdir(parents=True)
    (extracted / "audio").mkdir(parents=True)

    # 1. Sample real 512x256 texture
    gd_path = FINAL_DIR / "gamedata"
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_path.stat().st_size)
    entry = next(e for e in fat_entries if e.resource_id == 0x00622A99)
    with gd_path.open("rb") as fh:
        tex = parse_texture_bundle(decompress_gamedata_entry(fh, entry))
    Image.frombytes("RGBA", (tex["width"], tex["height"]), tex["rgba_pixels"]).save(
        extracted / "textures" / "0x00622A99.png"
    )

    # 2. Sample real localization
    bof = decode_bof(FINAL_DIR / "Localization" / "Spanish.bof")
    (extracted / "localization" / "Spanish.json").write_text(
        json.dumps({"texts": bof["texts"]}, ensure_ascii=False), encoding="utf-8"
    )

    # 3. Sample real audio
    tracks = extract_audio_package(
        FINAL_DIR / "Audio" / "Packages" / "0x00100601.pk",
        extracted / "audio",
    )
    assert len(tracks) == 1

    manifest = bake_assets(extracted, baked)
    assert manifest["within_ram_budget_24mb"] is True
    assert manifest["within_vram_budget_2mb"] is True
    assert manifest["estimated_runtime_ram_bytes"] < PSP_RAM_BUDGET_BYTES
    assert manifest["estimated_vram_bytes"] < PSP_VRAM_BUDGET_BYTES

    # Verify baked audio stream
    baked_wav = Path(manifest["audio"][0]["baked_audio"])
    assert baked_wav.exists()
    with wave.open(str(baked_wav), "rb") as wf:
        assert wf.getframerate() == 22050
        assert wf.getnchannels() == 2
        assert wf.getnframes() > 0
    assert manifest["audio"][0]["streaming_ram_buffer_bytes"] == PSP_AUDIO_RING_BUFFER_BYTES

    # Verify baked localization binary
    psploc_path = Path(manifest["localization"]["baked_psploc"])
    assert psploc_path.stat().st_size < 512 * 1024
    restored = read_psploc(psploc_path)
    assert len(restored) == len(bof["texts"])
    assert any(item["text"] == "CÓMO SE JUEGA" for item in restored)


def test_pspanim_pack_unpack_roundtrip() -> None:
    frames = [
        {"time_s": 0.0, "tex_x": 180, "tex_y": 0, "tex_w": 36, "tex_h": 59, "off_x": -18, "off_y": -59},
        {"time_s": 0.08, "tex_x": 0, "tex_y": 0, "tex_w": 36, "tex_h": 59, "off_x": -18, "off_y": -59},
    ]
    blob = pack_pspanim(0x00108098, 0x0010809A, 0.64, 18.0, 59.0, frames)
    parsed = unpack_pspanim(blob)
    assert parsed["anim_id"] == 0x00108098
    assert parsed["texture_id"] == 0x0010809A
    assert len(parsed["frames"]) == 2
    assert parsed["frames"][0]["tex_x"] == 180
    assert parsed["frames"][1]["tex_w"] == 36
