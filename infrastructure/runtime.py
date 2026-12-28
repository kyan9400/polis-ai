"""Собрать минимальную файловую систему с учётом пакетов Debian и их лицензий."""

import shutil
import sys
from pathlib import Path

root = Path("/runtime")
root.mkdir()
(root / "tmp").mkdir(mode=0o1777)
(root / "tmp").chmod(0o1777)
for name in ["lib", "lib64", "bin"]:
    if Path("/" + name).is_symlink():
        (root / name).symlink_to("usr/" + name)
for directory in [
    "usr/local",
    "etc/ssl",
    "etc/fonts",
    "usr/share/zoneinfo",
    "usr/share/ca-certificates",
    "usr/share/poppler",
    "usr/share/tesseract-ocr",
    "usr/share/fonts",
]:
    if Path("/" + directory).exists():
        shutil.copytree("/" + directory, root / directory, symlinks=True)
for path in [
    "etc/passwd",
    "etc/group",
    "etc/nsswitch.conf",
    "etc/ld.so.cache",
    "etc/os-release",
    "etc/services",
    "etc/hosts",
]:
    if Path("/" + path).is_file():
        shutil.copyfile("/" + path, root / path)
with (root / "etc/passwd").open("a") as f:
    f.write("polis:x:10001:10001::/tmp:/usr/sbin/nologin\n")
records = []
for record in Path("/var/lib/dpkg/status").read_text().strip().split("\n\n"):
    pkg = record.splitlines()[0].split()[1]
    if pkg.startswith("libperl") or pkg.endswith("-perl"):
        continue
    if not (
        pkg.startswith(("lib", "fonts-", "tesseract-ocr-"))
        or pkg
        in {
            "ca-certificates",
            "zlib1g",
            "tzdata",
            "poppler-data",
            "fontconfig-config",
            *sys.argv[1:],
        }
    ):
        continue
    for manifest in Path("/var/lib/dpkg/info").glob(pkg + "*.list"):
        if manifest.stem.split(":")[0] != pkg:
            continue
        for line in manifest.read_text().splitlines():
            p = Path(line)
            if not (
                line.startswith(
                    (
                        "/usr/lib/",
                        "/lib/",
                        "/usr/lib64/",
                        "/lib64/",
                        "/usr/bin/",
                        "/usr/share/doc/",
                        "/usr/share/postgresql/",
                    )
                )
                and (p.is_symlink() or p.is_file())
            ):
                continue
            target = root / line.lstrip("/")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.is_symlink() and not target.exists():
                shutil.copy2(p, target, follow_symlinks=False)
        records.append(record)
        dest = root / "var/lib/dpkg/info" / manifest.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(manifest, dest)
(root / "var/lib/dpkg/status").write_text("\n\n".join(records) + "\n")
assert not (root / "usr/bin/perl").exists()
assert not list((root / "usr/lib").glob("**/libperl.so*"))
