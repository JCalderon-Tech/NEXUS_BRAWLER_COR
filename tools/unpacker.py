"""Read-only extractor for Scott Pilgrim vs. The World CE containers.

Extracts:
- ``FINAL\\gamedata.fat`` + ``FINAL\\signature.win32`` + ``FINAL\\gamedata``
  (Onyx/Claw zlib-compressed resource bundles: 0x24097ED9 textures,
  0x0F67B22E animation/frame-data descriptors, and generic components).
- ``FINAL\\LOCALIZATION\\Spanish.bof`` (and other ``.bof`` UTF-16LE tables).
- ``FINAL\\AUDIO\\PACKAGES\\`` (``.pk``, ``.spk``, ``.hpk`` DARE containers).

Strictly read-only with respect to the origin directory.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, asdict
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

DARE_PKG_MAGIC = b"\x01\x25\x01\x08"
DARE_SUB_MAGIC = b"\x02\x25\x01\x08"
DARE_TYPE_EVENT = 0x10000000
DARE_TYPE_DESCRIPTOR = 0x20000000
DARE_TYPE_PCM_RESIDENT = 0x30000000
DARE_TYPE_PCM_STREAM = 0x50000000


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


def _bgra_to_rgba(raw_bgra: bytes) -> bytes:
    """Convert little-endian D3DFMT_A8R8G8B8 (BGRA bytes) to RGBA8888."""
    buf = bytearray(raw_bgra)
    # Swap B (0) and R (2) in-place across 4-byte pixels
    buf[0::4], buf[2::4] = buf[2::4], buf[0::4]
    return bytes(buf)


def parse_texture_bundle(decompressed: bytes) -> dict:
    """Parse a ``0x24097ED9`` Onyx texture bundle into RGBA8888 pixels and metadata."""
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

    raw_pixels = decompressed[0x34:pixel_end]
    tail = decompressed[pixel_end:]
    width, height, d3d_format = struct.unpack_from("<HHI", tail, 0)
    if width * height * 4 != pixel_byte_size:
        raise ValueError(
            f"Texture dimension mismatch: {width}x{height}x4 != {pixel_byte_size}"
        )

    # D3DFMT_A8R8G8B8 = 21 -> BGRA byte order in memory
    rgba_pixels = _bgra_to_rgba(raw_pixels) if d3d_format == 21 else raw_pixels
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


def parse_animation_bundle(decompressed: bytes) -> dict:
    """Parse a ``0x0F67B22E`` animation/frame-data bundle losslessly."""
    hdr = parse_onyx_header(decompressed)
    if hdr.type_hash != ONYX_TYPE_ANIMATION:
        raise ValueError(
            f"Expected animation type 0x{ONYX_TYPE_ANIMATION:08X}, got 0x{hdr.type_hash:08X}"
        )
    if len(decompressed) < 64:
        raise ValueError("Animation bundle too small")

    # Observed fields in 0x0F67B22E:
    # u32[9] = float duration/rate, u32[10] = 10, u32[12] = entry/key count, u32[14] = flags
    frame_duration_s = struct.unpack_from("<f", decompressed, 36)[0]
    table_stride_or_tag = struct.unpack_from("<I", decompressed, 40)[0]
    frame_entry_count = struct.unpack_from("<I", decompressed, 48)[0]

    return {
        "resource_id": hdr.resource_id,
        "linked_id": hdr.linked_id,
        "object_count": hdr.object_count,
        "payload_size": hdr.payload_size,
        "type_hash": hdr.type_hash,
        "frame_duration_s": round(frame_duration_s, 6),
        "table_tag": table_stride_or_tag,
        "frame_entry_count": frame_entry_count,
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
    max_textures: int = 12,
    max_animations: int = 12,
    max_audio: int = 4,
) -> dict:
    """Extract verified representative samples (textures, frame data, text, audio)."""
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

    textures_meta = []
    animations_meta = []

    # Prioritize canonical sample IDs first (covering 1024x1024, 512x256, 256x256, 128x128)
    priority_tex = {0x0061B591, 0x00622A99, 0x00215003, 0x00105050}
    priority_anim = {0x00108B70, 0x0013F2A3, 0x0062552E}
    id_map = {e.resource_id: e for e in fat_entries}
    ordered_entries = [id_map[rid] for rid in priority_tex | priority_anim if rid in id_map]
    ordered_entries.extend(e for e in fat_entries if e.resource_id not in priority_tex | priority_anim)

    with gd_path.open("rb") as gd_file:
        for entry in ordered_entries:
            if len(textures_meta) >= max_textures and len(animations_meta) >= max_animations:
                break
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

    bof_decoded = decode_bof(bof_path)
    bof_json_path = loc_out / "Spanish.json"
    bof_summary = {k: v for k, v in bof_decoded.items() if k != "strings"}
    bof_json_path.write_text(
        json.dumps(bof_summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Extract representative .pk and .spk audio packages
    audio_candidates = [
        audio_dir / "0x00100601.pk",
        audio_dir / "0x001002DC.pk",
        audio_dir / "09accf306da6cbf61d5c1013.spk",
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
        "textures": textures_meta,
        "animations": animations_meta,
        "audio": audio_tracks,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NEXUS_BRAWLER_CORE Asset Unpacker")
    parser.add_argument("--origin", type=Path, required=True, help="Read-only game root")
    parser.add_argument("--out", type=Path, required=True, help="Output directory")
    parser.add_argument("--max-textures", type=int, default=12)
    parser.add_argument("--max-animations", type=int, default=12)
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
