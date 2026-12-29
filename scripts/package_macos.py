#!/usr/bin/env python3
"""
macOS signed, notarized & styled drag-to-Applications installer packager for Blood-Fabushi.

Matches gpui-fabushi's production macOS distribution standard:
  1. Fabushi Beta.app / Fabushi.app (multi-res AppIcon.icns, Info.plist, PkgInfo, entitlements,
     all 7 pure-Blood binaries signed with Developer ID Application + Hardened Runtime + Timestamp,
     notarized via `xcrun notarytool` and stapled via `xcrun stapler`)
  2. Fabushi-{version}-macos-{arch}.dmg (styled 600x448 Retina drag-to-Applications popup via
     `dmgbuild>=1.6.7`, custom artwork `dmg_background.png`/`@2x.png`, macOS 26 Tahoe safe `.DS_Store`,
     signed, notarized & stapled)
  3. Fabushi-{version}-macos-{arch}.pkg (click-to-install .pkg with launchd plists & /usr/local/bin CLI
     symlinks; skipped in notarized mode unless a Developer ID Installer identity is available so users
     never encounter an unsigned Gatekeeper prompt)
  4. Fabushi-{version}-macos-{arch}.zip (auto-update self-replacement archive of the stapled .app)
  5. fabushi-remote-daemon-v{version}-macos-{arch} (standalone signed remote daemon binary)
  6. latest-mac.json + SHA256SUMS-macos.txt
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import platform
import plistlib
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

GITHUB_REPO = "bhrumom/blood-fabushi"

# Styled macOS drag-to-Applications DMG window & icon geometry (1x Finder points)
DMG_WINDOW_ORIGIN = (380, 300)
DMG_WINDOW_SIZE = (600, 448)
DMG_ICON_SIZE = 118
DMG_TEXT_SIZE = 13
DMG_GRID_SPACING = 54  # Must remain < 100 or macOS Finder ignores saved .DS_Store icon view settings
DMG_APP_ICON_POS = (168, 196)
DMG_APPLICATIONS_ICON_POS = (432, 196)

# Never place a lowercase "fabushi" binary alongside "Fabushi" in Contents/MacOS/:
# macOS APFS is case-insensitive by default, so copying "fabushi" overwrites "Fabushi" (fabushi-desktop)!
# CLI launchers symlink `fabushi` -> `Contents/MacOS/fabushi-cli` instead.
COMPANION_BINARIES = [
    ("fabushi-cli", "fabushi-cli"),
    ("fabushi-server", "fabushi-server"),
    ("fabushi-miniapp-server", "fabushi-miniapp-server"),
    ("fabushi-tui", "fabushi-tui"),
    ("fabushi-remote-daemon", "fabushi-remote-daemon"),
    ("fabushi-verify", "fabushi-verify"),
]


def log(msg: str) -> None:
    print(f"[package_macos] {msg}", flush=True)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run_signing_cmd_with_retry(
    cmd: list[str],
    env: dict[str, str] | None = None,
    max_attempts: int = 6,
) -> None:
    """Retries Apple codesign/productbuild timestamp operations on transient TSA failures."""
    for attempt in range(1, max_attempts + 1):
        res = subprocess.run(cmd, env=env, capture_output=True, text=True)
        if res.returncode == 0:
            if res.stdout.strip():
                log(res.stdout.strip())
            return
        err_text = (res.stderr or res.stdout or "").strip()
        if attempt == max_attempts:
            log(f"ERROR: signing command failed after {max_attempts} attempts: {' '.join(cmd)}\n{err_text}")
            raise subprocess.CalledProcessError(res.returncode, cmd, output=res.stdout, stderr=res.stderr)
        delay = attempt * 5
        log(f"Signing command transient failure (attempt {attempt}/{max_attempts}, retry in {delay}s): {err_text}")
        time.sleep(delay)


def generate_icns(repo_root: Path, output_icns: Path, is_beta: bool) -> bool:
    """Generates a multi-resolution .icns from Beta or Stable 512px PNG on macOS, or copies AppIcon.icns."""
    src_png = repo_root / "assets" / "icons" / ("AppIcon-Beta-512.png" if is_beta else "AppIcon-512.png")
    fallback_icns = repo_root / "assets" / "icons" / "AppIcon.icns"

    sips_bin = shutil.which("sips")
    iconutil_bin = shutil.which("iconutil")
    if platform.system() == "Darwin" and src_png.is_file() and sips_bin and iconutil_bin:
        temp_iconset = Path(tempfile.mkdtemp(prefix="fabushi_icon_")) / "AppIcon.iconset"
        temp_iconset.mkdir(parents=True)
        try:
            sizes = [
                (16, "icon_16x16.png"),
                (32, "icon_16x16@2x.png"),
                (32, "icon_32x32.png"),
                (64, "icon_32x32@2x.png"),
                (128, "icon_128x128.png"),
                (256, "icon_128x128@2x.png"),
                (256, "icon_256x256.png"),
                (512, "icon_256x256@2x.png"),
                (512, "icon_512x512.png"),
                (1024, "icon_512x512@2x.png"),
            ]
            for px, name in sizes:
                subprocess.run(
                    [sips_bin, "-z", str(px), str(px), str(src_png), "--out", str(temp_iconset / name)],
                    check=True,
                    capture_output=True,
                )
            output_icns.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [iconutil_bin, "--convert", "icns", "--output", str(output_icns), str(temp_iconset)],
                check=True,
                capture_output=True,
            )
            log(f"Generated multi-resolution ICNS from {src_png.name} ({output_icns.stat().st_size} bytes)")
            return True
        except Exception as exc:
            log(f"WARNING: iconutil failed ({exc}); falling back to prebuilt AppIcon.icns")
        finally:
            shutil.rmtree(temp_iconset.parent, ignore_errors=True)

    if fallback_icns.is_file():
        output_icns.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(fallback_icns, output_icns)
        return True
    return False


def codesign_bundle(
    app_dir: Path,
    sign_identity: str | None,
    entitlements: Path | None,
) -> None:
    if platform.system() != "Darwin":
        return
    if shutil.which("xattr"):
        subprocess.run(["xattr", "-cr", str(app_dir)], check=False, capture_output=True)
    if not shutil.which("codesign"):
        return

    if sign_identity:
        is_dev_id = "Developer ID Application" in sign_identity
        for subdir in ("MacOS", "Helpers"):
            bin_dir = app_dir / "Contents" / subdir
            if bin_dir.is_dir():
                for bin_item in sorted(bin_dir.iterdir()):
                    if bin_item.is_file() and os.access(bin_item, os.X_OK):
                        cmd = ["codesign", "--force"]
                        if is_dev_id:
                            cmd.extend(["--options", "runtime", "--timestamp"])
                        cmd.extend(["--sign", sign_identity])
                        if entitlements and entitlements.is_file():
                            cmd.extend(["--entitlements", str(entitlements)])
                        cmd.append(str(bin_item))
                        run_signing_cmd_with_retry(cmd)

        bundle_cmd = ["codesign", "--force"]
        if is_dev_id:
            bundle_cmd.extend(["--options", "runtime", "--timestamp"])
        bundle_cmd.extend(["--sign", sign_identity])
        if entitlements and entitlements.is_file():
            bundle_cmd.extend(["--entitlements", str(entitlements)])
        bundle_cmd.append(str(app_dir))
        run_signing_cmd_with_retry(bundle_cmd)
        subprocess.run(
            ["codesign", "--verify", "--deep", "--strict", "--verbose=2", str(app_dir)],
            check=True,
        )
        log(f"Developer ID signed & verified {app_dir.name} ({sign_identity})")
    else:
        subprocess.run(
            ["codesign", "--force", "--deep", "--sign", "-", str(app_dir)],
            check=True,
            capture_output=True,
        )
        log(f"Applied ad-hoc codesignature to {app_dir.name}")


def resolve_notarytool_args(work_dir: Path) -> list[str]:
    api_key_id = os.environ.get("APP_STORE_CONNECT_API_KEY_ID", "").strip()
    api_issuer_id = os.environ.get("APP_STORE_CONNECT_API_ISSUER_ID", "").strip()
    api_key_b64 = os.environ.get("APP_STORE_CONNECT_API_KEY_BASE64", "").strip()
    if api_key_id and api_issuer_id and api_key_b64:
        key_path = work_dir / f"AuthKey_{api_key_id}.p8"
        key_path.write_bytes(base64.b64decode(api_key_b64))
        os.chmod(key_path, 0o600)
        return ["--key", str(key_path), "--key-id", api_key_id, "--issuer", api_issuer_id]

    apple_id = os.environ.get("APPLE_ID", "").strip()
    apple_team_id = (
        os.environ.get("APPLE_TEAM_ID", "").strip()
        or os.environ.get("APPLE_TEAM_ID_RESOLVED", "").strip()
    )
    apple_password = os.environ.get("APPLE_APP_SPECIFIC_PASSWORD", "").strip()
    if apple_id and apple_team_id and apple_password:
        return ["--apple-id", apple_id, "--team-id", apple_team_id, "--password", apple_password]

    raise RuntimeError(
        "Apple notarization requested but credentials are missing "
        "(APP_STORE_CONNECT_API_KEY_* or APPLE_ID/APPLE_TEAM_ID/APPLE_APP_SPECIFIC_PASSWORD)."
    )


def notarize_and_staple_target(target_path: Path, is_app_bundle: bool = False) -> None:
    if platform.system() != "Darwin":
        return
    work_dir = Path(tempfile.mkdtemp(prefix="fabushi-notary-"))
    try:
        auth_args = resolve_notarytool_args(work_dir)
        submit_file = target_path
        if is_app_bundle:
            submit_file = work_dir / f"{target_path.stem}.zip"
            subprocess.run(
                ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(target_path), str(submit_file)],
                check=True,
            )

        log(f"Submitting {submit_file.name} to Apple notarytool...")
        res = subprocess.run(
            ["xcrun", "notarytool", "submit", str(submit_file), *auth_args, "--wait", "--output-format", "json"],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            log(f"ERROR: notarytool submit failed for {target_path.name}:\n{res.stdout}\n{res.stderr}")
            raise RuntimeError(f"notarytool submit failed for {target_path.name}")

        payload = json.loads(res.stdout)
        status = payload.get("status")
        submission_id = payload.get("id", "unknown")
        log(f"notarytool result for {target_path.name}: status={status} id={submission_id}")
        if status != "Accepted":
            log_res = subprocess.run(
                ["xcrun", "notarytool", "log", submission_id, *auth_args],
                capture_output=True,
                text=True,
            )
            log(f"notarytool rejection log:\n{log_res.stdout}\n{log_res.stderr}")
            raise RuntimeError(f"Apple notarization rejected {target_path.name}: {payload}")

        subprocess.run(["xcrun", "stapler", "staple", "-v", str(target_path)], check=True)
        subprocess.run(["xcrun", "stapler", "validate", "-v", str(target_path)], check=True)
        log(f"Stapled & validated Apple notarization ticket on {target_path.name}")
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)


def build_app_bundle(
    stage_dir: Path,
    bin_dir: Path,
    repo_root: Path,
    version: str,
    app_name: str,
    bundle_id: str,
    is_beta: bool,
    sign_identity: str | None,
    entitlements: Path | None,
    notarize: bool,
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

    desktop_sha = sha256_file(desktop_src)
    main_exec = macos_dir / "Fabushi"
    shutil.copy2(desktop_src, main_exec)
    make_executable(main_exec)

    seen_lower: set[str] = {main_exec.name.lower()}
    for src_name, dst_name in COMPANION_BINARIES:
        key = dst_name.lower()
        if key in seen_lower:
            raise ValueError(
                f"Case-insensitive collision in Contents/MacOS/: {dst_name!r} conflicts with existing binary"
            )
        src = bin_dir / src_name
        if src.is_file():
            dst = macos_dir / dst_name
            shutil.copy2(src, dst)
            make_executable(dst)
            seen_lower.add(key)

    if sha256_file(main_exec) != desktop_sha:
        raise RuntimeError("Contents/MacOS/Fabushi was modified after copying fabushi-desktop!")

    generate_icns(repo_root, res_dir / "AppIcon.icns", is_beta=is_beta)

    for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
        p = repo_root / doc
        if p.is_file():
            shutil.copy2(p, res_dir / doc)
    deploy_src = repo_root / "deploy"
    if deploy_src.is_dir():
        shutil.copytree(deploy_src, res_dir / "deploy")
    assets_src = repo_root / "assets"
    if assets_src.is_dir():
        shutil.copytree(assets_src, res_dir / "assets")
    for plist_name in ("com.ombhrum.fabushi.agent.plist", "com.ombhrum.fabushi.daemon.plist"):
        p = repo_root / "scripts" / "macos" / plist_name
        if p.is_file():
            shutil.copy2(p, res_dir / plist_name)

    info_plist = {
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": app_name,
        "CFBundleDisplayName": app_name,
        "CFBundleIdentifier": bundle_id,
        "CFBundleVersion": version,
        "CFBundleShortVersionString": version,
        "CFBundlePackageType": "APPL",
        "CFBundleSignature": "FBSH",
        "CFBundleExecutable": "Fabushi",
        "CFBundleIconFile": "AppIcon",
        "NSPrincipalClass": "NSApplication",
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

    codesign_bundle(app_bundle, sign_identity=sign_identity, entitlements=entitlements)
    if notarize:
        notarize_and_staple_target(app_bundle, is_app_bundle=True)
    return app_bundle


def build_styled_dmg(
    app_bundle: Path,
    out_dmg: Path,
    volume_name: str,
    repo_root: Path,
    dmgbuild_bin: str | None,
    require_styled_dmg: bool,
    sign_identity: str | None,
    notarize: bool,
) -> None:
    if out_dmg.exists():
        out_dmg.unlink()

    volume_icns = app_bundle / "Contents" / "Resources" / "AppIcon.icns"
    bg_png = repo_root / "scripts" / "macos" / "dmg_background.png"
    exe = dmgbuild_bin or os.environ.get("DMGBUILD_BIN", "").strip() or shutil.which("dmgbuild")

    if require_styled_dmg:
        if not exe or not Path(exe).is_file():
            raise RuntimeError("--require-styled-dmg set, but dmgbuild was not found")
        if not bg_png.is_file():
            raise RuntimeError(f"--require-styled-dmg set, but missing background: {bg_png}")

    if exe and Path(exe).is_file() and bg_png.is_file():
        settings: dict[str, object] = {
            "format": "ULFO",
            "filesystem": "HFS+",
            "files": [str(app_bundle)],
            "symlinks": {"Applications": "/Applications"},
            # Never run SetFile -a E on a signed .app bundle (attaches com.apple.FinderInfo xattr).
            "hide_extensions": [],
            "show_status_bar": False,
            "show_tab_view": False,
            "show_toolbar": False,
            "show_pathbar": False,
            "show_sidebar": False,
            "sidebar_width": 0,
            "window_rect": (DMG_WINDOW_ORIGIN, DMG_WINDOW_SIZE),
            "default_view": "icon-view",
            "show_icon_preview": False,
            "show_item_info": False,
            "arrange_by": None,
            "grid_offset": (0, 0),
            "grid_spacing": DMG_GRID_SPACING,
            "scroll_position": (0, 0),
            "label_pos": "bottom",
            "text_size": DMG_TEXT_SIZE,
            "icon_size": DMG_ICON_SIZE,
            "icon_locations": {
                app_bundle.name: DMG_APP_ICON_POS,
                "Applications": DMG_APPLICATIONS_ICON_POS,
            },
            "background": str(bg_png),
        }
        if volume_icns.is_file():
            settings["icon"] = str(volume_icns)

        work_dir = Path(tempfile.mkdtemp(prefix="fabushi_dmgbuild_"))
        try:
            settings_path = work_dir / "dmg_settings.py"
            lines = ["# Auto-generated by scripts/package_macos.py"]
            for k, v in settings.items():
                lines.append(f"{k} = {v!r}")
            settings_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            log(f"Building styled drag-to-Applications DMG via dmgbuild ({volume_name})...")
            res = subprocess.run(
                [str(exe), "-s", str(settings_path), volume_name, str(out_dmg)],
                capture_output=True,
                text=True,
                env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            )
            if res.returncode != 0:
                log(f"ERROR: dmgbuild failed:\n{res.stdout}\n{res.stderr}")
                raise subprocess.CalledProcessError(res.returncode, [str(exe)], res.stdout, res.stderr)
            if res.stdout.strip():
                log(res.stdout.strip())
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)
    else:
        log("WARNING: dmgbuild unavailable; falling back to plain hdiutil DMG.")
        with tempfile.TemporaryDirectory(prefix="fabushi_dmg_") as tmp:
            dmg_root = Path(tmp) / "dmg_root"
            dmg_root.mkdir()
            subprocess.run(["ditto", str(app_bundle), str(dmg_root / app_bundle.name)], check=True)
            os.symlink("/Applications", dmg_root / "Applications")
            subprocess.run(
                ["hdiutil", "create", "-volname", volume_name, "-srcfolder", str(dmg_root), "-ov", "-format", "ULFO", str(out_dmg)],
                check=True,
            )

    os.chmod(out_dmg, 0o644)
    if sign_identity and shutil.which("codesign"):
        cmd = ["codesign", "--force"]
        if "Developer ID Application" in sign_identity:
            cmd.append("--timestamp")
        cmd.extend(["--sign", sign_identity, str(out_dmg)])
        run_signing_cmd_with_retry(cmd)
        log(f"Signed macOS DMG: {out_dmg.name}")

    if notarize:
        notarize_and_staple_target(out_dmg, is_app_bundle=False)


def build_pkg(
    app_bundle: Path,
    repo_root: Path,
    out_pkg: Path,
    version: str,
    bundle_id: str,
    installer_sign_identity: str | None,
    notarize: bool,
) -> Path | None:
    if platform.system() != "Darwin" or not shutil.which("pkgbuild"):
        return None
    if notarize and not installer_sign_identity:
        log(
            "Skipping unsigned .pkg in notarized mode (no Developer ID Installer cert in keychain); "
            "users will install via the Apple-signed & notarized styled drag-to-Applications .dmg."
        )
        return None

    if out_pkg.exists():
        out_pkg.unlink()
    with tempfile.TemporaryDirectory(prefix="fabushi_pkg_") as tmp:
        tmp_path = Path(tmp)
        payload_apps = tmp_path / "payload" / "Applications"
        payload_apps.mkdir(parents=True)
        subprocess.run(["ditto", str(app_bundle), str(payload_apps / app_bundle.name)], check=True)

        launch_agents = tmp_path / "payload" / "Library" / "LaunchAgents"
        launch_daemons = tmp_path / "payload" / "Library" / "LaunchDaemons"
        launch_agents.mkdir(parents=True)
        launch_daemons.mkdir(parents=True)
        for plist_name, dst_dir in (
            ("com.ombhrum.fabushi.agent.plist", launch_agents),
            ("com.ombhrum.fabushi.daemon.plist", launch_daemons),
        ):
            src = repo_root / "scripts" / "macos" / plist_name
            if src.is_file():
                shutil.copy2(src, dst_dir / plist_name)
                os.chmod(dst_dir / plist_name, 0o644)

        scripts_dir = tmp_path / "scripts"
        scripts_dir.mkdir()
        app_path = f"/Applications/{app_bundle.name}"
        app_exec_dir = f"{app_path}/Contents/MacOS"
        postinstall = scripts_dir / "postinstall"
        postinstall.write_text(
            "#!/bin/bash\n"
            "set -euo pipefail\n"
            f'APP_PATH="{app_path}"\n'
            f'APP_BIN="{app_exec_dir}"\n'
            'LSREGISTER="/System/Library/Frameworks/CoreServices.framework/Versions/A/Frameworks/LaunchServices.framework/Versions/A/Support/lsregister"\n'
            'if [ -x "$LSREGISTER" ]; then "$LSREGISTER" -f "$APP_PATH" || true; fi\n'
            "mkdir -p /usr/local/bin\n"
            "for tool in fabushi-cli fabushi-server fabushi-miniapp-server fabushi-tui fabushi-remote-daemon fabushi-verify; do\n"
            '  if [ -x "${APP_BIN}/${tool}" ]; then ln -sf "${APP_BIN}/${tool}" "/usr/local/bin/${tool}"; fi\n'
            "done\n"
            'if [ -x "${APP_BIN}/fabushi-cli" ]; then ln -sf "${APP_BIN}/fabushi-cli" "/usr/local/bin/fabushi"; fi\n'
            'CONSOLE_USER="$(stat -f%Su /dev/console 2>/dev/null || true)"\n'
            'if [ -n "$CONSOLE_USER" ] && [ "$CONSOLE_USER" != "root" ] && [ "$CONSOLE_USER" != "loginwindow" ]; then\n'
            '  sudo -u "$CONSOLE_USER" /usr/bin/open -a "$APP_PATH" || true\n'
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        make_executable(postinstall)

        comp_plist = tmp_path / "components.plist"
        subprocess.run(
            ["pkgbuild", "--analyze", "--root", str(tmp_path / "payload"), str(comp_plist)],
            check=True,
            capture_output=True,
        )
        with comp_plist.open("rb") as f:
            components = plistlib.load(f)
        for comp in components:
            comp["BundleIsRelocatable"] = False
            comp["BundleHasStrictIdentifier"] = True
            comp["BundleIsVersionChecked"] = False
            comp["BundleOverwriteAction"] = "upgrade"
        with comp_plist.open("wb") as f:
            plistlib.dump(components, f)

        component_pkg = tmp_path / "component.pkg"
        pkg_env = {**os.environ, "COPYFILE_DISABLE": "1"}
        subprocess.run(
            [
                "pkgbuild",
                "--root", str(tmp_path / "payload"),
                "--component-plist", str(comp_plist),
                "--scripts", str(scripts_dir),
                "--identifier", bundle_id,
                "--version", version,
                "--install-location", "/",
                str(component_pkg),
            ],
            check=True,
            env=pkg_env,
        )
        if shutil.which("productbuild"):
            prod_cmd = ["productbuild", "--package", str(component_pkg)]
            if installer_sign_identity:
                prod_cmd.extend(["--sign", installer_sign_identity, "--timestamp"])
            prod_cmd.append(str(out_pkg))
            run_signing_cmd_with_retry(prod_cmd, env=pkg_env)
        else:
            shutil.copy2(component_pkg, out_pkg)

    os.chmod(out_pkg, 0o644)
    if notarize and installer_sign_identity:
        notarize_and_staple_target(out_pkg, is_app_bundle=False)
    log(f"Created macOS PKG installer: {out_pkg.name} ({out_pkg.stat().st_size} bytes)")
    return out_pkg


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Blood-Fabushi signed/notarized macOS installers.")
    parser.add_argument("--version", required=True, help="Release version without leading v (e.g. 4.0.0-beta.2)")
    parser.add_argument("--arch", default="arm64", help="macOS architecture (default: arm64)")
    parser.add_argument("--bin-dir", required=True, help="Directory with compiled macOS binaries")
    parser.add_argument("--out-dir", required=True, help="Output directory for installers")
    parser.add_argument("--dmgbuild", default="", help="Explicit path to dmgbuild CLI")
    parser.add_argument("--require-styled-dmg", action="store_true", help="Fail if dmgbuild or artwork is missing")
    parser.add_argument("--notarize", action="store_true", help="Submit .app/.dmg/.pkg to Apple notarytool & staple")
    args = parser.parse_args()

    version = args.version.strip().lstrip("v")
    tag = f"v{version}"
    is_beta = "-" in version
    app_name = "Fabushi Beta" if is_beta else "Fabushi"
    bundle_id = "com.ombhrum.fabushi.beta" if is_beta else "com.ombhrum.fabushi"

    sign_identity = os.environ.get("MACOS_CODESIGN_IDENTITY", "").strip() or None
    installer_identity = os.environ.get("MACOS_INSTALLER_IDENTITY", "").strip() or None
    do_notarize = args.notarize or os.environ.get("APPLE_NOTARIZE", "").strip() == "1"

    repo_root = Path(__file__).resolve().parent.parent
    entitlements = repo_root / "scripts" / "macos" / "entitlements.plist"
    bin_dir = Path(args.bin_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    zip_name = f"Fabushi-{version}-macos-{args.arch}.zip"
    dmg_name = f"Fabushi-{version}-macos-{args.arch}.dmg"
    pkg_name = f"Fabushi-{version}-macos-{args.arch}.pkg"
    daemon_name = f"fabushi-remote-daemon-{tag}-macos-{args.arch}"

    zip_path = out_dir / zip_name
    dmg_path = out_dir / dmg_name
    pkg_path = out_dir / pkg_name
    daemon_path = out_dir / daemon_name

    with tempfile.TemporaryDirectory(prefix="fabushi_mac_stage_") as tmp:
        stage_dir = Path(tmp)
        app_bundle = build_app_bundle(
            stage_dir=stage_dir,
            bin_dir=bin_dir,
            repo_root=repo_root,
            version=version,
            app_name=app_name,
            bundle_id=bundle_id,
            is_beta=is_beta,
            sign_identity=sign_identity,
            entitlements=entitlements if entitlements.is_file() else None,
            notarize=do_notarize,
        )

        # 1. Auto-update ZIP (of the signed & stapled .app)
        if zip_path.exists():
            zip_path.unlink()
        subprocess.run(
            ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_bundle), str(zip_path)],
            check=True,
        )
        os.chmod(zip_path, 0o644)

        # 2. Styled Drag-to-Applications DMG (signed, notarized & stapled)
        build_styled_dmg(
            app_bundle=app_bundle,
            out_dmg=dmg_path,
            volume_name=f"{app_name} {version}",
            repo_root=repo_root,
            dmgbuild_bin=args.dmgbuild.strip() or None,
            require_styled_dmg=args.require_styled_dmg,
            sign_identity=sign_identity,
            notarize=do_notarize,
        )

        # 3. Click-to-install PKG (only when unsigned/dev or Developer ID Installer cert is available)
        built_pkg = build_pkg(
            app_bundle=app_bundle,
            repo_root=repo_root,
            out_pkg=pkg_path,
            version=version,
            bundle_id=bundle_id,
            installer_sign_identity=installer_identity,
            notarize=do_notarize,
        )

    # 4. Standalone signed fabushi-remote-daemon binary (matching gpui-fabushi release assets)
    daemon_src = bin_dir / "fabushi-remote-daemon"
    if daemon_src.is_file():
        shutil.copy2(daemon_src, daemon_path)
        make_executable(daemon_path)
        if sign_identity and shutil.which("codesign"):
            cmd = ["codesign", "--force"]
            if "Developer ID Application" in sign_identity:
                cmd.extend(["--options", "runtime", "--timestamp"])
            cmd.extend(["--sign", sign_identity, str(daemon_path)])
            run_signing_cmd_with_retry(cmd)

    base_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}"
    zip_sha = sha256_file(zip_path)
    zip_size = zip_path.stat().st_size
    dmg_sha = sha256_file(dmg_path)

    platform_entry: dict[str, object] = {
        "zip_url": f"{base_url}/{zip_name}",
        "zip_sha256": zip_sha,
        "zip_size": zip_size,
        "dmg_url": f"{base_url}/{dmg_name}",
        "dmg_sha256": dmg_sha,
    }
    checksum_lines = [
        f"{dmg_sha}  {dmg_name}",
        f"{zip_sha}  {zip_name}",
    ]
    if built_pkg and built_pkg.is_file():
        pkg_sha = sha256_file(built_pkg)
        platform_entry["pkg_url"] = f"{base_url}/{pkg_name}"
        platform_entry["pkg_sha256"] = pkg_sha
        checksum_lines.append(f"{pkg_sha}  {pkg_name}")
    if daemon_path.is_file():
        checksum_lines.append(f"{sha256_file(daemon_path)}  {daemon_name}")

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
    (out_dir / "SHA256SUMS-macos.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    log(f"Done! Artifacts in {out_dir}: {[p.name for p in sorted(out_dir.iterdir())]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
