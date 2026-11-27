# NEXUS_BRAWLER_CORE

Port nativo en C99 / PSPSDK (`EBOOT.PBP` para PlayStation Portable, `480x272` @ 60 FPS, `< 24 MB` RAM) con pipeline maestro en Python (`tools/unpacker.py`, `tools/psp_asset_baker.py`, `LAUNCHER.py`) y compilación automática mediante GitHub Actions (`pspdev/pspdev:latest`).

## Uso rápido

```powershell
# 1. Extraer y hornear assets locales hacia dist/ms0/PSP/GAME/NEXUS_BRAWLER/
python LAUNCHER.py --mode psp-pipeline --stages backup,unpack,bake,test,build

# 2. Compilar EBOOT.PBP localmente (si PSPSDK está en PATH) o descargar artifact CI
make && make deploy-ms0
```
