"""PSP hardware asset baker for Scott Pilgrim vs. The World PSP port.

Converts extracted assets into PSP-native formats respecting hardware constraints:
- Textures: POT dimensions <= 512x512 (lossless tiling for larger sheets),
  CLUT4 / CLUT8 / RGBA4444 / RGBA5551 pixel formats, and 16x8-byte GE swizzle.
- Animations: Compact ``.pspanim`` binary clips with exact frame rects, offsets,
  pivots, and timestamps extracted from Onyx ``0x0F67B22E`` bundles.
- Audio: 22.05 kHz lightweight streaming audio for ``ms0:/`` via ``ffmpeg``.
- Localization: Compact UTF-8 ``.psploc`` binary table (< 512 KB in RAM).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import struct
import subprocess

import numpy as np
from PIL import Image

PSPTEX_MAGIC = b"PTEX"
PSPTEX_VERSION = 1
PSPTEX_HEADER_FMT = "<4sHHHHHHHBBHIII"

PSPANIM_MAGIC = b"PANM"
PSPANIM_VERSION = 1
PSPANIM_HEADER_FMT = "<4sHHIIfff"
PSPANIM_FRAME_FMT = "<fhhhhhh"

PSPLOC_MAGIC = b"PLOC"
PSPLOC_VERSION = 1

# Match PSPSDK pspgu.h pixel storage mode constants
GU_PSM_5551 = 1
GU_PSM_4444 = 2
GU_PSM_T4 = 4
GU_PSM_T8 = 5

PSP_MAX_TEX_DIM = 512
PSP_MIN_TEX_DIM = 16
PSP_RAM_BUDGET_BYTES = 24 * 1024 * 1024
PSP_VRAM_BUDGET_BYTES = 2 * 1024 * 1024
PSP_AUDIO_RING_BUFFER_BYTES = 2 * 64 * 1024  # 128 KB double-buffered stream


@dataclass(frozen=True)
class BakedTile:
    tile_col: int
    tile_row: int
    x_offset: int
    y_offset: int
    orig_w: int
    orig_h: int
    pot_w: int
    pot_h: int
    image: Image.Image


def is_power_of_two(n: int) -> bool:
    return n > 0 and (n & (n - 1)) == 0


def next_pow2(n: int, min_dim: int = PSP_MIN_TEX_DIM, max_dim: int = PSP_MAX_TEX_DIM) -> int:
    val = min_dim
    while val < n and val < max_dim:
        val <<= 1
    return min(val, max_dim)


def tile_image_for_psp(img: Image.Image, max_dim: int = PSP_MAX_TEX_DIM) -> list[BakedTile]:
    """Split or pad an RGBA image into POT tiles <= ``max_dim`` without distortion."""
    rgba = img.convert("RGBA")
    w, h = rgba.size
    tiles: list[BakedTile] = []

    cols = (w + max_dim - 1) // max_dim
    rows = (h + max_dim - 1) // max_dim
    for row in range(rows):
        for col in range(cols):
            x0 = col * max_dim
            y0 = row * max_dim
            x1 = min(x0 + max_dim, w)
            y1 = min(y0 + max_dim, h)
            crop = rgba.crop((x0, y0, x1, y1))
            cw, ch = crop.size
            pot_w = next_pow2(cw, min_dim=16, max_dim=max_dim)
            pot_h = next_pow2(ch, min_dim=16, max_dim=max_dim)
            if (cw, ch) == (pot_w, pot_h):
                canvas = crop
            else:
                canvas = Image.new("RGBA", (pot_w, pot_h), (0, 0, 0, 0))
                canvas.paste(crop, (0, 0))
            tiles.append(
                BakedTile(
                    tile_col=col,
                    tile_row=row,
                    x_offset=x0,
                    y_offset=y0,
                    orig_w=cw,
                    orig_h=ch,
                    pot_w=pot_w,
                    pot_h=pot_h,
                    image=canvas,
                )
            )
    return tiles


def quantize_clut8(rgba_img: Image.Image) -> tuple[bytes, bytes]:
    """Quantize RGBA image to 256-color CLUT8 (indices + 1024-byte RGBA8888 CLUT)."""
    pal_img = rgba_img.convert("RGBA").quantize(colors=256, method=Image.Quantize.FASTOCTREE)
    indices = pal_img.tobytes()
    raw_pal = pal_img.getpalette(rawmode="RGBA") or []
    clut = bytearray(256 * 4)
    limit = min(len(raw_pal), len(clut))
    clut[:limit] = raw_pal[:limit]
    return indices, bytes(clut)


def quantize_clut4(rgba_img: Image.Image) -> tuple[bytes, bytes]:
    """Quantize RGBA image to 16-color CLUT4 (low-nibble first, 64-byte CLUT)."""
    pal_img = rgba_img.convert("RGBA").quantize(colors=16, method=Image.Quantize.FASTOCTREE)
    idx_arr = np.frombuffer(pal_img.tobytes(), dtype=np.uint8) & 0x0F
    if idx_arr.size % 2 != 0:
        raise ValueError("CLUT4 pixel count must be even")
    packed = (idx_arr[0::2] | (idx_arr[1::2] << 4)).astype(np.uint8).tobytes()
    raw_pal = pal_img.getpalette(rawmode="RGBA") or []
    clut = bytearray(16 * 4)
    limit = min(len(raw_pal), len(clut))
    clut[:limit] = raw_pal[:limit]
    return packed, bytes(clut)


def encode_rgba4444(rgba_img: Image.Image) -> bytes:
    """Encode RGBA8888 image into little-endian 16-bit RGBA4444 (GU_PSM_4444)."""
    arr = np.asarray(rgba_img.convert("RGBA"), dtype=np.uint16)
    r = (arr[:, :, 0] >> 4) & 0xF
    g = (arr[:, :, 1] >> 4) & 0xF
    b = (arr[:, :, 2] >> 4) & 0xF
    a = (arr[:, :, 3] >> 4) & 0xF
    packed = (r | (g << 4) | (b << 8) | (a << 12)).astype("<u2")
    return packed.tobytes()


def encode_rgba5551(rgba_img: Image.Image) -> bytes:
    """Encode RGBA8888 image into little-endian 16-bit ABGR1555 (GU_PSM_5551)."""
    arr = np.asarray(rgba_img.convert("RGBA"), dtype=np.uint16)
    r = (arr[:, :, 0] >> 3) & 0x1F
    g = (arr[:, :, 1] >> 3) & 0x1F
    b = (arr[:, :, 2] >> 3) & 0x1F
    a = (arr[:, :, 3] >> 7) & 0x1
    packed = (r | (g << 5) | (b << 10) | (a << 15)).astype("<u2")
    return packed.tobytes()


def psp_swizzle(data: bytes, row_bytes: int, height: int) -> bytes:
    """Apply PSP GE hardware texture swizzling (16-byte x 8-row blocks)."""
    if row_bytes % 16 != 0 or height % 8 != 0:
        raise ValueError(
            f"Swizzle requires row_bytes%16==0 and height%8==0; got {row_bytes}x{height}"
        )
    if len(data) != row_bytes * height:
        raise ValueError(
            f"Swizzle input size mismatch: {len(data)} != {row_bytes * height}"
        )
    arr = np.frombuffer(data, dtype=np.uint8).reshape(height // 8, 8, row_bytes // 16, 16)
    return arr.transpose(0, 2, 1, 3).reshape(-1).tobytes()


def psp_unswizzle(data: bytes, row_bytes: int, height: int) -> bytes:
    """Reverse PSP GE hardware texture swizzling back to linear scanlines."""
    if row_bytes % 16 != 0 or height % 8 != 0:
        raise ValueError(
            f"Unswizzle requires row_bytes%16==0 and height%8==0; got {row_bytes}x{height}"
        )
    if len(data) != row_bytes * height:
        raise ValueError(
            f"Unswizzle input size mismatch: {len(data)} != {row_bytes * height}"
        )
    arr = np.frombuffer(data, dtype=np.uint8).reshape(height // 8, row_bytes // 16, 8, 16)
    return arr.transpose(0, 2, 1, 3).reshape(-1).tobytes()


def _row_bytes_for_psm(width: int, psm: int) -> int:
    if psm == GU_PSM_T4:
        return width // 2
    if psm == GU_PSM_T8:
        return width
    if psm in (GU_PSM_4444, GU_PSM_5551):
        return width * 2
    raise ValueError(f"Unsupported PSM: {psm}")


def pack_psptex(
    tile: BakedTile,
    resource_id: int,
    prefer_clut: bool = True,
) -> tuple[bytes, dict]:
    """Encode a POT tile into swizzled ``.psptex`` bytes and metrics."""
    w, h = tile.pot_w, tile.pot_h
    if not is_power_of_two(w) or not is_power_of_two(h) or w > 512 or h > 512:
        raise ValueError(f"Tile must be POT <= 512x512, got {w}x{h}")

    if prefer_clut:
        unique_colors = tile.image.getcolors(maxcolors=17)
        if unique_colors is not None and len(unique_colors) <= 16 and (w // 2) % 16 == 0:
            psm = GU_PSM_T4
            linear_px, clut = quantize_clut4(tile.image)
            clut_count = 16
        else:
            psm = GU_PSM_T8
            linear_px, clut = quantize_clut8(tile.image)
            clut_count = 256
    else:
        psm = GU_PSM_4444
        linear_px = encode_rgba4444(tile.image)
        clut = b""
        clut_count = 0

    row_bytes = _row_bytes_for_psm(w, psm)
    swizzled_px = psp_swizzle(linear_px, row_bytes, h)

    header = struct.pack(
        PSPTEX_HEADER_FMT,
        PSPTEX_MAGIC,
        PSPTEX_VERSION,
        w,
        h,
        tile.orig_w,
        tile.orig_h,
        tile.tile_col,
        tile.tile_row,
        psm,
        1,
        clut_count,
        resource_id,
        len(clut),
        len(swizzled_px),
    )
    blob = header + clut + swizzled_px
    raw_rgba_bytes = w * h * 4
    pixel_reduction_pct = round((1.0 - (len(swizzled_px) / raw_rgba_bytes)) * 100.0, 2)
    total_reduction_pct = round((1.0 - (len(blob) / raw_rgba_bytes)) * 100.0, 2)
    metrics = {
        "resource_id": f"0x{resource_id:08X}",
        "tile_col": tile.tile_col,
        "tile_row": tile.tile_row,
        "x_offset": tile.x_offset,
        "y_offset": tile.y_offset,
        "orig_w": tile.orig_w,
        "orig_h": tile.orig_h,
        "pot_w": w,
        "pot_h": h,
        "psm": psm,
        "swizzled": True,
        "clut_count": clut_count,
        "clut_bytes": len(clut),
        "pixel_bytes": len(swizzled_px),
        "total_bytes": len(blob),
        "raw_rgba8888_bytes": raw_rgba_bytes,
        "pixel_reduction_pct": pixel_reduction_pct,
        "total_reduction_pct": total_reduction_pct,
    }
    return blob, metrics


def unpack_psptex(blob: bytes) -> dict:
    """Decode and unswizzle a ``.psptex`` binary blob for verification."""
    hdr_size = struct.calcsize(PSPTEX_HEADER_FMT)
    if len(blob) < hdr_size:
        raise ValueError("PSPTEX blob too small")
    (
        magic,
        version,
        w,
        h,
        orig_w,
        orig_h,
        tile_col,
        tile_row,
        psm,
        swizzled,
        clut_count,
        resource_id,
        clut_len,
        px_len,
    ) = struct.unpack_from(PSPTEX_HEADER_FMT, blob, 0)
    if magic != PSPTEX_MAGIC or version != PSPTEX_VERSION:
        raise ValueError(f"Invalid PSPTEX header: magic={magic!r}, version={version}")
    if len(blob) != hdr_size + clut_len + px_len:
        raise ValueError("PSPTEX payload length mismatch")

    clut = blob[hdr_size : hdr_size + clut_len]
    px = blob[hdr_size + clut_len :]
    row_bytes = _row_bytes_for_psm(w, psm)
    linear_px = psp_unswizzle(px, row_bytes, h) if swizzled else px
    return {
        "width": w,
        "height": h,
        "orig_w": orig_w,
        "orig_h": orig_h,
        "tile_col": tile_col,
        "tile_row": tile_row,
        "psm": psm,
        "swizzled": bool(swizzled),
        "clut_count": clut_count,
        "resource_id": resource_id,
        "clut": clut,
        "linear_pixels": linear_px,
    }


def pack_pspanim(
    anim_id: int,
    texture_id: int,
    duration_s: float,
    pivot_x: float,
    pivot_y: float,
    frames: list[dict],
) -> bytes:
    """Encode decoded Onyx animation keyframes into compact ``.pspanim`` binary."""
    header = struct.pack(
        PSPANIM_HEADER_FMT,
        PSPANIM_MAGIC,
        PSPANIM_VERSION,
        len(frames),
        anim_id,
        texture_id,
        float(duration_s),
        float(pivot_x),
        float(pivot_y),
    )
    frame_bytes = b"".join(
        struct.pack(
            PSPANIM_FRAME_FMT,
            float(f["time_s"]),
            int(f["tex_x"]),
            int(f["tex_y"]),
            int(f["tex_w"]),
            int(f["tex_h"]),
            int(f["off_x"]),
            int(f["off_y"]),
        )
        for f in frames
    )
    return header + frame_bytes


def unpack_pspanim(blob: bytes) -> dict:
    """Decode a ``.pspanim`` binary clip for verification."""
    hdr_sz = struct.calcsize(PSPANIM_HEADER_FMT)
    frm_sz = struct.calcsize(PSPANIM_FRAME_FMT)
    if len(blob) < hdr_sz:
        raise ValueError("PSPANIM blob too small")
    magic, version, frame_count, anim_id, tex_id, dur, px, py = struct.unpack_from(
        PSPANIM_HEADER_FMT, blob, 0
    )
    if magic != PSPANIM_MAGIC or version != PSPANIM_VERSION:
        raise ValueError(f"Invalid PSPANIM header: magic={magic!r}, version={version}")
    if len(blob) != hdr_sz + frame_count * frm_sz:
        raise ValueError("PSPANIM length mismatch")

    frames = []
    for i in range(frame_count):
        t_s, tx, ty, tw, th, ox, oy = struct.unpack_from(
            PSPANIM_FRAME_FMT, blob, hdr_sz + i * frm_sz
        )
        frames.append(
            {
                "time_s": round(float(t_s), 5),
                "tex_x": tx,
                "tex_y": ty,
                "tex_w": tw,
                "tex_h": th,
                "off_x": ox,
                "off_y": oy,
            }
        )
    return {
        "anim_id": anim_id,
        "texture_id": tex_id,
        "duration_s": round(float(dur), 5),
        "pivot_x": round(float(px), 3),
        "pivot_y": round(float(py), 3),
        "frames": frames,
    }


def bake_audio_stream(
    wav_path: Path,
    out_path: Path,
    sample_rate: int = 22050,
    channels: int = 2,
) -> dict:
    """Transcode extracted WAV into lightweight 22.05 kHz streaming audio via ffmpeg."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg executable not found in PATH")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(wav_path),
        "-ar",
        str(sample_rate),
        "-ac",
        str(channels),
    ]
    if out_path.suffix.lower() == ".ogg":
        cmd.extend(["-c:a", "libvorbis", "-q:a", "3"])
    else:
        cmd.extend(["-c:a", "pcm_s16le"])
    cmd.append(str(out_path))

    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {wav_path.name}: {res.stderr.strip()}")

    src_size = wav_path.stat().st_size
    dst_size = out_path.stat().st_size
    return {
        "source_wav": wav_path.name,
        "baked_audio": str(out_path),
        "sample_rate": sample_rate,
        "channels": channels,
        "source_bytes": src_size,
        "baked_bytes": dst_size,
        "streaming_ram_buffer_bytes": PSP_AUDIO_RING_BUFFER_BYTES,
    }


def bake_localization(bof_json_path: Path, out_path: Path) -> dict:
    """Pack decoded localization JSON into a compact UTF-8 ``.psploc`` binary."""
    data = json.loads(bof_json_path.read_text(encoding="utf-8"))
    texts = data.get("texts", [])
    out_path.parent.mkdir(parents=True, exist_ok=True)

    blob = bytearray()
    records = []
    for item in texts:
        key_b = item["key"].encode("utf-8")
        text_b = item["text"].encode("utf-8")
        key_off = len(blob)
        blob.extend(key_b)
        blob.append(0)
        text_off = len(blob)
        blob.extend(text_b)
        blob.append(0)
        records.append((int(item["numeric_id"]), key_off, len(key_b), text_off, len(text_b)))

    header = struct.pack("<4sIII", PSPLOC_MAGIC, PSPLOC_VERSION, len(records), len(blob))
    table = b"".join(struct.pack("<5I", *rec) for rec in records)
    payload = header + table + bytes(blob)
    out_path.write_bytes(payload)
    return {
        "source_json": str(bof_json_path),
        "baked_psploc": str(out_path),
        "entry_count": len(records),
        "total_bytes": len(payload),
    }


def read_psploc(psploc_path: Path) -> list[dict]:
    """Read back entries from a ``.psploc`` compact binary file."""
    data = psploc_path.read_bytes()
    magic, version, count, blob_len = struct.unpack_from("<4sIII", data, 0)
    if magic != PSPLOC_MAGIC or version != PSPLOC_VERSION:
        raise ValueError("Invalid PSPLOC header")
    table_start = 16
    blob_start = table_start + count * 20
    blob = data[blob_start : blob_start + blob_len]
    out = []
    for i in range(count):
        numeric_id, k_off, k_len, t_off, t_len = struct.unpack_from(
            "<5I", data, table_start + i * 20
        )
        out.append(
            {
                "numeric_id": numeric_id,
                "key": blob[k_off : k_off + k_len].decode("utf-8"),
                "text": blob[t_off : t_off + t_len].decode("utf-8"),
            }
        )
    return out


def bake_assets(extracted_dir: Path, baked_dir: Path) -> dict:
    """Bake extracted Scott Pilgrim textures, `.pspanim` clips, audio, and localization for PSP."""
    tex_out = baked_dir / "textures"
    anim_out = baked_dir / "animations"
    aud_out = baked_dir / "audio"
    loc_out = baked_dir / "localization"
    for d in (tex_out, anim_out, aud_out, loc_out):
        d.mkdir(parents=True, exist_ok=True)

    # Load role mappings if curated pack manifest exists
    role_map_path = extracted_dir / "scott_pack_manifest.json"
    role_map = (
        json.loads(role_map_path.read_text(encoding="utf-8"))
        if role_map_path.exists()
        else {"textures": {}, "animations": {}}
    )
    tex_id_to_roles: dict[int, list[str]] = {}
    for role, hex_id in role_map.get("textures", {}).items():
        tex_id_to_roles.setdefault(int(hex_id, 16), []).append(role)

    baked_textures = []
    total_tex_ram = 0
    for png in sorted((extracted_dir / "textures").glob("*.png")):
        rid = int(png.stem, 16)
        with Image.open(png) as img:
            tiles = tile_image_for_psp(img, max_dim=PSP_MAX_TEX_DIM)
            for tile in tiles:
                blob, metrics = pack_psptex(tile, resource_id=rid, prefer_clut=True)
                out_name = f"0x{rid:08X}_c{tile.tile_col}_r{tile.tile_row}.psptex"
                out_file = tex_out / out_name
                out_file.write_bytes(blob)
                metrics["file"] = str(out_file)
                baked_textures.append(metrics)
                total_tex_ram += len(blob)

                # Write named role alias (e.g., player_idle.psptex, stage1_bg.psptex) for tile (0,0)
                if tile.tile_col == 0 and tile.tile_row == 0 and rid in tex_id_to_roles:
                    for role in tex_id_to_roles[rid]:
                        role_file = tex_out / f"{role}.psptex"
                        role_file.write_bytes(blob)

    baked_animations = []
    total_anim_ram = 0
    for role, info in role_map.get("animations", {}).items():
        frames = info.get("frames", [])
        if not frames:
            continue
        blob = pack_pspanim(
            anim_id=int(info["anim_id"], 16),
            texture_id=int(info["texture_id"], 16),
            duration_s=info["duration_s"],
            pivot_x=info["pivot_x"],
            pivot_y=info["pivot_y"],
            frames=frames,
        )
        out_anim = anim_out / f"{role}.pspanim"
        out_anim.write_bytes(blob)
        total_anim_ram += len(blob)
        baked_animations.append(
            {
                "role": role,
                "anim_id": info["anim_id"],
                "texture_id": info["texture_id"],
                "frame_count": len(frames),
                "duration_s": info["duration_s"],
                "file": str(out_anim),
            }
        )

    baked_audio = []
    for wav in sorted((extracted_dir / "audio").glob("*.wav")):
        out_wav = aud_out / wav.name
        baked_audio.append(bake_audio_stream(wav, out_wav, sample_rate=22050, channels=2))

    loc_info = None
    spanish_json = extracted_dir / "localization" / "Spanish.json"
    if spanish_json.exists():
        loc_info = bake_localization(spanish_json, loc_out / "Spanish.psploc")

    estimated_runtime_ram = (
        1_572_864
        + total_tex_ram
        + total_anim_ram
        + (loc_info["total_bytes"] if loc_info else 0)
        + PSP_AUDIO_RING_BUFFER_BYTES
    )
    max_single_tex = max((m["total_bytes"] for m in baked_textures), default=0)
    estimated_vram = 557_056 + 278_528 + max_single_tex

    manifest = {
        "textures_count": len(baked_textures),
        "animations_count": len(baked_animations),
        "audio_count": len(baked_audio),
        "localization": loc_info,
        "total_baked_texture_bytes": total_tex_ram,
        "total_baked_anim_bytes": total_anim_ram,
        "estimated_runtime_ram_bytes": estimated_runtime_ram,
        "estimated_vram_bytes": estimated_vram,
        "within_ram_budget_24mb": estimated_runtime_ram < PSP_RAM_BUDGET_BYTES,
        "within_vram_budget_2mb": estimated_vram < PSP_VRAM_BUDGET_BYTES,
        "textures": baked_textures,
        "animations": baked_animations,
        "audio": baked_audio,
    }
    (baked_dir / "bake_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scott Pilgrim PSP Asset Baker")
    parser.add_argument("--extracted", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    manifest = bake_assets(args.extracted, args.out)
    print(
        f"Baked: tiles={manifest['textures_count']}, "
        f"anims={manifest['animations_count']}, "
        f"audio={manifest['audio_count']}, "
        f"ram_mb={manifest['estimated_runtime_ram_bytes'] / (1024*1024):.2f}, "
        f"vram_mb={manifest['estimated_vram_bytes'] / (1024*1024):.2f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
