#!/usr/bin/env python3
"""
Linux installer packager for Blood-Fabushi.

Produces in --out-dir:
  1. Fabushi-{version}-linux-amd64.deb             (Debian/Ubuntu .deb installer + desktop entry + icons + systemd units)
  2. Fabushi-{version}-linux-x86_64.rpm            (Fedora/RHEL .rpm installer via rpmbuild, if available)
  3. blood-fabushi-v{version}-linux-x86_64.tar.gz  (Portable Linux tarball)
  4. SHA256SUMS-linux.txt                          (SHA-256 checksums for Linux artifacts)
"""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import stat
import subprocess
import tarfile
import tempfile
from pathlib import Path

BINARIES = [
    "fabushi-desktop",
    "fabushi-cli",
    "fabushi-server",
    "fabushi-miniapp-server",
    "fabushi-tui",
    "fabushi-remote-daemon",
    "fabushi-verify",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(f"[package_linux] $ {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=str(cwd) if cwd else None, check=True)


def desktop_entry_content(is_beta: bool) -> str:
    name = "Fabushi Beta" if is_beta else "Fabushi"
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={name}\n"
        "GenericName=Instant Messaging & AI Agent Workspace\n"
        "Comment=100% Pure-Blood Fabushi Desktop (IM, AI Agent Harness, ATProto, 3D Worlds, MiniApps)\n"
        "Exec=/usr/bin/fabushi-desktop %u\n"
        "Icon=fabushi\n"
        "Terminal=false\n"
        "Categories=Network;InstantMessaging;Chat;Development;\n"
        "MimeType=x-scheme-handler/fabushi;\n"
        "StartupWMClass=fabushi-desktop\n"
    )


def build_tarball(bin_dir: Path, repo_root: Path, out_tar: Path, version: str, arch: str) -> None:
    pkg_dir_name = f"blood-fabushi-v{version}-linux-{arch}"
    with tempfile.TemporaryDirectory(prefix="fabushi_tar_") as tmp:
        stage = Path(tmp) / pkg_dir_name
        stage.mkdir(parents=True)
        for name in BINARIES:
            src = bin_dir / name
            if src.is_file():
                dst = stage / name
                shutil.copy2(src, dst)
                make_executable(dst)
        for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
            p = repo_root / doc
            if p.is_file():
                shutil.copy2(p, stage / doc)
        deploy_src = repo_root / "deploy"
        if deploy_src.is_dir():
            shutil.copytree(deploy_src, stage / "deploy")
        assets_src = repo_root / "assets"
        if assets_src.is_dir():
            shutil.copytree(assets_src, stage / "assets")

        if out_tar.exists():
            out_tar.unlink()
        with tarfile.open(out_tar, "w:gz") as tf:
            tf.add(stage, arcname=pkg_dir_name)


def build_deb(bin_dir: Path, repo_root: Path, out_deb: Path, version: str, deb_arch: str) -> None:
    is_beta = "-" in version
    deb_version = version.replace("-", "~", 1) if "-" in version else version
    with tempfile.TemporaryDirectory(prefix="fabushi_deb_") as tmp:
        root = Path(tmp) / "pkg"
        debian = root / "DEBIAN"
        usr_bin = root / "usr" / "bin"
        apps_dir = root / "usr" / "share" / "applications"
        icon_png_dir = root / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps"
        icon_svg_dir = root / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps"
        doc_dir = root / "usr" / "share" / "doc" / "blood-fabushi"
        share_fabushi_dir = root / "usr" / "share" / "fabushi"
        systemd_dir = root / "lib" / "systemd" / "system"

        for d in (debian, usr_bin, apps_dir, icon_png_dir, icon_svg_dir, doc_dir, share_fabushi_dir, systemd_dir):
            d.mkdir(parents=True)

        total_bytes = 0
        for name in BINARIES:
            src = bin_dir / name
            if not src.is_file():
                raise FileNotFoundError(f"Missing Linux binary: {src}")
            dst = usr_bin / name
            shutil.copy2(src, dst)
            make_executable(dst)
            total_bytes += dst.stat().st_size

        # Convenient `fabushi` CLI symlink -> `fabushi-cli`
        os.symlink("fabushi-cli", usr_bin / "fabushi")

        (apps_dir / "fabushi.desktop").write_text(desktop_entry_content(is_beta), encoding="utf-8")

        png_src = repo_root / "assets" / "icons" / ("AppIcon-Beta-512.png" if is_beta else "AppIcon-512.png")
        if png_src.is_file():
            shutil.copy2(png_src, icon_png_dir / "fabushi.png")
            total_bytes += png_src.stat().st_size
        svg_src = repo_root / "assets" / "icons" / "icon.svg"
        if svg_src.is_file():
            shutil.copy2(svg_src, icon_svg_dir / "fabushi.svg")
            total_bytes += svg_src.stat().st_size

        for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
            p = repo_root / doc
            if p.is_file():
                shutil.copy2(p, doc_dir / doc)
                total_bytes += p.stat().st_size
        deploy_src = repo_root / "deploy"
        if deploy_src.is_dir():
            shutil.copytree(deploy_src, doc_dir / "deploy")
            for svc in (deploy_src / "systemd").glob("*.service"):
                shutil.copy2(svc, systemd_dir / svc.name)
        assets_src = repo_root / "assets"
        if assets_src.is_dir():
            dst_assets = share_fabushi_dir / "assets"
            shutil.copytree(assets_src, dst_assets)
            for item in dst_assets.rglob("*"):
                if item.is_file():
                    total_bytes += item.stat().st_size

        installed_kb = max(1, (total_bytes + 1023) // 1024)
        control = (
            "Package: blood-fabushi\n"
            f"Version: {deb_version}\n"
            "Section: net\n"
            "Priority: optional\n"
            f"Architecture: {deb_arch}\n"
            f"Installed-Size: {installed_kb}\n"
            "Maintainer: Fabushi <release@ombhrum.com>\n"
            "Homepage: https://github.com/bhrumom/blood-fabushi\n"
            "Depends: libc6\n"
            "Description: Blood-Fabushi 100% Pure-Blood Desktop, TUI, CLI, Server & Remote Daemon\n"
            " Complete pure-Blood refactor of gpui-fabushi with zero unsafe code,\n"
            " least-privilege capabilities, IM, AI Agent Harness, ATProto, 3D Worlds,\n"
            " Flagship Global Dharma MiniApp, WebRTC, and MCP 2025-11-25 stdio server.\n"
        )
        (debian / "control").write_text(control, encoding="utf-8")

        postinst = debian / "postinst"
        postinst.write_text(
            "#!/bin/sh\n"
            "set -e\n"
            "if command -v update-desktop-database >/dev/null 2>&1; then\n"
            "  update-desktop-database -q /usr/share/applications || true\n"
            "fi\n"
            "if command -v gtk-update-icon-cache >/dev/null 2>&1; then\n"
            "  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true\n"
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        postinst.chmod(0o755)

        if out_deb.exists():
            out_deb.unlink()
        run(["dpkg-deb", "--build", "--root-owner-group", str(root), str(out_deb)])


def build_rpm(bin_dir: Path, repo_root: Path, out_rpm: Path, version: str, rpm_arch: str) -> bool:
    if not shutil.which("rpmbuild"):
        print("[package_linux] Warning: rpmbuild not found; skipping .rpm", flush=True)
        return False

    is_beta = "-" in version
    if "-" in version:
        base_ver, pre = version.split("-", 1)
        rpm_ver = base_ver
        rpm_rel = f"0.{pre.replace('-', '.')}"
    else:
        rpm_ver = version
        rpm_rel = "1"

    with tempfile.TemporaryDirectory(prefix="fabushi_rpm_") as tmp:
        topdir = Path(tmp) / "rpmbuild"
        for sub in ("BUILD", "BUILDROOT", "RPMS", "SOURCES", "SPECS", "SRPMS"):
            (topdir / sub).mkdir(parents=True)

        src_dir = topdir / "SOURCES" / "payload"
        src_dir.mkdir(parents=True)
        for name in BINARIES:
            shutil.copy2(bin_dir / name, src_dir / name)
            make_executable(src_dir / name)
        (src_dir / "fabushi.desktop").write_text(desktop_entry_content(is_beta), encoding="utf-8")
        png_src = repo_root / "assets" / "icons" / ("AppIcon-Beta-512.png" if is_beta else "AppIcon-512.png")
        shutil.copy2(png_src, src_dir / "fabushi.png")
        svg_src = repo_root / "assets" / "icons" / "icon.svg"
        shutil.copy2(svg_src, src_dir / "fabushi.svg")
        for doc in ("README.md", "AGENTS.md", "docker-compose.yml"):
            shutil.copy2(repo_root / doc, src_dir / doc)
        shutil.copytree(repo_root / "deploy", src_dir / "deploy")
        if (repo_root / "assets").is_dir():
            shutil.copytree(repo_root / "assets", src_dir / "assets")

        spec = (
            "%define _binaries_in_noarch_packages_terminate_build 0\n"
            "%global debug_package %{nil}\n"
            "Name:           blood-fabushi\n"
            f"Version:        {rpm_ver}\n"
            f"Release:        {rpm_rel}\n"
            "Summary:        Blood-Fabushi 100% Pure-Blood Desktop, TUI, CLI, Server & Remote Daemon\n"
            "License:        MIT OR Apache-2.0\n"
            "URL:            https://github.com/bhrumom/blood-fabushi\n"
            "AutoReqProv:    no\n"
            "\n"
            "%description\n"
            "100% pure-Blood refactor of gpui-fabushi with zero unsafe code, native GPU Desktop,\n"
            "TUI, CLI + MCP 2025-11-25 stdio server, unified server, MiniApp host, and Remote Daemon.\n"
            "\n"
            "%install\n"
            "mkdir -p %{buildroot}/usr/bin\n"
            "mkdir -p %{buildroot}/usr/share/applications\n"
            "mkdir -p %{buildroot}/usr/share/icons/hicolor/512x512/apps\n"
            "mkdir -p %{buildroot}/usr/share/icons/hicolor/scalable/apps\n"
            "mkdir -p %{buildroot}/usr/share/doc/blood-fabushi\n"
            "mkdir -p %{buildroot}/usr/share/fabushi\n"
            "mkdir -p %{buildroot}/usr/lib/systemd/system\n"
            f"install -m 0755 {src_dir}/fabushi-desktop %{{buildroot}}/usr/bin/fabushi-desktop\n"
            f"install -m 0755 {src_dir}/fabushi-cli %{{buildroot}}/usr/bin/fabushi-cli\n"
            f"install -m 0755 {src_dir}/fabushi-server %{{buildroot}}/usr/bin/fabushi-server\n"
            f"install -m 0755 {src_dir}/fabushi-miniapp-server %{{buildroot}}/usr/bin/fabushi-miniapp-server\n"
            f"install -m 0755 {src_dir}/fabushi-tui %{{buildroot}}/usr/bin/fabushi-tui\n"
            f"install -m 0755 {src_dir}/fabushi-remote-daemon %{{buildroot}}/usr/bin/fabushi-remote-daemon\n"
            f"install -m 0755 {src_dir}/fabushi-verify %{{buildroot}}/usr/bin/fabushi-verify\n"
            "ln -sf fabushi-cli %{buildroot}/usr/bin/fabushi\n"
            f"install -m 0644 {src_dir}/fabushi.desktop %{{buildroot}}/usr/share/applications/fabushi.desktop\n"
            f"install -m 0644 {src_dir}/fabushi.png %{{buildroot}}/usr/share/icons/hicolor/512x512/apps/fabushi.png\n"
            f"install -m 0644 {src_dir}/fabushi.svg %{{buildroot}}/usr/share/icons/hicolor/scalable/apps/fabushi.svg\n"
            f"install -m 0644 {src_dir}/README.md %{{buildroot}}/usr/share/doc/blood-fabushi/README.md\n"
            f"install -m 0644 {src_dir}/AGENTS.md %{{buildroot}}/usr/share/doc/blood-fabushi/AGENTS.md\n"
            f"install -m 0644 {src_dir}/docker-compose.yml %{{buildroot}}/usr/share/doc/blood-fabushi/docker-compose.yml\n"
            f"cp -r {src_dir}/deploy %{{buildroot}}/usr/share/doc/blood-fabushi/deploy\n"
            f"cp -r {src_dir}/assets %{{buildroot}}/usr/share/fabushi/assets\n"
            f"install -m 0644 {src_dir}/deploy/systemd/fabushi-server.service %{{buildroot}}/usr/lib/systemd/system/fabushi-server.service\n"
            f"install -m 0644 {src_dir}/deploy/systemd/fabushi-miniapp-server.service %{{buildroot}}/usr/lib/systemd/system/fabushi-miniapp-server.service\n"
            "\n"
            "%files\n"
            "/usr/bin/fabushi\n"
            "/usr/bin/fabushi-desktop\n"
            "/usr/bin/fabushi-cli\n"
            "/usr/bin/fabushi-server\n"
            "/usr/bin/fabushi-miniapp-server\n"
            "/usr/bin/fabushi-tui\n"
            "/usr/bin/fabushi-remote-daemon\n"
            "/usr/bin/fabushi-verify\n"
            "/usr/share/applications/fabushi.desktop\n"
            "/usr/share/icons/hicolor/512x512/apps/fabushi.png\n"
            "/usr/share/icons/hicolor/scalable/apps/fabushi.svg\n"
            "/usr/share/doc/blood-fabushi\n"
            "/usr/share/fabushi\n"
            "/usr/lib/systemd/system/fabushi-server.service\n"
            "/usr/lib/systemd/system/fabushi-miniapp-server.service\n"
        )
        spec_path = topdir / "SPECS" / "blood-fabushi.spec"
        spec_path.write_text(spec, encoding="utf-8")

        run([
            "rpmbuild", "-bb",
            "--define", f"_topdir {topdir}",
            "--target", rpm_arch,
            str(spec_path),
        ])
        built_rpms = list((topdir / "RPMS").rglob("*.rpm"))
        if not built_rpms:
            raise RuntimeError("rpmbuild completed without producing an .rpm file")
        shutil.copy2(built_rpms[0], out_rpm)
        return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Package Blood-Fabushi Linux installers (.deb, .rpm, .tar.gz).")
    parser.add_argument("--version", required=True, help="Release version without leading v (e.g. 4.0.0-beta.2)")
    parser.add_argument("--arch", default="x86_64", help="Target arch (default: x86_64)")
    parser.add_argument("--bin-dir", required=True, help="Directory containing compiled Linux binaries")
    parser.add_argument("--out-dir", required=True, help="Output directory for installers")
    parser.add_argument("--require-rpm", action="store_true", help="Fail if rpmbuild is missing")
    args = parser.parse_args()

    version = args.version.strip().lstrip("v")
    deb_arch = "amd64" if args.arch == "x86_64" else args.arch
    repo_root = Path(__file__).resolve().parent.parent
    bin_dir = Path(args.bin_dir).resolve()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    deb_name = f"Fabushi-{version}-linux-{deb_arch}.deb"
    rpm_name = f"Fabushi-{version}-linux-{args.arch}.rpm"
    tar_name = f"blood-fabushi-v{version}-linux-{args.arch}.tar.gz"

    deb_path = out_dir / deb_name
    rpm_path = out_dir / rpm_name
    tar_path = out_dir / tar_name

    build_deb(bin_dir, repo_root, deb_path, version, deb_arch)
    has_rpm = build_rpm(bin_dir, repo_root, rpm_path, version, args.arch)
    if args.require_rpm and not has_rpm:
        raise RuntimeError("rpmbuild is required but not installed")
    build_tarball(bin_dir, repo_root, tar_path, version, args.arch)

    checksums = [f"{sha256_file(deb_path)}  {deb_name}"]
    if has_rpm:
        checksums.append(f"{sha256_file(rpm_path)}  {rpm_name}")
    checksums.append(f"{sha256_file(tar_path)}  {tar_name}")
    (out_dir / "SHA256SUMS-linux.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8")
    print("[package_linux] Generated Linux installers:", deb_name, (rpm_name if has_rpm else "(no rpm)"), tar_name, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
