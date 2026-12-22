#!/usr/bin/env python3
"""Install reviewed scanner releases locally, verifying the pinned archive hash."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import tarfile
import tempfile
from urllib import request


ROOT = Path(__file__).resolve().parents[1]
MAX_DOWNLOAD = 350 * 1024 * 1024
MAX_UNPACKED = 1024 * 1024 * 1024


def download(spec, destination):
    if not spec["url"].startswith("https://github.com/") or not re.fullmatch(r"[a-f0-9]{64}", spec["sha256"]):
        raise ValueError("Invalid release URL or digest in security/toolchain.json.")
    digest, size = hashlib.sha256(), 0
    req = request.Request(spec["url"], headers={"User-Agent": "UbunCast-security-tools"})
    with request.urlopen(req, timeout=60) as source, destination.open("wb") as target:
        if not source.url.startswith("https://"):
            raise ValueError("Release download must remain on HTTPS.")
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_DOWNLOAD:
                raise ValueError("Release archive exceeds the download budget.")
            digest.update(chunk)
            target.write(chunk)
    if digest.hexdigest() != spec["sha256"]:
        raise ValueError("Release archive does not match its reviewed SHA-256 digest.")


def unpack(archive, spec, directory):
    """Extract only the selected regular binary, or the bounded ZAP tree."""
    with tarfile.open(archive, "r:*") as bundle:
        if "member" in spec:
            member = bundle.getmember(spec["member"])
            if not member.isfile() or member.size > MAX_UNPACKED:
                raise ValueError("Release executable is not a bounded regular file.")
            destination = directory / "executable"
            with bundle.extractfile(member) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)
            destination.chmod(0o755)
            return destination
        prefix, size = spec["directory"], 0
        for member in bundle:
            path = PurePosixPath(member.name)
            if (path.is_absolute() or ".." in path.parts or not path.parts or path.parts[0] != prefix
                    or not (member.isfile() or member.isdir())):
                raise ValueError("Unexpected path or link in release archive.")
            size += member.size
            if size > MAX_UNPACKED:
                raise ValueError("Release archive exceeds the extraction budget.")
            destination = directory.joinpath(*path.parts)
            if member.isdir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.extractfile(member) as source, destination.open("wb") as target:
                    shutil.copyfileobj(source, target)
                destination.chmod(0o755 if member.mode & 0o111 else 0o644)
        result = directory / prefix
        if not (result / "zap.sh").is_file():
            raise ValueError("ZAP launcher is missing from the release archive.")
        return result


def main(argv=None):
    manifest = json.loads((ROOT / "security/toolchain.json").read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tools", nargs="+", choices=tuple(manifest["tools"]))
    args = parser.parse_args(argv)
    if platform.system() != "Linux" or platform.machine() not in {"x86_64", "AMD64"}:
        parser.error("Reviewed downloads support Linux x86_64. Install native tools and override the Make variables on other platforms.")
    destination = ROOT / ".security-tools"
    destination.mkdir(exist_ok=True)
    try:
        for name in dict.fromkeys(args.tools):
            spec = manifest["tools"][name]
            with tempfile.TemporaryDirectory(prefix="install-", dir=destination) as scratch:
                directory = Path(scratch)
                archive = directory / "release.archive"
                print(f"Downloading {name} {spec['version']} (SHA-256 verified before installation).", flush=True)
                download(spec, archive)
                source = unpack(archive, spec, directory / "unpacked") if "directory" in spec else unpack(archive, spec, directory)
                target = destination / "zap" if name == "zap" else destination / "bin" / name
                target.parent.mkdir(exist_ok=True)
                if name == "zap" and target.exists():
                    # This directory contains only this installer's ZAP distribution.
                    shutil.rmtree(target)
                os.replace(source, target)
                print(f"Installed {name} {spec['version']}.")
    except (OSError, ValueError, tarfile.TarError):
        parser.exit(1, "Scanner installation failed. Check network access and the reviewed toolchain manifest; no unverified download was executed.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
