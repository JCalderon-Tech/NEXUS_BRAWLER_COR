"""TDD tests for tools.unpacker using real read-only game containers."""

from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import wave

import pytest

from tools.unpacker import (
    ONYX_TYPE_ANIMATION,
    ONYX_TYPE_TEXTURE,
    cross_validate_fat_and_signature,
    decode_bof,
    decompress_gamedata_entry,
    extract_audio_package,
    parse_animation_bundle,
    parse_gamedata_fat,
    parse_signature_win32,
    parse_texture_bundle,
)

ORIGIN_ROOT = Path(r"D:\Scott Pilgrim vs The World\Scott Pilgrim vs The World CE")
FINAL_DIR = ORIGIN_ROOT / "Final"

pytestmark = pytest.mark.skipif(
    not FINAL_DIR.exists(),
    reason="Requires local read-only game origin files",
)


def _snapshot_origin() -> dict[str, tuple[int, int]]:
    targets = [
        FINAL_DIR / "gamedata.fat",
        FINAL_DIR / "gamedata",
        FINAL_DIR / "signature.win32",
        FINAL_DIR / "Localization" / "Spanish.bof",
    ]
    return {
        str(p): (p.stat().st_size, p.stat().st_mtime_ns)
        for p in targets
    }


def test_fat_and_signature_parse_and_match() -> None:
    gd_size = (FINAL_DIR / "gamedata").stat().st_size
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_size)
    sig_entries = parse_signature_win32(FINAL_DIR / "signature.win32")

    assert len(fat_entries) == 58862
    assert len(sig_entries) == 58862
    cross_validate_fat_and_signature(fat_entries, sig_entries)


@pytest.mark.parametrize(
    ("rid", "exp_w", "exp_h"),
    [
        (0x0061B591, 1024, 1024),
        (0x00622A99, 512, 256),
        (0x00215003, 256, 256),
        (0x00105050, 128, 128),
    ],
)
def test_extract_real_textures_from_gamedata(rid: int, exp_w: int, exp_h: int) -> None:
    gd_path = FINAL_DIR / "gamedata"
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_path.stat().st_size)
    entry = next(e for e in fat_entries if e.resource_id == rid)

    with gd_path.open("rb") as fh:
        dec = decompress_gamedata_entry(fh, entry)

    tex = parse_texture_bundle(dec)
    assert tex["type_hash"] == ONYX_TYPE_TEXTURE
    assert tex["width"] == exp_w
    assert tex["height"] == exp_h
    assert tex["pixel_byte_size"] == exp_w * exp_h * 4
    assert len(tex["rgba_pixels"]) == exp_w * exp_h * 4
    assert len(tex["sha256"]) == 64


def test_extract_real_animation_bundle_preserves_frame_data() -> None:
    gd_path = FINAL_DIR / "gamedata"
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_path.stat().st_size)
    entry = next(e for e in fat_entries if e.resource_id == 0x00108B70)

    with gd_path.open("rb") as fh:
        dec = decompress_gamedata_entry(fh, entry)

    anim = parse_animation_bundle(dec)
    assert anim["type_hash"] == ONYX_TYPE_ANIMATION
    assert anim["resource_id"] == 0x00108B70
    assert anim["texture_id"] == 0x00108B72
    assert anim["frame_entry_count"] == 142
    assert anim["frame_count"] == 8
    assert anim["frames"][0]["tex_x"] == 33
    assert anim["frames"][0]["tex_y"] == 68
    assert anim["frames"][0]["tex_w"] == 33
    assert anim["frames"][0]["tex_h"] == 34
    assert anim["frame_duration_s"] == pytest.approx(0.48, abs=1e-4)
    assert anim["sha256"] == hashlib.sha256(anim["raw_bytes"]).hexdigest()


def test_extract_real_scott_idle_animation_decodes_8_frames() -> None:
    gd_path = FINAL_DIR / "gamedata"
    fat_entries = parse_gamedata_fat(FINAL_DIR / "gamedata.fat", gd_path.stat().st_size)
    entry = next(e for e in fat_entries if e.resource_id == 0x00108098)
    with gd_path.open("rb") as fh:
        anim = parse_animation_bundle(decompress_gamedata_entry(fh, entry))
    assert anim["texture_id"] == 0x0010809A
    assert anim["frame_count"] == 8
    assert anim["frames"][0]["tex_x"] == 180
    assert anim["frames"][0]["tex_w"] == 36
    assert anim["frames"][0]["tex_h"] == 59


def test_decode_spanish_bof_complete_and_valid_utf8() -> None:
    decoded = decode_bof(FINAL_DIR / "Localization" / "Spanish.bof")
    assert decoded["version"] == 2
    assert decoded["string_count"] == 3773
    assert decoded["total_utf16_units"] == 80980
    assert decoded["table2_count"] == 1280

    all_texts = {item["text"] for item in decoded["texts"]}
    assert "CÓMO SE JUEGA" in all_texts
    assert "¡A LUCHAR!" in all_texts
    assert "TÉCNICAS DE COMBATE" in all_texts


def test_extract_real_audio_pk_and_spk_to_wav(tmp_path: Path) -> None:
    before = _snapshot_origin()

    pk_tracks = extract_audio_package(
        FINAL_DIR / "Audio" / "Packages" / "0x00100601.pk", tmp_path
    )
    spk_tracks = extract_audio_package(
        FINAL_DIR / "Audio" / "Packages" / "09accf306da6cbf61d5c1013.spk", tmp_path
    )

    assert len(pk_tracks) == 1
    assert len(spk_tracks) == 1
    for tr in pk_tracks + spk_tracks:
        wav_file = Path(tr["wav_path"])
        assert wav_file.exists()
        with wave.open(str(wav_file), "rb") as wf:
            assert wf.getframerate() == 48000
            assert wf.getsampwidth() == 2
            assert wf.getnchannels() in (1, 2)
            assert wf.getnframes() > 0

    after = _snapshot_origin()
    assert before == after
