# Radxa ZERO 3W Wi-Fi

[中文](README.md) · English · [Русский](README.ru.md)

Use the [ZERO 3W image and setup guide](../烧录和第一次使用.md) for **Radxa ZERO 3W (RK3566)**. The [Orange Pi Zero 3W](../../orangepi-zero3w/image/README.md) uses an Allwinner A733 and a separate image. Check the board label before flashing.

## What changed

After a power cycle, the board sometimes failed to reconnect to the home network or start its hotspot. Joining the network manually worked.

[The contributor reported in #85](https://github.com/fanhao375/microduck-replica/pull/85) that Wi-Fi worked on one Radxa ZERO 3W with 32 GB eMMC and a Keenetic router using the Radxa 5.0 SDIO modules and D80 firmware. Each new image still needs hardware verification.

Both the [image builder](../README.md) and [1104 factory refresh](../refresh1104/README.md) apply the fix automatically. Previously published images retain their original drivers. Regular Studio software updates do not replace kernel modules. Back up your settings and keep a bootable card or complete backup before reflashing.

## Build

Add these dependencies to the Linux image build environment, then follow the existing build instructions.

```sh
sudo apt-get install build-essential gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu kmod util-linux curl ca-certificates xz-utils
```

The builder fetches two packages from [Radxa AIC8800 5.0+git20260123.5f7be68d-11](https://github.com/radxa-pkg/aic8800/releases/tag/5.0%2Bgit20260123.5f7be68d-11). For an offline build, put these files in one directory and pass `RADXA_ZERO3W_DEBS=/absolute/path` after `sudo` in the build command. Both paths verify the same SHA-256 digests.

- `aic8800-sdio-dkms_5.0+git20260123.5f7be68d-11_all.deb`
- `aic8800-firmware_5.0+git20260123.5f7be68d-11_all.deb`

The builder checks the kernel, initrd, Module.symvers and kernel configuration. It builds three modules without root privileges against the image headers, installs the D80 firmware, removes conflicting modules, rebuilds the module index and checks SDIO alias resolution. Any failed check stops the build. The image records file digests in `/usr/share/doc/microduck/镜像清单.txt`.

## Check the board

```sh
uname -r
for m in aic8800_bsp aic8800_btlpm aic8800_fdrv; do
    cat "/sys/module/$m/srcversion"
done
nmcli device status
journalctl -b -k | grep -iE 'aic8800|fmacfw'
```

Expect kernel `6.1.115-vendor-rk35xx` and, in order, `934385E524A9842B8FF76FC`, `27982ACC1C0561A149A74AA` and `0A45D552E818F5EE0AA1E91`. Join the home network in Studio. Shut down, disconnect power, then power up and check that Studio is reachable without entering the password again. Check Bluetooth gamepad pairing and hotspot recovery when the home network is unavailable.

The fix replaces files in the image. Debian package metadata and DKMS sources retain the base versions. Recheck the loaded modules after a kernel upgrade, package reinstall or DKMS rebuild.
