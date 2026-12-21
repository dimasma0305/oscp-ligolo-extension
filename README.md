# Ligolo Sliver extension

This repository contains the Windows x64 Ligolo extension. The separate [OSCP Armory catalog](https://github.com/dimasma0305/oscp-armory) lists this repository and its signing key. Sliver downloads the signed package from this repository's latest release.

## Install

Register the catalog once, then install this package:

```text
armory add oscp-armory --url https://api.github.com/repos/dimasma0305/oscp-armory/releases --pubkey RWScyfG+p3nRK8aErzfiRibvvPZxxWkW694BVKpXQQJ5CelCfJKEZPXg
armory install ligolo-start --armory oscp-armory
```

Select a Windows x64 session and supply your current Kali VPN address:

```text
use <SESSION_ID>
ligolo-start <KALI_VPN_IP>:11601
ligolo-status
ligolo-stop
```

Run the Ligolo proxy and manage its tunnels separately on Kali.

## Release workflow

Pull requests and pushes to `main` build and validate an unsigned package. A semantic version tag, such as `v1.0.2`, builds, signs, and publishes `ligolo-start.tar.gz` and `ligolo-start.minisig`. Configure the repository secret `MINISIGN_PRIVATE_KEY` with this extension's Minisign key before tagging. The builder downloads the official Ligolo Windows agent v0.9.2 automatically and verifies its SHA-256.

For a local signed build on Kali with MinGW and Minisign installed:

```sh
python3 build_extension.py
```

The verified agent is cached in `dist/`. Pass `--agent /path/to/agent.exe` only to use a local binary. The signing key stays at `~/.config/oscp-ligolo-armory/minisign.key` outside this repository. The catalog pins the corresponding public key. The package embeds the Ligolo agent, so installation needs no local `agent.exe` or HTTP server.
