#!/bin/bash
# Image build hook for the Radxa ZERO 3W / AIC8800D80. Never load host modules.
set -euo pipefail
export LC_ALL=C
kernel=6.1.115-vendor-rk35xx
sdk=5.0+git20260123.5f7be68d-11
modules=(aic8800_bsp aic8800_btlpm aic8800_fdrv)
versions=(934385E524A9842B8FF76FC 27982ACC1C0561A149A74AA 0A45D552E818F5EE0AA1E91)
fw=lib/firmware/aic8800_fw/SDIO/aic8800D80

die() { echo "Radxa ZERO 3W SDIO: $*" >&2; exit 1; }
check_hash() {
    local actual
    actual=$(sha256sum < "$1")
    [[ ${actual%% *} == "$2" ]] || die "unexpected SHA-256 for $1"
}

extract_package() {
    local name="${1}_${sdk}_all.deb" tag=${sdk/+/%2B}
    if [[ -n ${RADXA_ZERO3W_DEBS:-} ]]; then
        cp "$RADXA_ZERO3W_DEBS/$name" "$work/package.deb"
    else
        curl -q --proto '=https' --proto-redir '=https' -fsSL --retry 2 --max-time 180 \
            "https://github.com/radxa-pkg/aic8800/releases/download/$tag/${name/+/%2B}" \
            -o "$work/package.deb"
    fi
    check_hash "$work/package.deb" "$2"
    ar p "$work/package.deb" data.tar.xz | tar -xJ -C "$work" -f -
}

[[ $# == 1 || ( $# == 2 && $2 == --require-zero3w ) ]] || die "expected ROOT [--require-zero3w]"
[[ -d $1 && ! $1 -ef / ]] || die "requires an offline root filesystem"
root=$(cd "$1" && pwd -P)
release="$root/etc/armbian-release"
[[ ! -L $root/etc && ! -L $release ]] || die "unsafe board marker"
if [[ ! -f $release ]] || ! grep -qx 'BOARD=radxa-zero3' "$release"; then
    [[ $# == 1 ]] || die "expected Radxa ZERO 3W board marker for 1104"
    exit 0
fi
grep -qx 'ARCH=arm64' "$release" || die "wrong architecture"
grep -Eq '^[[:space:]]*fdt[[:space:]]+/boot/dtb/rockchip/rk3566-radxa-zero3\.dtb$' \
    "$root/boot/extlinux/extlinux.conf" || die "unexpected boot device tree"
echo "Radxa ZERO 3W: building AIC8800D80 SDIO $sdk"
headers="$root/usr/src/linux-headers-$kernel"
check_hash "$root/boot/vmlinuz-$kernel" 5bc47951cfc7423e6d19f2bb495f96833a3ff64aee97abb536c6b2b141ad7c5a
# The supported initrd contains no AIC modules. Other builds need a separate check.
check_hash "$root/boot/initrd.img-$kernel" e159df7199c6326630397891c82caf2fed1f3ef9a0bcd59cb032faa35a5db614
check_hash "$headers/Module.symvers" f93bd81a511a60fd50c6855b21dddf62358e16aaf16273e161dd2d058d660790
check_hash "$headers/include/generated/autoconf.h" 5ad42d921633488d17d8d5afb4f091499c1db48d90a6177a4a0addec30800b5a
lib="$root/usr/lib/modules/$kernel"
dkms="$lib/updates/dkms"
old="$lib/kernel/drivers/net/wireless/aic8800_sdio"
target="$root/usr/$fw"
config="$root/etc/modprobe.d/aic8800-wireless.conf"
manifest="$root/usr/share/doc/microduck/镜像清单.txt"
[[ $(readlink "$root/lib") == usr/lib ]] || die "expected merged /usr"
grep -qx aic8800_btlpm_sdio "$root/etc/modules-load.d/aic8800-btlpm.conf" || die "missing Bluetooth preload"

for tool in ar gcc make aarch64-linux-gnu-gcc aarch64-linux-gnu-strip modinfo depmod modprobe setpriv; do
    command -v "$tool" >/dev/null || die "missing $tool"
done
[[ -n ${RADXA_ZERO3W_DEBS:-} ]] || command -v curl >/dev/null || die "missing curl"
work=$(mktemp -d /tmp/microduck-sdio.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
extract_package aic8800-sdio-dkms 896bfab2f8e9228b027cf717f88d0fecd3579bc6d0962075490568e63f92f779
extract_package aic8800-firmware b8e6d136ad31ac653d363fc48e5c62c85d7b9009daddfdecec1483eea17ca67a

# Only replace existing regular files in the cloned image.
files=("$config" "$manifest")
for m in "${modules[@]}"; do
    files+=("$dkms/${m}_sdio.ko" "$old/$m/$m.ko")
done
for file in "$work/$fw"/*; do
    files+=("$target/${file##*/}")
done
for file in "${files[@]}" "$lib"/modules.*; do
    [[ -f $file && $(realpath "$file") == "$file" ]] || die "unexpected image path: $file"
done

# Never execute the kernel build scripts from the image as root.
mkdir "$work/build"
cp -R "$headers" "$work/build/headers"
mv "$work/usr/src/aic8800-sdio-$sdk/SDIO/driver_fw/driver/aic8800" "$work/build/"
# Kbuild uses absolute paths. Allow traversal, even if mktemp's 0700 survived extraction.
chown 0:65534 "$work"
chmod 0710 "$work"
chown -R 65534:65534 "$work/build"
(
    cd "$work/build"
    setpriv --reuid=65534 --regid=65534 --clear-groups --no-new-privs env -i PATH=/usr/bin:/bin LC_ALL=C bash -s
) < "$(dirname "$0")/compile.sh"
for i in "${!modules[@]}"; do
    m=${modules[i]}
    file="$work/build/${m}_sdio.ko"
    [[ -f $file && ! -L $file ]] || die "missing $file"
    [[ $(modinfo -F vermagic "$file") == "$kernel SMP mod_unload modversions aarch64"* ]] || die "$m vermagic"
    [[ $(modinfo -F srcversion "$file") == "${versions[i]}" ]] || die "$m srcversion"
done

for m in "${modules[@]}"; do
    cp "$work/build/${m}_sdio.ko" "$dkms/${m}_sdio.ko"
    rm "$old/$m/$m.ko"
done
cp "$work/$fw"/* "$target/"
printf '%s\n' 'options aic8800_fdrv_sdio aicwf_dbg_level=0 custregd=0 ps_on=0' > "$config"
depmod -b "$root" "$kernel"
for m in aic8800_btlpm_sdio aic8800_fdrv_sdio sdio:c07vC8A1d0082; do
    index=$(modprobe -C /dev/null -d "$root" -S "$kernel" --show-depends "$m")
    [[ $index == *updates/dkms/aic8800_bsp_sdio.ko* ]] || die "missing BSP for $m"
    if [[ $m == sdio:* ]]; then m=aic8800_fdrv_sdio; fi
    [[ $index == *"updates/dkms/$m.ko"* ]] || die "incorrect module resolution for $m"
done
(
    cd "$root/usr"
    printf '\nRadxa ZERO 3W / AIC8800D80 SDIO: %s (%s)\n' "$sdk" "$kernel"
    sha256sum lib/modules/"$kernel"/updates/dkms/aic8800*_sdio.ko "$fw"/*
) >> "$manifest"
