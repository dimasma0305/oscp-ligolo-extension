#!/usr/bin/env python3
"""Build and sign the Windows x64 Ligolo Sliver extension package."""

import argparse
import base64
import gzip
import hashlib
import io
import json
import re
import shutil
import subprocess
import tarfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
WORKSPACE = ROOT.parents[2]


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def add_file(archive, name, data):
    entry = tarfile.TarInfo(name)
    entry.size = len(data)
    entry.mode = 0o644
    entry.mtime = 0
    archive.addfile(entry, io.BytesIO(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", type=Path, default=WORKSPACE / "tools/ligolo-ng-0.9.2/agent.exe",
                        help="path to the Windows x64 Ligolo agent.exe")
    parser.add_argument("--version", help="package version, for example 1.0.1")
    parser.add_argument("--unsigned", action="store_true", help="build without a signing key for CI validation")
    parser.add_argument("--key-dir", type=Path, default=Path.home() / ".config/oscp-ligolo-armory")
    args = parser.parse_args()
    if args.version and not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version):
        parser.error("--version must be MAJOR.MINOR.PATCH")
    agent = args.agent.expanduser().resolve()
    if not agent.is_file():
        parser.error(f"Ligolo agent missing: {agent}")

    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    staged_agent = dist / "agent.exe"
    resource = dist / "agent.res.o"
    dll = dist / "ligolo.dll"
    shutil.copyfile(agent, staged_agent)
    try:
        run("x86_64-w64-mingw32-windres", str(ROOT / "src/agent.rc"), "-O", "coff", "-o", str(resource), cwd=dist)
        run("x86_64-w64-mingw32-gcc", "-std=c11", "-O2", "-shared", "-s", "-o", str(dll),
            str(ROOT / "src/ligolo.c"), str(resource), cwd=dist)
    finally:
        staged_agent.unlink(missing_ok=True)
        resource.unlink(missing_ok=True)

    dll_bytes = dll.read_bytes()
    if dll_bytes[:2] != b"MZ":
        raise RuntimeError("compiler did not produce a Windows DLL")
    manifest = json.loads((ROOT / "extension.json").read_text(encoding="utf-8"))
    if args.version:
        manifest["version"] = args.version
    for command in manifest["commands"]:
        command["files"][0]["sha256"] = hashlib.sha256(dll_bytes).hexdigest()
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode()
    (dist / "extension.json").write_bytes(manifest_bytes)

    archive_path = dist / "ligolo-start.tar.gz"
    with archive_path.open("wb") as raw:
        with gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode="w") as archive:
                add_file(archive, "extension.json", manifest_bytes)
                add_file(archive, "ligolo.dll", dll_bytes)

    if args.unsigned:
        print(f"Unsigned package: {archive_path}")
        return

    key_dir = args.key_dir.expanduser().resolve()
    secret_key = key_dir / "minisign.key"
    public_key = key_dir / "minisign.pub"
    if not secret_key.is_file() or not public_key.is_file():
        parser.error(f"extension signing key missing in {key_dir}")
    public = public_key.read_text().splitlines()[-1].strip()
    signature = dist / "ligolo-start.minisig"
    run("minisign", "-S", "-W", "-s", str(secret_key), "-m", str(archive_path),
        "-x", str(signature), "-t", base64.b64encode(manifest_bytes).decode(), "-q")
    run("minisign", "-V", "-m", str(archive_path), "-x", str(signature), "-P", public, "-q")
    print(f"Package: {archive_path}")
    print(f"Signature: {signature}")
    print(f"Public key: {public}")


if __name__ == "__main__":
    main()
