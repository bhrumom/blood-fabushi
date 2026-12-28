#!/usr/bin/env python3
"""
macOS installer packager for Blood-Fabushi.

Produces in --out-dir:
  1. Fabushi-{version}-macos-{arch}.dmg   (Drag-to-Applications UDZO disk image)
  2. Fabushi-{version}-macos-{arch}.pkg   (Click-to-install macOS .pkg installer + /usr/local/bin CLI symlinks)
  3. Fabushi-{version}-macos-{arch}.zip   (Portable / auto-updater Fabushi.app archive)
  4. latest-mac.json                      (Auto-updater manifest for bhrumom/blood-fabushi)
  5. SHA256SUMS-macos.txt                 (SHA-256 checksums for macOS artifacts)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import plistlib
import shutil
import stat
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

GITHUB_REPO = "bhrumom/blood-fabushi"

COMPANION_BINARIES = [
    ("fabushi-cli", "fabushi"),
    ("fabushi-cli", "fabushi-cli"),
    ("fabushi-server", "fabushi-server"),
    ("fabushi-miniapp-server", "fabushi-miniapp-server"),
    ("fabushi-tui", "fabushi-tui"),
    ("fabushi-remote-daemon", "fabushi-remote-daemon"),
    ("fabushi-verify", "fabushi-verify"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"[package_macos] $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def build_app_bundle(
    stage_dir: Path,
    bin_dir: Path,
    repo_root: Path,
    version: str,
    app_name: str,
    bundle_id: str,
) -> Path:
    app_bundle = stage_dir / f"{app_name}.app"
    if app_bundle.exists():
        shutil.rmtree(app_bundle)

    contents = app_bundle / "Contents"
    macos_dir = contents / "MacOS"
    res_dir = contents / "Resources"
    macos_dir.mkdir(parents=True)
    res_dir.mkdir(parents=True)

    desktop_src = bin_dir / "fabushi-desktop"
    if not desktop_src.is_file():
        raise FileNotFoundError(f"Missing required desktop binary: {desktop_src}")

    main_exec = macos_dir / "Fabushi"
    shutil.copy2(desktop_src, main_exec)
    make_executable(main_exec)

    # Also copy companion CLI, TUI, server, miniapp-server, remote-daemon, verify binaries
    seen: set[str] = set()
    for src_name, dst_name in COMPANION_BINARIES:
        if dst_name in seen:
            continue
        src = bin_dir / src_name
        if src.is_file():
            dst = macos_dir / dst_name
            shutil.copy2(src, dst)
            make_executable(dst)
            seen.add(dst_name)

    icon_src = repo_root / "assets" / "icons" / "AppIcon.icns"
    if icon_src.is_file():
        shutil.copy2(icon_src, res_dir / "AppIcon.icns")

    for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
        p = repo_root / doc
        if p.is_file():
            shutil.copy2(p, res_dir / doc)
    deploy_src = repo_root / "deploy"
    if deploy_src.is_dir():
        shutil.copytree(deploy_src, res_dir / "deploy")

    short_ver = version.split("-", 1)[0]
    info_plist = {
        "CFBundleName": app_name,
        "CFBundleDisplayName": app_name,
        "CFBundleIdentifier": bundle_id,
        "CFBundleVersion": version,
        "CFBundleShortVersionString": short_ver,
        "CFBundlePackageType": "APPL",
        "CFBundleSignature": "FBSH",
        "CFBundleExecutable": "Fabushi",
        "CFBundleIconFile": "AppIcon",
        "LSMinimumSystemVersion": "13.0",
        "LSApplicationCategoryType": "public.app-category.social-networking",
        "NSHighResolutionCapable": True,
        "NSSupportsAutomaticGraphicsSwitching": True,
        "NSMicrophoneUsageDescription": "Fabushi uses the microphone for voice messages, calls, and Talk Mode.",
        "NSCameraUsageDescription": "Fabushi uses the camera for video calls and QR login.",
        "CFBundleURLTypes": [
            {
                "CFBundleURLName": bundle_id,
                "CFBundleURLSchemes": ["fabushi"],
            }
        ],
    }
    with (contents / "Info.plist").open("wb") as f:
        plistlib.dump(info_plist, f)
    (contents / "PkgInfo").write_text("APPLFBSH", encoding="ascii")

    # Ad-hoc code sign the bundle so macOS Gatekeeper sees a valid Mach-O signature
    if shutil.which("codesign"):
        run(["codesign", "--force", "--deep", "--sign", "-", str(app_bundle)])

    return app_bundle


def build_dmg(app_bundle: Path, out_dmg: Path, volume_name: str) -> None:
    if out_dmg.exists():
        out_dmg.unlink()
    with tempfile.TemporaryDirectory(prefix="fabushi_dmg_") as tmp:
        dmg_root = Path(tmp) / "dmg_root"
        dmg_root.mkdir()
        shutil.copytree(app_bundle, dmg_root / app_bundle.name, symlinks=True)
        os.symlink("/Applications", dmg_root / "Applications")
        run([
            "hdiutil", "create",
            "-volname", volume_name,
            "-srcfolder", str(dmg_root),
            "-ov",
            "-format", "UDZO",
            str(out_dmg),
        ])


def build_pkg(
    app_bundle: Path,
    out_pkg: Path,
    version: str,
    bundle_id: str,
) -> None:
    if out_pkg.exists():
        out_pkg.unlink()
    with tempfile.TemporaryDirectory(prefix="fabushi_pkg_") as tmp:
        tmp_path = Path(tmp)
        payload_apps = tmp_path / "payload" / "Applications"
        payload_apps.mkdir(parents=True)
        shutil.copytree(app_bundle, payload_apps / app_bundle.name, symlinks=True)

        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()
        app_exec_dir = f"/Applications/{app_bundle.name}/Contents/MacOS"
        postinstall = scripts_dir / "postinstall"
        postinstall.write_text(
            "#!/bin/sh\n"
            "set -e\n"
            "mkdir -p /usr/local/bin\n"
            f'APP_BIN="{app_exec_dir}"\n'
            "for tool in fabushi fabushi-cli fabushi-server fabushi-miniapp-server fabushi-tui fabushi-remote-daemon fabushi-verify; do\n"
            '  if [ -x "${APP_BIN}/${tool}" ]; then\n'
            '    ln -sf "${APP_BIN}/${tool}" "/usr/local/bin/${tool}"\n'
            "  fi\n"
            "done\n"
            "exit 0\n",
            encoding="utf-8",
        )
        make_executable(postinstall)

        component_pkg = tmp_path / "component.pkg"
        run([
            "pkgbuild",
            "--root", str(tmp_path / "payload"),
            "--scripts", str(scripts_dir),
            "--identifier", bundle_id,
            "--version", version,
            "--install-location", "/",
            str(component_pkg),
        ])
        if shutil.which("productbuild"):
            run([
                "productbuild",
                "--package", str(component_pkg),
                str(out_pkg),
            ])
        else:
            shutil.copy2(component_pkg, out_pkg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Blood-Fabushi macOS installers (.dmg, .pkg, .zip).")
    parser.add_argument("--version", required=True, help="Release version without leading v (e.g. 4.0.0-beta.1)")
    parser.add_argument("--arch", default="arm64", help="macOS architecture (default: arm64)")
    parser.add_argument("--bin-dir", required=True, help="Directory with compiled macOS binaries")
    parser.add_argument("--out-dir", required=True, help="Output directory for installers")
    args = parser.parse_args()

    version = args.version.strip().lstrip("v")
    tag = f"v{version}"
    is_beta = "-" in version
    app_name = "Fabushi Beta" if is_beta else "Fabushi"
    bundle_id = "com.fabushi.desktop.beta" if is_beta else "com.fabushi.desktop"

    repo_root = Path(__file__).resolve().parent.parent
    bin_dir = Path(args.bin_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="fabushi_mac_stage_") as tmp:
        stage_dir = Path(tmp)
        app_bundle = build_app_bundle(stage_dir, bin_dir, repo_root, version, app_name, bundle_id)

        zip_name = f"Fabushi-{version}-macos-{args.arch}.zip"
        dmg_name = f"Fabushi-{version}-macos-{args.arch}.dmg"
        pkg_name = f"Fabushi-{version}-macos-{args.arch}.pkg"

        zip_path = out_dir / zip_name
        dmg_path = out_dir / dmg_name
        pkg_path = out_dir / pkg_name

        if zip_path.exists():
            zip_path.unlink()
        run(["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_bundle), str(zip_path)])
        build_dmg(app_bundle, dmg_path, f"{app_name} {version}")
        build_pkg(app_bundle, pkg_path, version, bundle_id)

    base_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}"
    zip_sha = sha256_file(zip_path)
    zip_size = zip_path.stat().st_size
    dmg_sha = sha256_file(dmg_path)
    pkg_sha = sha256_file(pkg_path)

    platform_entry = {
        "zip_url": f"{base_url}/{zip_name}",
        "zip_sha256": zip_sha,
        "zip_size": zip_size,
        "dmg_url": f"{base_url}/{dmg_name}",
        "dmg_sha256": dmg_sha,
        "pkg_url": f"{base_url}/{pkg_name}",
        "pkg_sha256": pkg_sha,
    }
    latest_mac = {
        "version": version,
        "tag_name": tag,
        "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release_notes": f"Blood-Fabushi {tag} (macOS {args.arch})",
        "platforms": {
            f"darwin-{args.arch}": platform_entry,
            "darwin-universal": platform_entry,
        },
    }
    (out_dir / "latest-mac.json").write_text(json.dumps(latest_mac, indent=2) + "\n", encoding="utf-8")

    checksum_lines = [
        f"{dmg_sha}  {dmg_name}",
        f"{pkg_sha}  {pkg_name}",
        f"{zip_sha}  {zip_name}",
    ]
    (out_dir / "SHA256SUMS-macos.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    print("[package_macos] Generated:", dmg_name, pkg_name, zip_name, "latest-mac.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
