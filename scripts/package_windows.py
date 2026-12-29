#!/usr/bin/env python3
"""
Windows installer packager for Blood-Fabushi.

Produces in --out-dir:
  1. Fabushi-{version}-windows-x86_64-setup.exe  (1-click Inno Setup 6 GUI installer)
  2. Fabushi-{version}-windows-x86_64.zip        (Portable Windows archive)
  3. latest-windows.json                         (Auto-updater manifest)
  4. SHA256SUMS-windows.txt                      (SHA-256 checksums for Windows artifacts)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

GITHUB_REPO = "bhrumom/blood-fabushi"

BIN_COPIES = [
    ("fabushi-cli.exe", "fabushi.exe"),
    ("fabushi-cli.exe", "fabushi-cli.exe"),
    ("fabushi-server.exe", "fabushi-server.exe"),
    ("fabushi-miniapp-server.exe", "fabushi-miniapp-server.exe"),
    ("fabushi-tui.exe", "fabushi-tui.exe"),
    ("fabushi-remote-daemon.exe", "fabushi-remote-daemon.exe"),
    ("fabushi-verify.exe", "fabushi-verify.exe"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_iscc() -> str | None:
    found = shutil.which("iscc") or shutil.which("ISCC.exe")
    if found:
        return found
    for candidate in (
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
    ):
        if candidate.is_file():
            return str(candidate)
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Blood-Fabushi Windows installers (.exe setup + .zip).")
    parser.add_argument("--version", required=True, help="Release version without leading v (e.g. 4.0.0-beta.2)")
    parser.add_argument("--arch", default="x86_64", help="Target architecture (default: x86_64)")
    parser.add_argument("--bin-dir", required=True, help="Directory with compiled Windows .exe binaries")
    parser.add_argument("--out-dir", required=True, help="Output directory for installers")
    parser.add_argument("--require-installer", action="store_true", help="Fail if Inno Setup ISCC.exe is missing")
    args = parser.parse_args()

    version = args.version.strip().lstrip("v")
    tag = f"v{version}"
    is_beta = "-" in version
    app_name = "Fabushi Beta" if is_beta else "Fabushi"
    icon_name = "AppIcon-Beta.ico" if is_beta else "AppIcon.ico"

    repo_root = Path(__file__).resolve().parent.parent
    bin_dir = Path(args.bin_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    desktop_exe = bin_dir / "fabushi-desktop.exe"
    if not desktop_exe.is_file():
        raise FileNotFoundError(f"Missing required Windows desktop binary: {desktop_exe}")

    zip_name = f"Fabushi-{version}-windows-{args.arch}.zip"
    setup_base = f"Fabushi-{version}-windows-{args.arch}-setup"
    setup_name = f"{setup_base}.exe"
    zip_path = out_dir / zip_name
    setup_path = out_dir / setup_name

    with tempfile.TemporaryDirectory(prefix="fabushi_win_stage_") as tmp:
        stage_dir = Path(tmp) / "stage"
        stage_bin = stage_dir / "bin"
        stage_bin.mkdir(parents=True)

        shutil.copy2(desktop_exe, stage_dir / "Fabushi.exe")
        for src_name, dst_name in BIN_COPIES:
            src = bin_dir / src_name
            if src.is_file():
                shutil.copy2(src, stage_bin / dst_name)

        for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
            p = repo_root / doc
            if p.is_file():
                shutil.copy2(p, stage_dir / doc)
        deploy_src = repo_root / "deploy"
        if deploy_src.is_dir():
            shutil.copytree(deploy_src, stage_dir / "deploy")
        assets_src = repo_root / "assets"
        if assets_src.is_dir():
            shutil.copytree(assets_src, stage_dir / "assets")

        # 1. Portable ZIP
        if zip_path.exists():
            zip_path.unlink()
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
            for item in sorted(stage_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, item.relative_to(stage_dir).as_posix())

        # 2. Inno Setup 6 GUI Installer (.exe)
        iscc = find_iscc()
        if iscc is None:
            if args.require_installer:
                raise RuntimeError("Inno Setup 6 (ISCC.exe) not found!")
            print("[package_windows] Warning: ISCC.exe not found; skipping setup.exe", flush=True)
        else:
            iss_file = repo_root / "scripts" / "windows" / "FabushiSetup.iss"
            icon_path = repo_root / "assets" / "icons" / icon_name
            cmd = [
                iscc,
                f"/DAppVersion={version}",
                f"/DAppName={app_name}",
                f"/DInstallDirName={app_name}",
                f"/DStageDir={stage_dir}",
                f"/DOutDir={out_dir}",
                f"/DOutBaseFilename={setup_base}",
                f"/DIconPath={icon_path}",
                str(iss_file),
            ]
            print(f"[package_windows] $ {' '.join(cmd)}", flush=True)
            subprocess.run(cmd, check=True)

    # 3. Standalone fabushi-remote-daemon.exe (matching gpui-fabushi release asset parity)
    daemon_src = bin_dir / "fabushi-remote-daemon.exe"
    daemon_name = f"fabushi-remote-daemon-{tag}-windows-{args.arch}.exe"
    daemon_out = out_dir / daemon_name
    if daemon_src.is_file():
        shutil.copy2(daemon_src, daemon_out)

    base_url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}"
    zip_sha = sha256_file(zip_path)
    zip_size = zip_path.stat().st_size
    checksum_lines = []
    entry: dict[str, object] = {
        "zip_url": f"{base_url}/{zip_name}",
        "zip_sha256": zip_sha,
        "zip_size": zip_size,
    }
    if setup_path.is_file():
        setup_sha = sha256_file(setup_path)
        entry["pkg_url"] = f"{base_url}/{setup_name}"
        entry["pkg_sha256"] = setup_sha
        checksum_lines.append(f"{setup_sha}  {setup_name}")
    checksum_lines.append(f"{zip_sha}  {zip_name}")
    if daemon_out.is_file():
        checksum_lines.append(f"{sha256_file(daemon_out)}  {daemon_name}")

    latest_win = {
        "version": version,
        "tag_name": tag,
        "published_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "release_notes": f"Blood-Fabushi {tag} (Windows {args.arch})",
        "platforms": {
            "windows-x86_64": entry,
            "windows-x64": entry,
            "win32-x64": entry,
        },
    }
    (out_dir / "latest-windows.json").write_text(json.dumps(latest_win, indent=2) + "\n", encoding="utf-8")
    (out_dir / "SHA256SUMS-windows.txt").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    print("[package_windows] Generated Windows installers:", setup_name, zip_name, "latest-windows.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
