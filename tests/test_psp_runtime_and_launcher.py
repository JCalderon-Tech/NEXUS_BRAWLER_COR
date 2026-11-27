"""Phase 3 verification tests for C99 PSP runtime sources, Makefile, and LAUNCHER."""

from __future__ import annotations

from pathlib import Path
import subprocess

import pytest

import LAUNCHER

ROOT = Path(__file__).resolve().parent.parent


def test_c99_domain_compiles_and_passes_host_tests(tmp_path: Path) -> None:
    gcc = LAUNCHER.find_host_gcc()
    assert gcc is not None, "Host gcc compiler required for C99 domain tests"

    exe_path = tmp_path / "test_c_domain.exe"
    cmd = [
        gcc,
        "-std=c99",
        "-O2",
        "-Wall",
        "-Wextra",
        "-finput-charset=UTF-8",
        "-fexec-charset=UTF-8",
        f"-I{ROOT / 'domain'}",
        str(ROOT / "tests" / "test_c_domain.c"),
        str(ROOT / "domain" / "game_logic.c"),
        str(ROOT / "domain" / "asset_formats.c"),
        "-lm",
        "-o",
        str(exe_path),
    ]
    comp = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, check=False)
    assert comp.returncode == 0, f"gcc failed: {comp.stderr}"

    run = subprocess.run([str(exe_path)], cwd=str(ROOT), capture_output=True, text=True, check=False)
    assert run.returncode == 0, f"C99 tests failed: {run.stdout}\n{run.stderr}"
    assert "ALL C99 DOMAIN TESTS PASSED!" in run.stdout


def test_pspsdk_sources_and_makefile_structure() -> None:
    required = [
        ROOT / "Makefile",
        ROOT / "domain" / "game_types.h",
        ROOT / "domain" / "game_logic.c",
        ROOT / "domain" / "asset_formats.c",
        ROOT / "infrastructure" / "psp" / "psp_platform.c",
        ROOT / "infrastructure" / "psp" / "psp_render.c",
        ROOT / "infrastructure" / "psp" / "psp_audio.c",
        ROOT / "presentation" / "psp_game_view.c",
        ROOT / "presentation" / "main_psp.c",
    ]
    for path in required:
        assert path.exists(), f"Missing PSP port file: {path}"

    makefile_txt = (ROOT / "Makefile").read_text(encoding="utf-8")
    for flag in ("EBOOT.PBP", "-lpspgu", "-lpspaudio", "-lpspctrl", "-lpspdisplay"):
        assert flag in makefile_txt

    plat_txt = (ROOT / "infrastructure" / "psp" / "psp_platform.c").read_text(encoding="utf-8")
    assert "sceCtrlReadBufferPositive" in plat_txt
    assert "ms0:/PSP/SAVEDATA/" in (ROOT / "infrastructure" / "psp" / "psp_platform.h").read_text(encoding="utf-8")

    render_txt = (ROOT / "infrastructure" / "psp" / "psp_render.c").read_text(encoding="utf-8")
    assert "sceGuInit" in render_txt
    assert "sceDisplayWaitVblankStart" in render_txt

    audio_txt = (ROOT / "infrastructure" / "psp" / "psp_audio.c").read_text(encoding="utf-8")
    assert "sceAudioChReserve" in audio_txt
    assert "sceAudioOutputBlocking" in audio_txt

    # Ensure zero DirectX or Uplay dependencies leaked into C99 PSP runtime
    for path in required:
        txt = path.read_text(encoding="utf-8").lower()
        assert "uplay" not in txt
        assert "d3d11" not in txt
        assert "directx" not in txt


@pytest.mark.skipif(not (ROOT / "baked").exists(), reason="Requires local baked assets")
def test_launcher_pipeline_stages_ms0_cleanly(tmp_path: Path) -> None:
    # Copy baked/ into tmp_path so LAUNCHER stages ms0/ cleanly in isolation
    baked_dst = tmp_path / "baked"
    import shutil
    shutil.copytree(ROOT / "baked", baked_dst)

    rc = LAUNCHER.main(
        [
            "--mode",
            "psp-pipeline",
            "--stages",
            "backup,build",
            "--root",
            str(tmp_path),
        ]
    )
    assert rc == 0
    ms0_dir = tmp_path / "dist" / "ms0" / "PSP" / "GAME" / "NEXUS_BRAWLER"
    assert (ms0_dir / "localization" / "Spanish.psploc").exists()
    assert (ms0_dir / "textures" / "player_idle.psptex").exists()
    assert (ms0_dir / "textures" / "title_logo.psptex").exists()
    assert (ms0_dir / "animations" / "player_idle.pspanim").exists()
    assert (tmp_path / "dist" / "ms0" / "PSP" / "SAVEDATA" / "NXBR00001").is_dir()
