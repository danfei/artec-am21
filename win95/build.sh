#!/bin/sh
set -eu
cd "$(dirname "$0")"
i686-w64-mingw32-gcc -std=c99 -Wall -Wextra -Werror -Os -march=i486 \
  -fno-stack-protector -fno-ident -ffreestanding -nostdlib -mwindows \
  -Wl,--entry,_start@0,--major-os-version,4,--minor-os-version,0 \
  -Wl,--major-subsystem-version,4,--minor-subsystem-version,0 \
  -Wl,--disable-dynamicbase,--disable-nxcompat,--no-insert-timestamp -s \
  -o AM21WIN.EXE am21win.c -lkernel32 -luser32
