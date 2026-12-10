#!/bin/sh
set -eu
cd "$(dirname "$0")"
object=$(mktemp)
trap 'rm -f "$object"' EXIT
as --32 -o "$object" am21dos.s
ld -m elf_i386 -Ttext 0x100 --oformat binary -o AM21DOS.COM "$object"
