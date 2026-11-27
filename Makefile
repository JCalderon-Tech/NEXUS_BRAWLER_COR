TARGET = nexus_brawler
OBJS = \
	domain/game_logic.o \
	domain/asset_formats.o \
	infrastructure/psp/psp_platform.o \
	infrastructure/psp/psp_render.o \
	infrastructure/psp/psp_audio.o \
	presentation/psp_game_view.o \
	presentation/main_psp.o

INCDIR = domain infrastructure/psp presentation
CFLAGS = -std=c99 -O2 -G0 -Wall -Wextra -finput-charset=UTF-8 -fexec-charset=UTF-8
CXXFLAGS = $(CFLAGS) -fno-exceptions -fno-rtti
ASFLAGS = $(CFLAGS)

LIBS = -lpspgu -lpspgum -lpspaudio -lpspctrl -lpspdisplay -lpspge -lpspdebug -lm

EXTRA_TARGETS = EBOOT.PBP
PSP_EBOOT_TITLE = Scott Pilgrim vs The World PSP

PSPSDK := $(shell psp-config --pspsdk-path 2>/dev/null)
ifneq ($(strip $(PSPSDK)),)
include $(PSPSDK)/lib/build.mak
else
all:
	@echo "PSPSDK not found in PATH. Install pspdev (psp-gcc / psp-config) to build EBOOT.PBP."
	@exit 1
endif

.PHONY: host-test deploy-ms0

host-test:
	gcc -std=c99 -O2 -Wall -Wextra -finput-charset=UTF-8 -fexec-charset=UTF-8 \
		-Idomain tests/test_c_domain.c domain/game_logic.c domain/asset_formats.c \
		-lm -o tests/test_c_domain.exe
	tests/test_c_domain.exe

deploy-ms0: EBOOT.PBP
	mkdir -p dist/ms0/PSP/GAME/NEXUS_BRAWLER
	cp EBOOT.PBP dist/ms0/PSP/GAME/NEXUS_BRAWLER/
	cp -r baked/* dist/ms0/PSP/GAME/NEXUS_BRAWLER/
