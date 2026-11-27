"""Read-only extractor for Scott Pilgrim vs. The World CE containers.

Extracts:
- ``FINAL\\gamedata.fat`` + ``FINAL\\signature.win32`` + ``FINAL\\gamedata``
  (Onyx/Claw zlib-compressed resource bundles: 0x24097ED9 native RGBA textures,
  0x0F67B22E animation/frame-data bundles with 0x1FEA8FE1 keyframe tracks).
- ``FINAL\\LOCALIZATION\\Spanish.bof`` (and other ``.bof`` UTF-16LE tables).
- ``FINAL\\AUDIO\\PACKAGES\\`` (``.pk``, ``.spk``, ``.hpk`` DARE containers).

Strictly read-only with respect to the origin directory.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
from typing import BinaryIO
import wave
import zlib

from PIL import Image

ONYX_TYPE_TEXTURE = 0x24097ED9
ONYX_TYPE_ANIMATION = 0x0F67B22E
ONYX_TYPE_ANIM_BINDING = 0x3FEAF70F
ONYX_TRACK_TAG = 0x1FEA8FE1
ONYX_DUMMY_TEXTURE_ID = 0x00615032

DARE_PKG_MAGIC = b"\x01\x25\x01\x08"
DARE_SUB_MAGIC = b"\x02\x25\x01\x08"
DARE_TYPE_EVENT = 0x10000000
DARE_TYPE_DESCRIPTOR = 0x20000000
DARE_TYPE_PCM_RESIDENT = 0x30000000
DARE_TYPE_PCM_STREAM = 0x50000000

# Curated verified Stage 1 + Scott Pilgrim + Enemy + Title + VFX resource map
CURATED_ROLE_ANIMATIONS: dict[str, tuple[int, int]] = {
    "player_idle": (0x00108098, 0x0010809A),
    "player_walk": (0x00108053, 0x00108055),
    "player_attack": (0x00108386, 0x00108388),
    "player_heavy": (0x001081F4, 0x001081F6),
    "player_jump": (0x001081E2, 0x001081E4),
    "player_hurt": (0x001081A9, 0x001081AB),
    "enemy_walk": (0x00619156, 0x00619157),
    "enemy_idle": (0x00619132, 0x00619133),
    "enemy_ko": (0x006193B2, 0x006193B3),
    "vfx_hit": (0x00108511, 0x00108513),
    "pickup_1up": (0x00108B70, 0x00108B72),
}

CURATED_ROLE_TEXTURES: dict[str, int] = {
    "title_logo": 0x0014C082,
    "stage1_bg": 0x00622A99,
    "stage1_sky": 0x0061717B,
    "stage1_ground": 0x0061B8E8,
    "stage2_bg": 0x00622A8C,
}


@dataclass(frozen=True)
class FatEntry:
    resource_id: int
    offset: int
    compressed_size: int


@dataclass(frozen=True)
class SignatureEntry:
    resource_id: int
    content_hash: int
    offset: int
    compressed_size: int


@dataclass(frozen=True)
class OnyxObjectHeader:
    object_count: int
    payload_size: int
    type_hash: int
    resource_id: int
    linked_id: int


def parse_gamedata_fat(fat_path: Path, gamedata_size: int) -> list[FatEntry]:
    """Decompress ``gamedata.fat`` and parse ``<I`` count + ``<IQ`` entries."""
    raw = fat_path.read_bytes()
    fat = zlib.decompress(raw)
    if len(fat) < 4:
        raise ValueError("Decompressed gamedata.fat too small")
    count = struct.unpack_from("<I", fat, 0)[0]
    expected_len = 4 + count * 12
    if len(fat) != expected_len:
        raise ValueError(
            f"gamedata.fat size mismatch: got {len(fat)}, expected {expected_len}"
        )

    raw_rows = [struct.unpack_from("<IQ", fat, 4 + i * 12) for i in range(count)]
    entries: list[FatEntry] = []
    for i, (rid, off) in enumerate(raw_rows):
        nxt = raw_rows[i + 1][1] if i + 1 < count else gamedata_size
        if nxt < off or nxt > gamedata_size:
            raise ValueError(
                f"Invalid offset range at index {i}: off={off}, next={nxt}, size={gamedata_size}"
            )
        entries.append(FatEntry(resource_id=rid, offset=off, compressed_size=nxt - off))
    return entries


def parse_signature_win32(sig_path: Path) -> list[SignatureEntry]:
    """Parse ``signature.win32`` (``<I`` count + ``<4I`` records)."""
    data = sig_path.read_bytes()
    if len(data) < 4:
        raise ValueError("signature.win32 too small")
    count = struct.unpack_from("<I", data, 0)[0]
    expected_len = 4 + count * 16
    if len(data) != expected_len:
        raise ValueError(
            f"signature.win32 size mismatch: got {len(data)}, expected {expected_len}"
        )
    return [
        SignatureEntry(*struct.unpack_from("<4I", data, 4 + i * 16))
        for i in range(count)
    ]


def cross_validate_fat_and_signature(
    fat_entries: list[FatEntry], sig_entries: list[SignatureEntry]
) -> None:
    """Verify exact 1-to-1 correspondence between FAT and signature.win32 by resource_id."""
    if len(fat_entries) != len(sig_entries):
        raise ValueError(
            f"Entry count mismatch: FAT={len(fat_entries)} vs sig={len(sig_entries)}"
        )
    sig_by_id = {se.resource_id: se for se in sig_entries}
    if len(sig_by_id) != len(sig_entries):
        raise ValueError("Duplicate resource_id in signature.win32")

    for fe in fat_entries:
        se = sig_by_id.get(fe.resource_id)
        if se is None:
            raise ValueError(f"Missing resource_id 0x{fe.resource_id:08X} in signature.win32")
        if fe.offset != se.offset or fe.compressed_size != se.compressed_size:
            raise ValueError(
                f"Metadata mismatch for 0x{fe.resource_id:08X}: FAT={fe} vs sig={se}"
            )


def decompress_gamedata_entry(gd_file: BinaryIO, entry: FatEntry) -> bytes:
    """Read and zlib-decompress a single resource bundle from ``gamedata``."""
    gd_file.seek(entry.offset)
    chunk = gd_file.read(entry.compressed_size)
    if len(chunk) != entry.compressed_size:
        raise IOError(
            f"Short read for 0x{entry.resource_id:08X}: {len(chunk)} != {entry.compressed_size}"
        )
    if len(chunk) >= 2 and chunk[0] == 0x78 and chunk[1] in (0x01, 0x5E, 0x9C, 0xDA):
        return zlib.decompress(chunk)
    return chunk


def parse_onyx_header(decompressed: bytes) -> OnyxObjectHeader:
    """Parse the leading Onyx/Claw object header from a decompressed bundle."""
    if len(decompressed) < 20:
        raise ValueError(f"Bundle too small for Onyx header: {len(decompressed)} bytes")
    obj_count, payload_size, type_hash, rid, linked_id = struct.unpack_from(
        "<5I", decompressed, 0
    )
    return OnyxObjectHeader(
        object_count=obj_count,
        payload_size=payload_size,
        type_hash=type_hash,
        resource_id=rid,
        linked_id=linked_id,
    )


def parse_texture_bundle(decompressed: bytes) -> dict:
    """Parse a ``0x24097ED9`` Onyx texture bundle into native RGBA8888 pixels."""
    hdr = parse_onyx_header(decompressed)
    if hdr.type_hash != ONYX_TYPE_TEXTURE:
        raise ValueError(
            f"Expected texture type 0x{ONYX_TYPE_TEXTURE:08X}, got 0x{hdr.type_hash:08X}"
        )
    if len(decompressed) < 52 + 17:
        raise ValueError("Texture bundle too small")

    pixel_byte_size = struct.unpack_from("<I", decompressed, 0x30)[0]
    pixel_end = 0x34 + pixel_byte_size
    if pixel_end + 17 > len(decompressed):
        raise ValueError(
            f"Texture payload bounds invalid: pixel_end={pixel_end}, total={len(decompressed)}"
        )

    # Verified directly against Scott Pilgrim sprites: format 21 in gamedata is native RGBA8888.
    rgba_pixels = decompressed[0x34:pixel_end]
    tail = decompressed[pixel_end:]
    width, height, d3d_format = struct.unpack_from("<HHI", tail, 0)
    if width * height * 4 != pixel_byte_size:
        raise ValueError(
            f"Texture dimension mismatch: {width}x{height}x4 != {pixel_byte_size}"
        )

    sha256 = hashlib.sha256(rgba_pixels).hexdigest()

    return {
        "resource_id": hdr.resource_id,
        "linked_id": hdr.linked_id,
        "type_hash": hdr.type_hash,
        "width": width,
        "height": height,
        "d3d_format": d3d_format,
        "pixel_byte_size": pixel_byte_size,
        "tail_hex": tail.hex(),
        "sha256": sha256,
        "rgba_pixels": rgba_pixels,
    }


def _decode_onyx_tracks(decompressed: bytes, obj0_end: int) -> dict[int, list[tuple[float, int, int, int]]]:
    """Decode all ``0x1FEA8FE1`` keyframe tracks inside ``obj[0]``."""
    tag_bytes = struct.pack("<I", ONYX_TRACK_TAG)
    tracks: dict[int, list[tuple[float, int, int, int]]] = {}
    pos = 0
    limit = min(len(decompressed), obj0_end)
    while pos < limit:
        j = decompressed.find(tag_bytes, pos, limit)
        if j == -1 or j + 22 > limit:
            break
        byte_len, channel_id = struct.unpack_from("<II", decompressed, j + 4)
        key_count = struct.unpack_from("<H", decompressed, j + 18)[0]
        if key_count > 0 and j + 22 + key_count * 16 <= len(decompressed):
            recs = [
                struct.unpack_from("<fiii", decompressed, j + 22 + k * 16)
                for k in range(key_count)
            ]
            tracks[channel_id] = recs
        pos = j + max(4, byte_len)
    return tracks


def parse_animation_bundle(decompressed: bytes) -> dict:
    """Parse a ``0x0F67B22E`` animation bundle including exact per-frame UVs and pivots."""
    hdr = parse_onyx_header(decompressed)
    if hdr.type_hash != ONYX_TYPE_ANIMATION:
        raise ValueError(
            f"Expected animation type 0x{ONYX_TYPE_ANIMATION:08X}, got 0x{hdr.type_hash:08X}"
        )
    if len(decompressed) < 64:
        raise ValueError("Animation bundle too small")

    frame_duration_s = struct.unpack_from("<f", decompressed, 36)[0]
    table_stride_or_tag = struct.unpack_from("<I", decompressed, 40)[0]
    frame_entry_count = struct.unpack_from("<I", decompressed, 48)[0]

    obj0_end = 4 + hdr.payload_size
    texture_id = 0
    pivot_x = 0.0
    pivot_y = 0.0
    if hdr.object_count >= 2 and obj0_end + 56 <= len(decompressed):
        _o1_sz, o1_th = struct.unpack_from("<2I", decompressed, obj0_end)
        if o1_th == ONYX_TYPE_ANIM_BINDING:
            tex0 = struct.unpack_from("<I", decompressed, obj0_end + 40)[0]
            texture_id = (hdr.resource_id + 2) if tex0 == ONYX_DUMMY_TEXTURE_ID else tex0
            pivot_x, pivot_y = struct.unpack_from("<2f", decompressed, obj0_end + 48)

    tracks = _decode_onyx_tracks(decompressed, obj0_end)
    ch0 = tracks.get(0, [])  # (time_s, tex_x, tex_y, flags)
    ch1 = tracks.get(1, [])  # (time_s, tex_w, tex_h, flags)
    ch3 = tracks.get(3, [])  # (time_s, off_x, off_y, flags)

    frames = []
    n_frames = len(ch0)
    for idx in range(n_frames):
        t_s, tx, ty, _ = ch0[idx]
        tw, th = (ch1[idx][1], ch1[idx][2]) if idx < len(ch1) else (ch1[-1][1], ch1[-1][2]) if ch1 else (0, 0)
        ox, oy = (ch3[idx][1], ch3[idx][2]) if idx < len(ch3) else (ch3[-1][1], ch3[-1][2]) if ch3 else (0, 0)
        frames.append(
            {
                "time_s": round(float(t_s), 5),
                "tex_x": int(tx),
                "tex_y": int(ty),
                "tex_w": int(tw),
                "tex_h": int(th),
                "off_x": int(ox),
                "off_y": int(oy),
            }
        )

    return {
        "resource_id": hdr.resource_id,
        "linked_id": hdr.linked_id,
        "texture_id": texture_id,
        "pivot_x": round(float(pivot_x), 3),
        "pivot_y": round(float(pivot_y), 3),
        "object_count": hdr.object_count,
        "payload_size": hdr.payload_size,
        "type_hash": hdr.type_hash,
        "frame_duration_s": round(frame_duration_s, 6),
        "table_tag": table_stride_or_tag,
        "frame_entry_count": frame_entry_count,
        "frame_count": len(frames),
        "frames": frames,
        "raw_size": len(decompressed),
        "sha256": hashlib.sha256(decompressed).hexdigest(),
        "raw_bytes": decompressed,
    }


def decode_bof(bof_path: Path) -> dict:
    """Decode an Ubisoft Onyx ``.bof`` localization file (UTF-16LE + table2 index)."""
    data = bof_path.read_bytes()
    if len(data) < 12:
        raise ValueError("BOF file too small")

    version, string_count, total_utf16_units = struct.unpack_from("<3I", data, 0)
    pool_start = 12
    pool_end = pool_start + total_utf16_units * 2
    if pool_end > len(data):
        raise ValueError("BOF string pool exceeds file length")

    raw_pool = data[pool_start:pool_end].decode("utf-16le")
    strings = raw_pool.split("\x00")
    if strings and strings[-1] == "":
        strings = strings[:-1]
    if len(strings) != string_count:
        raise ValueError(
            f"BOF string count mismatch: decoded {len(strings)} vs header {string_count}"
        )

    trailer = data[pool_end:]
    if len(trailer) < 4:
        raise ValueError("BOF trailer missing")
    n1 = struct.unpack_from("<I", trailer, 0)[0]
    t2_offset = 4 + n1 * 12
    if t2_offset + 28 > len(trailer):
        raise ValueError("BOF table2 offset out of bounds")

    table2 = trailer[t2_offset:]
    record_bytes = len(table2) - 28
    if record_bytes % 24 != 0:
        raise ValueError(f"Unexpected BOF table2 size: {len(table2)}")
    record_count = record_bytes // 24

    entries = []
    leaf_texts = []
    for i in range(record_count):
        key_idx, code_idx, numeric_id, is_leaf, f4, f5 = struct.unpack_from(
            "<6I", table2, 28 + i * 24
        )
        key = strings[key_idx] if key_idx < len(strings) else ""
        code = strings[code_idx] if code_idx < len(strings) else ""
        text = ""
        if is_leaf == 1 and (code_idx + 1) < len(strings):
            text = strings[code_idx + 1]
            leaf_texts.append(
                {
                    "index": i,
                    "numeric_id": numeric_id,
                    "key": key,
                    "code": code,
                    "text": text,
                }
            )
        entries.append(
            {
                "index": i,
                "key_idx": key_idx,
                "code_idx": code_idx,
                "numeric_id": numeric_id,
                "is_leaf": is_leaf,
                "parent_or_prev": f4,
                "next_or_sibling": f5,
                "key": key,
                "code": code,
                "text": text,
            }
        )

    return {
        "source_file": bof_path.name,
        "version": version,
        "string_count": string_count,
        "total_utf16_units": total_utf16_units,
        "table1_count": n1,
        "table2_count": record_count,
        "leaf_text_count": len(leaf_texts),
        "strings": strings,
        "entries": entries,
        "texts": leaf_texts,
    }


def extract_audio_package(pkg_path: Path, out_dir: Path) -> list[dict]:
    """Extract PCM streams from DARE ``.pk`` / ``.spk`` / ``.hpk`` into ``.wav``."""
    data = pkg_path.read_bytes()
    if len(data) < 0x40 or data[:4] != DARE_PKG_MAGIC:
        raise ValueError(f"Invalid DARE package magic in {pkg_path.name}")

    out_dir.mkdir(parents=True, exist_ok=True)
    _, hdr_sz, _body_sz, _unk = struct.unpack_from("<4I", data, 0)
    n_entries = hdr_sz // 8
    table = [struct.unpack_from("<2I", data, 0x40 + i * 8) for i in range(n_entries)]

    descriptors: dict[int, tuple[int, int]] = {}
    streams: list[tuple[int, int, bytes]] = []

    pos = 0x40 + hdr_sz
    for eid, esz in table:
        sub = data[pos : pos + esz]
        pos += esz
        if len(sub) < 48 or sub[:4] != DARE_SUB_MAGIC:
            continue
        shdr_sz = struct.unpack_from("<I", sub, 4)[0]
        stype = struct.unpack_from("<I", sub, 0x20)[0]
        payload = sub[8 + shdr_sz :]
        if stype == DARE_TYPE_DESCRIPTOR and len(payload) >= 80:
            target_eid = struct.unpack_from("<I", payload, 28)[0]
            channels = struct.unpack_from("<I", payload, 64)[0]
            sample_rate = struct.unpack_from("<I", payload, 72)[0]
            if channels in (1, 2) and 8000 <= sample_rate <= 96000:
                descriptors[target_eid] = (channels, sample_rate)
        elif stype in (DARE_TYPE_PCM_RESIDENT, DARE_TYPE_PCM_STREAM) and len(payload) > 0:
            streams.append((eid, stype, payload))

    extracted_tracks = []
    stem = pkg_path.stem
    for idx, (eid, stype, pcm) in enumerate(streams):
        if stype == DARE_TYPE_PCM_STREAM and eid not in descriptors:
            channels, sample_rate = (2, 48000)
        else:
            channels, sample_rate = descriptors.get(eid, (1, 48000))

        frame_align = channels * 2
        aligned_len = (len(pcm) // frame_align) * frame_align
        pcm_aligned = pcm[:aligned_len]
        if not pcm_aligned:
            continue

        wav_name = f"{stem}_{idx:02d}_0x{eid:08X}.wav"
        wav_path = out_dir / wav_name
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(channels)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_aligned)

        extracted_tracks.append(
            {
                "source_package": pkg_path.name,
                "stream_id": f"0x{eid:08X}",
                "stream_type": f"0x{stype:08X}",
                "channels": channels,
                "sample_rate": sample_rate,
                "sample_width_bytes": 2,
                "pcm_bytes": len(pcm_aligned),
                "duration_sec": round(len(pcm_aligned) / (sample_rate * frame_align), 3),
                "wav_path": str(wav_path),
                "sha256": hashlib.sha256(pcm_aligned).hexdigest(),
            }
        )
    return extracted_tracks


def unpack_project_samples(
    origin_dir: Path,
    out_dir: Path,
    max_textures: int = 24,
    max_animations: int = 24,
    max_audio: int = 4,
) -> dict:
    """Extract curated Scott Pilgrim assets (characters, enemies, backgrounds, animations, texts, audio)."""
    final_dir = origin_dir / "Final"
    fat_path = final_dir / "gamedata.fat"
    gd_path = final_dir / "gamedata"
    sig_path = final_dir / "signature.win32"
    bof_path = final_dir / "Localization" / "Spanish.bof"
    audio_dir = final_dir / "Audio" / "Packages"

    gd_size = gd_path.stat().st_size
    fat_entries = parse_gamedata_fat(fat_path, gd_size)
    sig_entries = parse_signature_win32(sig_path)
    cross_validate_fat_and_signature(fat_entries, sig_entries)

    tex_out = out_dir / "textures"
    anim_out = out_dir / "animations"
    loc_out = out_dir / "localization"
    aud_out = out_dir / "audio"
    for d in (tex_out, anim_out, loc_out, aud_out):
        d.mkdir(parents=True, exist_ok=True)

    id_map = {e.resource_id: e for e in fat_entries}
    textures_meta = []
    animations_meta = []
    role_textures: dict[str, int] = dict(CURATED_ROLE_TEXTURES)
    role_animations: dict[str, dict] = {}
    extracted_tex_ids: set[int] = set()
    extracted_anim_ids: set[int] = set()

    with gd_path.open("rb") as gd_file:
        # 1. Extract all curated role textures (title, stage1 bg/sky/ground, characters, enemies)
        for role, (anim_id, tex_id) in CURATED_ROLE_ANIMATIONS.items():
            role_textures[role] = tex_id
            if anim_id in id_map and anim_id not in extracted_anim_ids:
                dec = decompress_gamedata_entry(gd_file, id_map[anim_id])
                parsed = parse_animation_bundle(dec)
                raw_path = anim_out / f"0x{parsed['resource_id']:08X}.bin"
                raw_path.write_bytes(parsed["raw_bytes"])
                meta = {k: v for k, v in parsed.items() if k != "raw_bytes"}
                meta["bin_path"] = str(raw_path)
                meta["role"] = role
                meta["texture_id"] = tex_id
                (anim_out / f"0x{parsed['resource_id']:08X}.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8"
                )
                animations_meta.append(meta)
                extracted_anim_ids.add(anim_id)
                role_animations[role] = meta

        for role, tex_id in role_textures.items():
            if tex_id in id_map and tex_id not in extracted_tex_ids:
                dec = decompress_gamedata_entry(gd_file, id_map[tex_id])
                parsed = parse_texture_bundle(dec)
                img = Image.frombytes(
                    "RGBA", (parsed["width"], parsed["height"]), parsed["rgba_pixels"]
                )
                png_path = tex_out / f"0x{parsed['resource_id']:08X}.png"
                img.save(png_path)
                meta = {k: v for k, v in parsed.items() if k != "rgba_pixels"}
                meta["png_path"] = str(png_path)
                meta["role"] = role
                (tex_out / f"0x{parsed['resource_id']:08X}.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8"
                )
                textures_meta.append(meta)
                extracted_tex_ids.add(tex_id)

        # 2. Fill up to requested max_textures / max_animations if caller requested more
        for entry in fat_entries:
            if len(textures_meta) >= max_textures and len(animations_meta) >= max_animations:
                break
            if entry.resource_id in extracted_tex_ids or entry.resource_id in extracted_anim_ids:
                continue
            dec = decompress_gamedata_entry(gd_file, entry)
            if len(dec) < 20:
                continue
            type_hash = struct.unpack_from("<I", dec, 8)[0]
            if type_hash == ONYX_TYPE_TEXTURE and len(textures_meta) < max_textures:
                parsed = parse_texture_bundle(dec)
                img = Image.frombytes(
                    "RGBA", (parsed["width"], parsed["height"]), parsed["rgba_pixels"]
                )
                png_path = tex_out / f"0x{parsed['resource_id']:08X}.png"
                img.save(png_path)
                meta = {k: v for k, v in parsed.items() if k != "rgba_pixels"}
                meta["png_path"] = str(png_path)
                (tex_out / f"0x{parsed['resource_id']:08X}.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8"
                )
                textures_meta.append(meta)
                extracted_tex_ids.add(entry.resource_id)
            elif type_hash == ONYX_TYPE_ANIMATION and len(animations_meta) < max_animations:
                parsed = parse_animation_bundle(dec)
                raw_path = anim_out / f"0x{parsed['resource_id']:08X}.bin"
                raw_path.write_bytes(parsed["raw_bytes"])
                meta = {k: v for k, v in parsed.items() if k != "raw_bytes"}
                meta["bin_path"] = str(raw_path)
                (anim_out / f"0x{parsed['resource_id']:08X}.json").write_text(
                    json.dumps(meta, indent=2), encoding="utf-8"
                )
                animations_meta.append(meta)
                extracted_anim_ids.add(entry.resource_id)

    bof_decoded = decode_bof(bof_path)
    bof_json_path = loc_out / "Spanish.json"
    bof_summary = {k: v for k, v in bof_decoded.items() if k != "strings"}
    bof_json_path.write_text(
        json.dumps(bof_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    audio_candidates = [
        audio_dir / "09accf306da6cbf61d5c1013.spk",
        audio_dir / "0x00100601.pk",
        audio_dir / "0x001002DC.pk",
        audio_dir / "4b3e1b9244dcc03cf1e23547.hpk",
    ]
    extra_pkgs = sorted(
        p for p in audio_dir.iterdir()
        if p.is_file() and p.suffix in (".pk", ".spk") and p not in audio_candidates
    )
    selected_pkgs = [p for p in audio_candidates if p.exists()] + extra_pkgs
    audio_tracks = []
    for pkg in selected_pkgs[:max_audio]:
        audio_tracks.extend(extract_audio_package(pkg, aud_out))

    role_map = {
        "textures": {role: f"0x{tid:08X}" for role, tid in role_textures.items()},
        "animations": {
            role: {
                "anim_id": f"0x{meta['resource_id']:08X}",
                "texture_id": f"0x{meta['texture_id']:08X}",
                "duration_s": meta["frame_duration_s"],
                "pivot_x": meta["pivot_x"],
                "pivot_y": meta["pivot_y"],
                "frames": meta["frames"],
            }
            for role, meta in role_animations.items()
        },
    }
    (out_dir / "scott_pack_manifest.json").write_text(
        json.dumps(role_map, indent=2), encoding="utf-8"
    )

    manifest = {
        "origin_dir": str(origin_dir),
        "fat_entries_count": len(fat_entries),
        "signature_validated": True,
        "textures_extracted": len(textures_meta),
        "animations_extracted": len(animations_meta),
        "localization_file": str(bof_json_path),
        "localization_strings": bof_decoded["string_count"],
        "localization_texts": bof_decoded["leaf_text_count"],
        "audio_tracks_extracted": len(audio_tracks),
        "role_map": role_map,
        "textures": textures_meta,
        "animations": animations_meta,
        "audio": audio_tracks,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scott Pilgrim PSP Asset Unpacker")
    parser.add_argument("--origin", type=Path, required=True, help="Read-only game root")
    parser.add_argument("--out", type=Path, required=True, help="Output directory")
    parser.add_argument("--max-textures", type=int, default=24)
    parser.add_argument("--max-animations", type=int, default=24)
    parser.add_argument("--max-audio", type=int, default=4)
    parser.add_argument("--validate-only", action="store_true")
    args = parser.parse_args(argv)

    if args.validate_only:
        final_dir = args.origin / "Final"
        gd_size = (final_dir / "gamedata").stat().st_size
        fat = parse_gamedata_fat(final_dir / "gamedata.fat", gd_size)
        sig = parse_signature_win32(final_dir / "signature.win32")
        cross_validate_fat_and_signature(fat, sig)
        print(f"VALIDATED {len(fat)} FAT/signature entries cleanly.")
        return 0

    manifest = unpack_project_samples(
        args.origin,
        args.out,
        max_textures=args.max_textures,
        max_animations=args.max_animations,
        max_audio=args.max_audio,
    )
    print(
        f"Unpacked: fat={manifest['fat_entries_count']}, "
        f"textures={manifest['textures_extracted']}, "
        f"animations={manifest['animations_extracted']}, "
        f"texts={manifest['localization_texts']}, "
        f"audio_tracks={manifest['audio_tracks_extracted']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
