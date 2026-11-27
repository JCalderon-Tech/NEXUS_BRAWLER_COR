"""Single composition root and entry point for NEXUS_BRAWLER_CORE.

Supports two modes:
- ``--mode psp-pipeline`` (default): backup -> unpack -> bake -> tests -> PSPSDK build/stage -> optional PPSSPP launch.
- ``--mode desktop``: original Python/pygame desktop prototype (also selected automatically when ``--smoke-frames`` is passed without ``--mode``).
"""

from __future__ import annotations

import argparse
from datetime import datetime
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

DEFAULT_ORIGIN_DIR = Path(r"D:\Scott Pilgrim vs The World\Scott Pilgrim vs The World CE")
DEFAULT_PPSSPP_EXE = Path(r"D:\ppsspp_win\PPSSPPWindows64.exe")
MINGW_GCC_FALLBACK = Path(
    r"C:\Users\AUXDOC\AppData\Local\Microsoft\WinGet\Packages"
    r"\BrechtSanders.WinLibs.POSIX.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe"
    r"\mingw64\bin\gcc.exe"
)


def verify_environment() -> None:
    """Validate Python version and required desktop runtime dependencies."""
    if sys.version_info < (3, 10):
        raise RuntimeError(f"Se requiere Python >= 3.10; encontrado {sys.version}")
    try:
        import sqlite3  # noqa: F401
    except ImportError as exc:
        raise RuntimeError("Falta soporte estandar de sqlite3 en este interprete.") from exc
    try:
        import pygame  # noqa: F401
    except ImportError as exc:
        raise RuntimeError(
            "Falta pygame/pygame-ce. Instala dependencias con: python -m pip install -r requirements.txt"
        ) from exc


def find_host_gcc() -> str | None:
    gcc = shutil.which("gcc")
    if gcc:
        return gcc
    if MINGW_GCC_FALLBACK.exists():
        return str(MINGW_GCC_FALLBACK)
    return None


def _log_line(log_file: Path, tag: str, message: str) -> None:
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] [{tag}] {message}"
    print(line)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    with log_file.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def stage_backup(root: Path, log_file: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bk_dir = root / "backups" / f"pipeline_{stamp}"
    bk_dir.mkdir(parents=True, exist_ok=True)
    for rel in ("LAUNCHER.py", "Makefile", "pytest.ini", "SPEC.md"):
        src = root / rel
        if src.exists():
            shutil.copy2(src, bk_dir / rel)
    _log_line(log_file, "BACKUP", f"Respaldo creado en {bk_dir}")
    return bk_dir


def stage_unpack(origin: Path, extracted_dir: Path, log_file: Path) -> dict:
    from tools.unpacker import unpack_project_samples

    if not origin.exists():
        raise FileNotFoundError(f"Directorio origen no encontrado: {origin}")
    manifest = unpack_project_samples(
        origin_dir=origin,
        out_dir=extracted_dir,
        max_textures=12,
        max_animations=12,
        max_audio=4,
    )
    _log_line(
        log_file,
        "UNPACK",
        f"fat={manifest['fat_entries_count']}, textures={manifest['textures_extracted']}, "
        f"animations={manifest['animations_extracted']}, texts={manifest['localization_texts']}, "
        f"audio={manifest['audio_tracks_extracted']}",
    )
    return manifest


def stage_bake(extracted_dir: Path, baked_dir: Path, log_file: Path) -> dict:
    from tools.psp_asset_baker import bake_assets

    manifest = bake_assets(extracted_dir, baked_dir)
    if not manifest["within_ram_budget_24mb"] or not manifest["within_vram_budget_2mb"]:
        raise RuntimeError(
            f"Presupuesto PSP excedido: RAM={manifest['estimated_runtime_ram_bytes']}, "
            f"VRAM={manifest['estimated_vram_bytes']}"
        )
    _log_line(
        log_file,
        "BAKE",
        f"tiles={manifest['textures_count']}, audio={manifest['audio_count']}, "
        f"RAM={manifest['estimated_runtime_ram_bytes'] / (1024*1024):.2f}MB, "
        f"VRAM={manifest['estimated_vram_bytes'] / (1024*1024):.2f}MB",
    )
    return manifest


def stage_tests(root: Path, log_file: Path) -> None:
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "-q"],
        cwd=str(root),
        capture_output=True,
        text=True,
        check=False,
    )
    _log_line(log_file, "PYTEST", res.stdout.strip().splitlines()[-1] if res.stdout.strip() else "done")
    if res.returncode != 0:
        _log_line(log_file, "PYTEST_ERR", res.stderr.strip())
        raise RuntimeError(f"pytest fallo con codigo {res.returncode}")

    gcc = find_host_gcc()
    if gcc:
        exe_out = root / "tests" / "test_c_domain.exe"
        compile_cmd = [
            gcc,
            "-std=c99",
            "-O2",
            "-Wall",
            "-Wextra",
            "-finput-charset=UTF-8",
            "-fexec-charset=UTF-8",
            f"-I{root / 'domain'}",
            str(root / "tests" / "test_c_domain.c"),
            str(root / "domain" / "game_logic.c"),
            str(root / "domain" / "asset_formats.c"),
            "-lm",
            "-o",
            str(exe_out),
        ]
        c_res = subprocess.run(compile_cmd, cwd=str(root), capture_output=True, text=True, check=False)
        if c_res.returncode != 0:
            raise RuntimeError(f"Compilacion C99 fallo: {c_res.stderr}")
        r_res = subprocess.run([str(exe_out)], cwd=str(root), capture_output=True, text=True, check=False)
        if r_res.returncode != 0:
            raise RuntimeError(f"Tests C99 fallaron: {r_res.stdout}\n{r_res.stderr}")
        _log_line(log_file, "C99_TEST", r_res.stdout.strip())
    else:
        _log_line(log_file, "C99_TEST", "gcc no detectado; pruebas C99 omitidas.")


def stage_build_and_stage_psp(
    root: Path,
    baked_dir: Path,
    dist_dir: Path,
    require_psp_sdk: bool,
    log_file: Path,
) -> Path | None:
    ms0_game_dir = dist_dir / "ms0" / "PSP" / "GAME" / "NEXUS_BRAWLER"
    ms0_game_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("textures", "animations", "audio", "localization"):
        src_sub = baked_dir / sub
        dst_sub = ms0_game_dir / sub
        if src_sub.exists():
            shutil.copytree(src_sub, dst_sub, dirs_exist_ok=True)
    (dist_dir / "ms0" / "PSP" / "SAVEDATA" / "NXBR00001").mkdir(parents=True, exist_ok=True)
    _log_line(log_file, "STAGE_MS0", f"Assets PSP preparados en {ms0_game_dir}")

    psp_gcc = shutil.which("psp-gcc")
    make_exe = shutil.which("make")
    eboot_path = root / "EBOOT.PBP"

    if psp_gcc and make_exe:
        b_res = subprocess.run([make_exe], cwd=str(root), capture_output=True, text=True, check=False)
        if b_res.returncode != 0:
            raise RuntimeError(f"Fallo compilacion PSPSDK (make): {b_res.stderr or b_res.stdout}")
        if eboot_path.exists():
            shutil.copy2(eboot_path, ms0_game_dir / "EBOOT.PBP")
            _log_line(log_file, "PSP_BUILD", f"EBOOT.PBP compilado y copiado a {ms0_game_dir / 'EBOOT.PBP'}")
            return ms0_game_dir / "EBOOT.PBP"
    else:
        msg = (
            "PSPSDK (psp-gcc / make) no encontrado en PATH. "
            "Para compilar EBOOT.PBP instala pspdev/pspsdk y ejecuta: make && make deploy-ms0 | "
            f"Verificacion en PPSSPP: \"{DEFAULT_PPSSPP_EXE}\" \"{ms0_game_dir / 'EBOOT.PBP'}\""
        )
        _log_line(log_file, "PSP_BUILD", msg)
        if require_psp_sdk:
            raise RuntimeError(msg)
    return eboot_path if eboot_path.exists() else None


def run_psp_pipeline(args: argparse.Namespace) -> int:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = args.root / "logs" / f"psp_pipeline_{stamp}.log"
    stages = [s.strip().lower() for s in args.stages.split(",") if s.strip()]

    extracted_dir = args.root / "extracted"
    baked_dir = args.root / "baked"
    dist_dir = args.root / "dist"

    if "backup" in stages:
        stage_backup(args.root, log_file)
    if "unpack" in stages:
        stage_unpack(args.origin, extracted_dir, log_file)
    if "bake" in stages:
        stage_bake(extracted_dir, baked_dir, log_file)
    if "test" in stages:
        stage_tests(args.root, log_file)

    eboot = None
    if "build" in stages:
        eboot = stage_build_and_stage_psp(
            args.root, baked_dir, dist_dir, args.require_psp_sdk, log_file
        )

    if args.launch_ppsspp:
        ppsspp = args.ppsspp
        if not ppsspp.exists():
            raise FileNotFoundError(f"PPSSPP no encontrado en {ppsspp}")
        if eboot is None or not eboot.exists():
            raise FileNotFoundError("No existe EBOOT.PBP compilado para lanzar en PPSSPP.")
        subprocess.Popen([str(ppsspp), str(eboot)])
        _log_line(log_file, "PPSSPP", f"Lanzado {ppsspp} con {eboot}")

    return 0


def run_desktop_mode(args: argparse.Namespace) -> int:
    verify_environment()

    from nexus_brawler.application.boot_use_case import BootUseCase
    from nexus_brawler.application.campaign_use_case import CampaignUseCase
    from nexus_brawler.application.level_session_use_case import LevelSessionUseCase
    from nexus_brawler.application.network_use_case import NetworkUseCase
    from nexus_brawler.application.settings_use_case import SettingsUseCase
    from nexus_brawler.application.shutdown_use_case import ShutdownUseCase
    from nexus_brawler.domain.state_machine import StateMachine
    from nexus_brawler.domain.states import GameState
    from nexus_brawler.infrastructure.json_backup_service import JsonBackupService
    from nexus_brawler.infrastructure.local_network_adapter import LocalNetworkAdapter
    from nexus_brawler.infrastructure.pygame_audio_adapter import PygameAudioAdapter
    from nexus_brawler.infrastructure.pygame_input_adapter import PygameInputAdapter
    from nexus_brawler.infrastructure.sqlite_repository import SqliteRepository
    from nexus_brawler.infrastructure.timestamp_logger import TimestampLogger
    from nexus_brawler.presentation.app_runner import NexusAppRunner

    data_dir = ROOT_DIR / "data"
    backups_dir = ROOT_DIR / "backups"
    logs_dir = ROOT_DIR / "logs"
    data_dir.mkdir(parents=True, exist_ok=True)
    backups_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    db_path = data_dir / "nexus_brawler.db"
    logger = TimestampLogger(logs_dir)
    repo = SqliteRepository(db_path)
    backup_service = JsonBackupService(backups_dir)
    audio_adapter = PygameAudioAdapter()
    input_adapter = PygameInputAdapter()
    network_adapter = LocalNetworkAdapter()

    boot_result = BootUseCase(repo, backup_service, audio_adapter, logger).execute(
        source_db="data/nexus_brawler.db"
    )
    state_machine = StateMachine(GameState.INTRO)
    settings_uc = SettingsUseCase(boot_result.config, state_machine, repo, audio_adapter, logger)
    campaign_uc = CampaignUseCase(repo, logger)
    level_uc = LevelSessionUseCase(state_machine, campaign_uc, audio_adapter, logger)
    network_uc = NetworkUseCase(state_machine, network_adapter, logger)
    shutdown_uc = ShutdownUseCase(state_machine, repo, audio_adapter, input_adapter, logger)

    exit_code = 0
    try:
        input_adapter.initialize()
        runner = NexusAppRunner(
            state_machine=state_machine,
            settings_uc=settings_uc,
            campaign_uc=campaign_uc,
            level_uc=level_uc,
            network_uc=network_uc,
            audio_port=audio_adapter,
            input_port=input_adapter,
            logger=logger,
            raw_event_hook=input_adapter.handle_pygame_event,
        )
        exit_code = runner.run(max_frames=args.smoke_frames)
    except Exception as exc:  # pragma: no cover - runtime safety net
        exit_code = 1
        logger.log("ERROR", "LAUNCHER", f"Error no controlado en ejecucion: {exc}")
        raise
    finally:
        shutdown_uc.execute(boot_result.config, boot_result.session_id, exit_code=exit_code)

    return exit_code


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="NEXUS_BRAWLER_CORE Master Launcher")
    parser.add_argument(
        "--mode",
        choices=("psp-pipeline", "desktop"),
        default=None,
        help="Modo de ejecucion: pipeline PSP completo o prototipo desktop.",
    )
    parser.add_argument(
        "--stages",
        default="backup,unpack,bake,test,build",
        help="Etapas del pipeline PSP separadas por coma.",
    )
    parser.add_argument("--origin", type=Path, default=DEFAULT_ORIGIN_DIR)
    parser.add_argument("--root", type=Path, default=ROOT_DIR)
    parser.add_argument("--ppsspp", type=Path, default=DEFAULT_PPSSPP_EXE)
    parser.add_argument("--require-psp-sdk", action="store_true")
    parser.add_argument("--launch-ppsspp", action="store_true")
    parser.add_argument(
        "--smoke-frames",
        type=int,
        default=None,
        help="Ejecuta N frames en modo desktop y cierra limpiamente.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    mode = args.mode
    if mode is None:
        mode = "desktop" if args.smoke_frames is not None else "psp-pipeline"
    if mode == "desktop":
        return run_desktop_mode(args)
    return run_psp_pipeline(args)


if __name__ == "__main__":
    raise SystemExit(main())
