# Radxa ZERO 3W 无线驱动

中文 · [English](README.en.md) · [Русский](README.ru.md)

本目录用于 **Radxa ZERO 3W（RK3566）** 的 Microduck 整卡镜像。按[烧录和第一次使用](../烧录和第一次使用.md)准备系统。Orange Pi Zero 3W 使用全志 A733，请按[香橙派说明](../../orangepi-zero3w/image/README.md)选择镜像。两种板子的镜像不能互刷。

## 解决的问题

断电重启后，主板有时无法自动连接家庭 Wi-Fi，也没有恢复热点。手动连接仍然可用。

[贡献者在 #85 中报告](https://github.com/fanhao375/microduck-replica/pull/85)，一台配备 32 GB eMMC 的 Radxa ZERO 3W 使用 Radxa 5.0 SDIO 驱动和 D80 固件后，可在 Keenetic 路由器的家庭网络中正常联网。新构建的整卡仍需单独验证。

[整卡构建](../README.md)和 [1104 出厂镜像刷新](../refresh1104/README.md)会自动应用修复。已发布的旧镜像不会因此改变。Studio 的普通软件更新不包含内核模块。重刷前请备份个人设置，并保留可启动的旧卡或完整备份。

## 构建

在原构建环境中增加以下依赖，然后执行相应的整卡构建命令。

```sh
sudo apt-get install build-essential gcc-aarch64-linux-gnu binutils-aarch64-linux-gnu kmod util-linux curl ca-certificates xz-utils
```

构建器下载 [Radxa AIC8800 5.0+git20260123.5f7be68d-11](https://github.com/radxa-pkg/aic8800/releases/tag/5.0%2Bgit20260123.5f7be68d-11) 的两个包。离线构建时可将以下文件放在同一目录，在原 sudo 命令中传入 `RADXA_ZERO3W_DEBS=/绝对路径`。两种方式都校验相同的 SHA-256。

- `aic8800-sdio-dkms_5.0+git20260123.5f7be68d-11_all.deb`
- `aic8800-firmware_5.0+git20260123.5f7be68d-11_all.deb`

构建器检查底图的内核、initrd、Module.symvers 和内核配置。使用底图的头文件以非特权用户编译三个模块，更新 D80 固件，移除同名冲突模块，重建模块索引并验证 SDIO 别名。校验或构建失败时停止。文件及摘要见镜像内的 `/usr/share/doc/microduck/镜像清单.txt`。

## 上板验证

```sh
uname -r
for m in aic8800_bsp aic8800_btlpm aic8800_fdrv; do
    cat "/sys/module/$m/srcversion"
done
nmcli device status
journalctl -b -k | grep -iE 'aic8800|fmacfw'
```

预期内核为 `6.1.115-vendor-rk35xx`。按上述顺序，三个模块的 srcversion 为 `934385E524A9842B8FF76FC`、`27982ACC1C0561A149A74AA`、`0A45D552E818F5EE0AA1E91`。在 Studio 连接家庭网络，正常关机后断电再上电，确认无需重新输入密码即可打开 Studio。再检查蓝牙手柄和无家庭网络时的热点恢复。

此修复直接更新底图中的模块和固件，保留原系统的 Debian 包记录和 DKMS 源码。更新内核、重装旧包或重建 DKMS 后请重新核对已加载的模块。
