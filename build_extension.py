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
import urllib.request
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parent
AGENT_VERSION = "0.9.2"
AGENT_URL = (
    "https://github.com/nicocha30/ligolo-ng/releases/download/v0.9.2/"
    "ligolo-ng_agent_0.9.2_windows_amd64.zip"
)
AGENT_ZIP_SHA256 = "bf1e02df68f5bbae9fb8da65f423f0da1537381298730d943cc7dc2fa95cdd39"
AGENT_EXE_SHA256 = "1c7581cb54dab15b61cc8b5fee944d12f8cf96510f993637b91ce57aecbacaa0"


def run(*args, cwd=None):
    subprocess.run(args, cwd=cwd, check=True, stdout=subprocess.DEVNULL)


def add_file(archive, name, data):
    entry = tarfile.TarInfo(name)
    entry.size = len(data)
    entry.mode = 0o644
    entry.mtime = 0
    archive.addfile(entry, io.BytesIO(data))


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def resolve_agent(override, dist):
    if override:
        agent = override.expanduser().resolve()
        if not agent.is_file():
            raise FileNotFoundError(f"Ligolo agent missing: {agent}")
        return agent

    cached = dist / f"ligolo-ng-v{AGENT_VERSION}-agent.exe"
    if cached.is_file() and sha256(cached.read_bytes()) == AGENT_EXE_SHA256:
        print(f"Using verified Ligolo agent: {cached}")
        return cached

    print(f"Downloading official Ligolo agent v{AGENT_VERSION}...")
    with urllib.request.urlopen(AGENT_URL, timeout=60) as response:
        zip_bytes = response.read()
    if sha256(zip_bytes) != AGENT_ZIP_SHA256:
        raise RuntimeError("Official Ligolo release archive failed SHA-256 verification")
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        agent_bytes = archive.read("agent.exe")
    if sha256(agent_bytes) != AGENT_EXE_SHA256:
        raise RuntimeError("Ligolo agent.exe failed SHA-256 verification")
    cached.write_bytes(agent_bytes)
    return cached


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent", type=Path,
                        help="optional path to a Windows x64 agent.exe; otherwise download the verified official release")
    parser.add_argument("--version", help="package version, for example 1.0.1")
    parser.add_argument("--unsigned", action="store_true", help="build without a signing key for CI validation")
    parser.add_argument("--key-dir", type=Path, default=Path.home() / ".config/oscp-ligolo-armory")
    args = parser.parse_args()
    if args.version and not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", args.version):
        parser.error("--version must be MAJOR.MINOR.PATCH")
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    agent = resolve_agent(args.agent, dist)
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
        command["files"][0]["sha256"] = sha256(dll_bytes)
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
