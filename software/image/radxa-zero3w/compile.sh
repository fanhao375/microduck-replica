#!/bin/bash
# Called by sdio.sh without privileges in a private build directory.
set -euo pipefail
export ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu-
export KBUILD_BUILD_USER=microduck KBUILD_BUILD_HOST=local
export TMPDIR="$PWD"

# Rebuild the three host utilities shipped as ARM64 executables.
(
    cd headers
    gcc -O2 -o scripts/basic/fixdep scripts/basic/fixdep.c
    gcc -O2 -o scripts/mod/modpost scripts/mod/{modpost,file2alias,sumversion}.c
    gcc -O2 -o scripts/genksyms/genksyms scripts/genksyms/{genksyms,lex.lex,parse.tab}.c
)
# Armbian defines CONFIG_AIC_FW_PATH as a full path. The SDK appends the chip name.
sed -i 's/CONFIG_AIC_FW_PATH/RADXA_SDIO_FW_PATH/g' \
    aic8800/aic8800_bsp/{Makefile,aicsdio.c,aic_bsp_driver.h} aic8800/aic8800_fdrv/Makefile
make -C headers -j4 M="$PWD/aic8800" KCFLAGS="-fmacro-prefix-map=$PWD=/build" \
    RADXA_SDIO_FW_PATH=/lib/firmware/aic8800_fw/SDIO modules
for m in aic8800_bsp aic8800_btlpm aic8800_fdrv; do
    aarch64-linux-gnu-strip --strip-debug -o "${m}_sdio.ko" "aic8800/$m/$m.ko"
done
