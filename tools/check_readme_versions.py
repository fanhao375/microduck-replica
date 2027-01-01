"""Read-only cross-check of public ZERO 3W release references and optional BOM copies."""

import argparse
import json
from pathlib import Path
import re
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
REPO = "fanhao375/microduck-replica"
RELEASES = f"https://github.com/{REPO}/releases"
IMAGE = "microduck-replica-image-20261104"
HOMES = ("README.md", "README.en.md", "README.ru.md")


def download(url):
    with urlopen(url, timeout=25) as response:
        return json.load(response)


def latest_stable():
    versions = []
    page = 1
    while True:
        batch = download(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}")
        for release in batch:
            match = re.fullmatch(r"microduck-software-v(\d+\.\d+\.\d+)", release["tag_name"])
            if match and not release["draft"] and not release["prerelease"]:
                versions.append(match[1])
        if len(batch) < 100:
            break
        page += 1
    if not versions:
        raise ValueError("找不到公开正式软件标签")
    return max(versions, key=lambda v: tuple(map(int, v.split("."))))


def check_docs(stable, build):
    software = f"{RELEASES}/tag/microduck-software-v{stable}"
    image = f"{RELEASES}/tag/{IMAGE}"
    installed = build["software_version"]
    driver = build["factory_controller"]["build"].split("-")[-1]
    for name in HOMES:
        rows = [s for s in (ROOT / name).read_text("utf-8-sig").splitlines() if s.startswith("|")]
        if not any(f"[Studio {stable}]({software})" in row for row in rows):
            yield f"{name} 请核对正式版表格和链接 {stable}"
        if not any(f"]({image})" in row and f"Studio {installed}" in row and driver in row for row in rows):
            yield f"{name} 请核对 1104 镜像链接和预装版本 {installed} / {driver}"
    for name in ("docs/历史更新.md", "docs/update-history.en.md", "software/README.md",
                 "software/studio/README.md", "software/image/README.md"):
        if f"]({software})" not in (ROOT / name).read_text("utf-8-sig"):
            yield f"{name} 缺少正式版链接 {stable}"


def check_bom(cad):
    # The main repository also retains historical spreadsheets.
    text = (ROOT / "BOM/README.md").read_text("utf-8-sig")
    if text != (cad / "BOM/README.md").read_text("utf-8-sig"):
        yield "两仓的 BOM/README.md 不一致"
    books = re.findall(r"\]\(([^/\\)]+\.xlsx)\)", text)
    if not books:
        yield "BOM/README.md 缺少本地工作簿链接"
    for book in books:
        if (ROOT / "BOM" / book).read_bytes() != (cad / "BOM" / book).read_bytes():
            yield f"两仓的 {book} 不一致"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cad", type=Path, help="可选，CAD 仓库根目录")
    args = parser.parse_args()
    try:
        stable = latest_stable()
        build = download(f"{RELEASES}/download/{IMAGE}/1104-build.json")
        print(f"正式软件 {stable}，1104 预装 {build['software_version']}，{build['factory_controller']['build']}")
        problems = list(check_docs(stable, build))
        if args.cad:
            problems.extend(check_bom(args.cad))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"核对未完成，{exc}")
    if problems:
        raise SystemExit("\n".join(problems))
    print("公开版本引用核对通过" + ("，两仓 BOM 一致" if args.cad else ""))


if __name__ == "__main__":
    main()
