"""Maintain the fixed public 1104 image download using the authenticated GitHub CLI."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import factory_policies

REPO = "fanhao375/microduck-replica"
API = "repos/" + REPO + "/releases"
IMAGE_TAG = "microduck-replica-image-20261104"
PREFIX = "microduck-software-v"
IMAGE = "microduck-replica-20261104.img.xz"
SIDECAR = IMAGE + ".sha256"
BUILD = "1104-build.json"
SUMS = "SHA256SUMS.txt"
NAMES = (IMAGE, SIDECAR, BUILD, SUMS)
SDIO_FILES = {f"usr/lib/modules/6.1.115-vendor-rk35xx/updates/dkms/aic8800_{m}_sdio.ko"
              for m in ("bsp", "btlpm", "fdrv")}
SDIO_FILES.add("usr/lib/firmware/aic8800_fw/SDIO/aic8800D80/fmacfw_8800d80_u02.bin")
BASE = "factory-1104-source.xz"
BASE_HASH = "f9970ec551bcddbeeae9748b0ce38f36450fa1497618c07920723849f975aa78"
PREP_HASH = "41c5988ea4f711b106743b9538ff6fea221841aae06105ade00853c194279f07"
HEALTH_HASH = "c818c91380c81f4a1abb2c8c03c49eb09a561af21b86ffffedf73a97a43d528f"
PENDING_SOURCE = "**源码待公开**"
VERSION = r"(?:0|[1-9][0-9]{0,8})(?:\.(?:0|[1-9][0-9]{0,8})){2}"
MARKER = re.compile(r"<!-- refresh1104 version=(" + VERSION + r") package=([a-f0-9]{64}) sums=([a-f0-9]{64}) -->")
OBSOLETE = {"README.txt", "update-summary.txt", "runtime-provenance.json", "validation-report.json",
            "microduck-replica-20261104-manifest.txt", "microduck-replica-20261104-verification.json",
            "microduck-replica-20261104-software-components.json"}
CONTROLLER_PINS = {
    "ROBOTD_BUILD": "replica-0232-feetech-control.69",
    **dict.fromkeys(("ROBOTD_SOURCE", "PADD_SOURCE", "MEDIAD_SOURCE"), "79e1cb804a18683d3c34d9648b591c65b9d5aa72"),
    **dict.fromkeys(("AUTOD_SOURCE", "MAPD_SOURCE", "TOFD_SOURCE", "BTD_SOURCE"), "7eb719bde9520b80b6d58bcd35ba103717db5986"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def gh(*arguments, data=None):
    return subprocess.run(["gh", *map(str, arguments)], input=data, stdout=subprocess.PIPE, check=True).stdout


def api(path, method="GET", fields=None):
    args = ["api", "--hostname", "github.com", "--method", method, path]
    if fields is None:
        raw = gh(*args)
    else:
        raw = gh(*args, "--input", "-", data=json.dumps(fields).encode())
    return json.loads(raw) if raw.strip() else None


def pages(path):
    return [row for page in json.loads(gh("api", "--hostname", "github.com", "--paginate", "--slurp", path))
            for row in page]


def version_key(version):
    require(re.fullmatch(VERSION, version), "Expected a stable three-part software version")
    return tuple(map(int, version.split(".")))


def newest(releases):
    choices = (r for r in releases if not r["draft"] and not r["prerelease"] and r["published_at"]
               and re.fullmatch(PREFIX + VERSION, r["tag_name"]))
    return max(choices, key=lambda r: version_key(r["tag_name"][len(PREFIX):]), default=None)


def asset_hash(asset):
    digest = asset.get("digest") or ""
    require(asset["state"] == "uploaded" and asset["size"] > 0 and re.fullmatch(r"sha256:[0-9a-f]{64}", digest),
            f"Missing GitHub SHA-256 or incomplete upload: {asset['name']}")
    return digest[7:]


def stable(expected=None):
    release = newest(pages(API + "?per_page=100"))
    require(release, "No published stable software release")
    version = release["tag_name"][len(PREFIX):]
    require(expected is None or expected == version, f"Newest public stable software is {version}, requested {expected}")
    name = version + ".software-update.tar"
    assets = [a for a in release["assets"] if a["name"] == name]
    require(len(assets) == 1, f"The stable release must contain {name}")
    return version, asset_hash(assets[0])


def target():
    release = api(API + "/tags/" + IMAGE_TAG)
    require(not release["draft"] and not release["prerelease"] and release["published_at"]
            and not release.get("immutable"), "1104 must be a published, editable stable release")
    assets = {a["name"]: a for a in pages(f"{API}/{release['id']}/assets?per_page=100")}
    require(BASE in assets and asset_hash(assets[BASE]) == BASE_HASH, "The pinned factory source is missing or changed")
    require(not (assets.keys() & OBSOLETE), "Archive the obsolete original factory records before the first promotion")
    return release, assets


def owned_temporary(name):
    pattern = r"refresh1104-(?:stage-[0-9a-f]{64}|prev-[0-9]+)-(" + "|".join(map(re.escape, NAMES)) + r")\.tmp"
    return re.fullmatch(pattern, name) is not None


def others(assets):
    fixed = {}
    for name, asset in assets.items():
        if name in NAMES or owned_temporary(name):
            continue
        require(not re.search(r"[\\\x00-\x1f\x7f/]", name), f"Unsafe checksum filename: {name!r}")
        fixed[name] = asset_hash(asset)
    return fixed


def checksum_file(digests):
    return "".join(f"{digests[name]}  {name}\n" for name in sorted(digests)).encode("utf-8")


def file_hash(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(out, version, package):
    for name in (IMAGE, SIDECAR, BUILD):
        path = out / name
        require(not path.is_symlink() and path.is_file(), f"Missing regular output file: {name}")
    require((out / BUILD).stat().st_size <= 4_000_000 and (out / SIDECAR).stat().st_size <= 4096,
            "Unexpected output metadata size")
    require((out / IMAGE).stat().st_size > 0, "Empty factory image")
    digests = {name: file_hash(out / name) for name in (IMAGE, SIDECAR, BUILD)}
    record = json.loads((out / BUILD).read_bytes())
    fields = {"schema": 1, "base_version": "1104", "software_version": version, "base_sha256": BASE_HASH,
              "package_sha256": package, "prepare_sha256": PREP_HASH, "image_sha256": digests[IMAGE],
              "updater_health_sha256": HEALTH_HASH,
              "image_bytes": (out / IMAGE).stat().st_size, "hardware_boot_verified": False,
              "compressed_image_readback": True, "ext4_checked": True, "arm_studio_http": True,
              "stale_browser_revalidation": True}
    for name, value in fields.items():
        require(record.get(name) == value and type(record[name]) is type(value), f"Build record mismatch: {name}")
    require(re.fullmatch(r"[0-9a-f]{40}", record.get("source_revision", "")), "Invalid software source revision")
    policies = record.get("factory_policies")
    require(policies == {"revision": factory_policies.REVISION, "sha256": factory_policies.SHA}
            and not record.get("local_candidate_only"), "Invalid factory policy evidence")
    preload = record.get("factory_controller")
    require(isinstance(preload, dict) and preload.get("build") == CONTROLLER_PINS["ROBOTD_BUILD"]
            and preload.get("targets") == 58 and re.fullmatch(r"[0-9a-f]{64}", preload.get("marker_sha256", "")),
            "Invalid factory controller readback record")
    sdio = record.get("radxa_sdio_sha256")
    require(isinstance(sdio, dict) and set(sdio) == SDIO_FILES
            and all(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in sdio.values()),
            "Invalid Radxa SDIO readback record")
    count = record.get("verified_runtime_files")
    require(type(count) is int and count > 0, "Invalid verified runtime file count")
    require((out / SIDECAR).read_text("ascii").split() == [digests[IMAGE], IMAGE], "Image SHA-256 sidecar mismatch")
    return digests, record["source_revision"]


def marker_and_floor(release, assets, version, package):
    marker = MARKER.search(release.get("body") or "")
    installed = [(marker[1], marker[2])] if marker else []
    for name, asset in assets.items():
        if name == BUILD or (owned_temporary(name) and name.startswith("refresh1104-prev-") and name.endswith("-" + BUILD + ".tmp")):
            require(0 < asset["size"] <= 4_000_000, "Unexpected remote build record size")
            data = gh("api", "--hostname", "github.com", "-H", "Accept: application/octet-stream", f"{API}/assets/{asset['id']}")
            require(hashlib.sha256(data).hexdigest() == asset_hash(asset), "Remote build record digest mismatch")
            record = json.loads(data)
            if name == BUILD and record["software_version"] == version:
                require(record.get("updater_health_sha256") == HEALTH_HASH,
                        "Review the published 1104 updater_health_sha256 before replacing this version")
            installed.append((record["software_version"], record["package_sha256"]))
    for old, old_package in installed:
        require(version_key(version) >= version_key(old), f"Refusing to roll factory software back from {old} to {version}")
        require(old != version or old_package == package, "Stable software package changed under an existing version")
    return marker


def complete(release, assets, version, package):
    marker = marker_and_floor(release, assets, version, package)
    if not marker or marker[1] != version or not all(name in assets for name in NAMES):
        return False
    content = others(assets) | {name: asset_hash(assets[name]) for name in (IMAGE, SIDECAR, BUILD)}
    return marker[3] == asset_hash(assets[SUMS]) == hashlib.sha256(checksum_file(content)).hexdigest()


def cleanup(assets):
    for name, item in assets.items():
        if owned_temporary(name):
            api(f"{API}/assets/{item['id']}", "DELETE")


def controller_bundle(revision):
    # The software package and image workflow can come from different commits.
    path = f"repos/{REPO}/contents/software/studio/deploy/controller_bundle.py?ref={revision}"
    try:
        return gh("api", "--hostname", "github.com", "-H", "Accept: application/vnd.github.raw+json", path)
    except (OSError, subprocess.CalledProcessError):
        return b""


def controller_notes(bundle):
    # Read only literal pins. Never import software from the release into the write-enabled job.
    try:
        tree = ast.parse(bundle.decode("utf-8"))
    except (SyntaxError, UnicodeDecodeError, RecursionError):
        return PENDING_SOURCE
    # Require exactly one direct module-level assignment per reviewed pin.
    targets = {node for node in ast.walk(tree)
               if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
               and node.id != "PENDING_SOURCE" and (node.id.endswith("_SOURCE") or node.id == "ROBOTD_BUILD")}
    pins = {node.targets[0].id: node.value.value for node in tree.body
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and node.targets[0] in targets
            and isinstance(node.value, ast.Constant)}
    if len(pins) != len(targets) or pins != CONTROLLER_PINS:
        return PENDING_SOURCE
    repo = "https://github.com/fanhao375/microduck"
    return f"""[Rust 构建说明]({repo}/blob/534ae3c60e5c99e555118f84c4f90ec71ff108f5/docs/replica-builds.md)

- `robotd`、`padd-feetech`（安装为 `padd`）和 `mediad` 使用 [replica-control.69]({repo}/tree/replica-control.69)（[4d60c300]({repo}/tree/4d60c300c6d271feaafe75aa9b342cae42b4b9fe)）。
- `autod`、`mapd`、`tofd` 和 `btd` 复用 [replica-control.62]({repo}/tree/replica-control.62)（[f7ff66ad8]({repo}/tree/f7ff66ad83be8d29156f8e468d05d3857cb06c77)）。"""


def release_notes(version, package, image_hash, sums_hash, bundle=b""):
    drivers = controller_notes(bundle)
    require(drivers != PENDING_SOURCE, "配套驱动源码待公开或构建来源未核对，暂停更新镜像")
    root = f"https://github.com/{REPO}/releases"
    download = f"{root}/download/{IMAGE_TAG}"
    revision = os.environ.get("GITHUB_SHA", "")
    source = revision if re.fullmatch(r"[0-9a-f]{40}", revision) else "master"
    return f"""**新卡烧录**　Radxa ZERO 3W + 飞特 HD-1910 的 1104 镜像已预装正式软件 **{version}**。下载 [整卡镜像]({download}/{IMAGE}) 和 [同名校验文件]({download}/{SIDECAR})，核对 SHA-256 后烧录到新卡，完成配网、调零和标定。

镜像 SHA-256：`{image_hash}`

**已有 1104 卡**　已经准备过的卡可打开 **Studio → 设置 → 软件更新** 查看说明并确认安装。原版 1104 首次在线升级，请先按 [原卡准备说明]({root}/tag/{PREFIX}2026.11.20) 验签并运行工具，重启一次。[{version} 正式软件说明和离线更新包]({root}/tag/{PREFIX}{version})。这条发布流程只更新下载文件，已经烧录的卡由使用者决定何时安装。

**出厂动作**　普通坐下／站起和轮滑滑行、下蹲、手动起身采用 [Pollen Robotics v12 权重]({factory_policies.SOURCE})。捡东西、普通走路和四个随包动作保持原样。轮滑起身需要在手柄设置中绑定，须安装被动轮。已有卡的模型更新范围以对应版本的软件说明为准。升级到 2027.1.2 时，匹配的 control.69 出厂卡在普通行走模式卸力后会自动更新这四项模型。自定义模型保留。请在「动作」页确认完成后重启。[替换条件和恢复步骤](https://github.com/{REPO}/blob/{PREFIX}2027.1.2/software/studio/V12_UPDATE.md)

本次构建沿用 1104 底图和飞特适配，修复已知的日志配置损坏，更新 [Radxa 无线驱动和固件](https://github.com/radxa-pkg/aic8800/releases/tag/5.0%2Bgit20260123.5f7be68d-11)。普通 Studio 更新不更换无线内核模块。详见 [SDIO 构建脚本和验证说明](https://github.com/{REPO}/tree/{source}/software/image/radxa-zero3w) 和 [1104-build.json]({download}/{BUILD})。新卡启动、断电重连、热点切换和实际运动仍需实机验收。

**更新服务**　新镜像包含 [#74 健康检查修复](https://github.com/{REPO}/blob/{source}/software/updater/health.py)。旧卡的独立更新服务不会随 Studio 升级自动替换。如果重启后看不到版本、更新按钮变灰，请先核对[旧卡适用范围](https://github.com/{REPO}/blob/{source}/software/updater/repair1104/README.md)。

**动作与灯光**　首次启动后，兼容驱动空闲时会尝试补装抖一抖、深蹲、跳跃和倒立，不会自动播放。请先核对手柄映射，十字键左和 L3 可能已绑定倒立和跳跃。J6 灯控默认只预览，关机断电接好灯板后再在「灯」页启用。详见 [灯板说明](https://github.com/{REPO}/tree/{source}/software/studio/deploy/j6)。

**预装配套驱动与源码**　新卡预装飞特 control.69。已有卡升级 Studio 时保留在用驱动，按需在「配套驱动更新」中单独安装。{drivers}

`factory-1104-source.xz` 是维护者重建镜像时使用的原始底图，历史验收记录针对该底图。当前烧卡文件使用上方的整卡镜像链接。完整附件校验见 [SHA256SUMS.txt]({download}/{SUMS})。模型仅供个人非商业复刻，各组件许可见附件。

<!-- refresh1104 version={version} package={package} sums={sums_hash} -->"""


def preserve_app(body, notes):
    # The Android client has its own release cycle. Keep its download and attribution verbatim.
    if "fanduck" not in body.lower():
        return notes
    prefix, boundary, _ = body.partition("**新卡烧录**")
    require(boundary and "fanduck" in prefix.lower() and not MARKER.search(prefix),
            "Unexpected fanduck section, review the image release notes")
    return prefix + notes


def promote(out, version):
    version, package = stable(version)
    local, revision = verify(out, version, package)
    release, assets = target()
    if complete(release, assets, version, package):
        cleanup(assets)
        print(f"1104 already carries {version}")
        return
    keep = others(assets)
    sums_data = checksum_file(keep | local)
    local[SUMS] = hashlib.sha256(sums_data).hexdigest()
    notes = release_notes(version, package, local[IMAGE], local[SUMS], controller_bundle(revision))
    notes = preserve_app(release.get("body") or "", notes)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix="refresh1104-") as temporary:
        temp = Path(temporary)
        staged = {}
        for name in NAMES:
            current = assets.get(name)
            if current and asset_hash(current) == local[name]:
                staged[name] = current
                continue
            stage = f"refresh1104-stage-{local[name]}-{name}.tmp"
            item = assets.get(stage)
            if item and item["state"] == "starter":
                api(f"{API}/assets/{item['id']}", "DELETE")
                item = None
            if not item:
                path = temp / stage
                if name == SUMS:
                    path.write_bytes(sums_data)
                else:
                    try:
                        os.link(out / name, path)
                    except OSError:
                        shutil.copyfile(out / name, path)
                gh("release", "upload", IMAGE_TAG, path, "-R", "github.com/" + REPO)
                _, refreshed = target()
                item = refreshed.get(stage)
            require(item and asset_hash(item) == local[name], f"Staged digest mismatch: {name}")
            staged[name] = item

    # All candidate bytes are present on GitHub before changing the first public filename.
    require(stable(version)[1] == package, "Software release changed during staging")
    release, assets = target()
    marker_and_floor(release, assets, version, package)
    require(others(assets) == keep, "Release attachments changed during staging")
    for name, item in staged.items():
        remote = assets.get(item["name"])
        require(remote and remote["id"] == item["id"] and asset_hash(remote) == local[name],
                f"Verified attachment changed before promotion: {name}")
    for name in NAMES:
        item = staged[name]
        current = assets.get(name)
        if current and current["id"] == item["id"]:
            continue
        if current:
            api(f"{API}/assets/{current['id']}", "PATCH", {"name": f"refresh1104-prev-{current['id']}-{name}.tmp"})
        try:
            renamed = api(f"{API}/assets/{item['id']}", "PATCH", {"name": name})
            require(renamed["name"] == name and asset_hash(renamed) == local[name], f"Promotion mismatch: {name}")
        except Exception:
            # A network failure can hide a successful PATCH. Restore only if the canonical name is free.
            _, fresh = target()
            if current and name not in fresh:
                api(f"{API}/assets/{current['id']}", "PATCH", {"name": name})
            raise

    release, assets = target()
    require(others(assets) == keep and all(asset_hash(assets[n]) == local[n] for n in NAMES),
            "Remote assets changed during promotion")
    title = f"1104 正式镜像 · Radxa ZERO 3W · 预装软件 {version}"
    api(f"{API}/{release['id']}", "PATCH", {"name": title, "body": notes, "make_latest": "true"})
    cleanup(assets)
    release, assets = target()
    require(release["name"] == title and complete(release, assets, version, package), "Final release verification failed")
    print(f"https://github.com/{REPO}/releases/tag/{IMAGE_TAG}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    commands.add_parser("candidate", help="Print the version needing a build; empty output means already current")
    for name in ("check", "promote"):
        command = commands.add_parser(name)
        command.add_argument("--version", required=True)
        command.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    require(os.environ.get("GITHUB_REPOSITORY", REPO) == REPO, "Unexpected repository")
    if args.command == "candidate":
        version, package = stable()
        release, assets = target()
        if not complete(release, assets, version, package) or any(owned_temporary(n) for n in assets):
            print(version)
    elif args.command == "check":
        version, package = stable(args.version)
        verify(args.out, version, package)
        print(f"Verified local factory outputs for {version}")
    else:
        promote(args.out.resolve(), args.version)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"1104 refresh: {error}")
