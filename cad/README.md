# CAD 与模型统一到配套仓库

**请到 [fanhao375/microduck-replica-cad](https://github.com/fanhao375/microduck-replica-cad) 下载结构件、装配体、SolidWorks / STEP 源文件和打印工程。**

飞特 HD-1910 的 [SolidWorks 与改动件 STEP 为 v2.2](https://github.com/fanhao375/microduck-replica-cad/releases/tag/v2.2)，[拓竹打印工程为 V3](https://github.com/fanhao375/microduck-replica-cad#飞特-hd-1910-打印资料)（2026-12-29，新增补光灯脸板和镜头座）。两种文件分别编号。原版 XL330 使用 [v1.1](https://github.com/fanhao375/microduck-replica-cad/releases/tag/v1.1)。[打印与轮滑件说明](../print/README.md)

本目录以前的 16 个 STL 是从上游 MJCF 生成的装配预览，未同步最新实物 CAD，已于 2026-09-28 移除。需要追溯时查看 Git 历史；最新文件统一从配套仓库获取。

本仓 `assembly-drawings/` 的分析渲染、训练模型和网页调试模型仍有上游几何，不应作为最新结构件的加工或打印依据。[导出脚本](../scripts/export_assembly_stl.py)仅供上游模型分析，默认输出到被忽略的 `analysis-output/cad-upstream/`。

**English:** CAD assemblies, mechanical parts and print files now have one maintained source: [microduck-replica-cad](https://github.com/fanhao375/microduck-replica-cad). The old upstream assembly-preview STLs were removed from this directory. Simulation and visualization meshes retained elsewhere are not manufacturing files.
