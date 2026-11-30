#!/usr/bin/env python3
"""Validate Homebrew formula metadata, platforms, URLs, SHA-256 digests, archive safety, binary headers, and README sync."""
from __future__ import annotations

import argparse
import dataclasses
import glob
import hashlib
import io
import os
import platform
import posixpath
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Callable

_RUBY_BLOCK_OPEN_RE = re.compile(
    r"^\s*(?:if|unless|case|while|until|for|def|class|module|begin)\b"
)
_RUBY_DO_OPEN_RE = re.compile(r"\bdo(?:\s*\|[^|]*\|)?\s*$")
_RUBY_END_RE = re.compile(r"^\s*end\b")
_URL_LINE_RE = re.compile(r'^\s*url\s+"', re.MULTILINE)
_SHA_LINE_RE = re.compile(r'^\s*sha256\s+"', re.MULTILINE)
_URL_LINE_CAPTURE_RE = re.compile(r'^[ \t]*url\s+"(https://[^"]+)"[ \t]*$')
_SHA_LINE_CAPTURE_RE = re.compile(r'^[ \t]*sha256\s+"([0-9a-f]{64})"[ \t]*$')
_RUST_BUILD_DEP_RE = re.compile(r'^[ \t]*depends_on\s+"rust"\s*=>\s*:build\b')
_URL_SHA_PAIR_RE = re.compile(
    r'^\s*url\s+"(https://[^"]+)"\s*\n\s*sha256\s+"([0-9a-f]{64})"',
    re.MULTILINE,
)

_ARM_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:aarch64|arm64)(?![a-z0-9])")
_X64_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:x86_64|amd64)(?![a-z0-9])")
_MACOS_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:apple-darwin|darwin|macos|osx)(?![a-z0-9])")
_LINUX_TOKEN_RE = re.compile(r"(?<![a-z0-9])linux(?![a-z0-9])")

_ELF_MAGIC = b"\x7fELF"
_ELFCLASS64 = 2
_EM_X86_64 = 62
_EM_AARCH64 = 183

_MH_MAGIC_64 = 0xFEEDFACF
_MH_CIGAM_64 = 0xCFFAEDFE
_FAT_MAGIC = 0xCAFEBABE
_FAT_CIGAM = 0xBEBAFECA
_FAT_MAGIC_64 = 0xCAFEBABF
_FAT_CIGAM_64 = 0xBFBAFECA
_CPU_TYPE_X86_64 = 0x01000007
_CPU_TYPE_ARM64 = 0x0100000C

_EXPECTED_PLATFORMS = frozenset(
    {
        ("macos", "arm64"),
        ("macos", "x86_64"),
        ("linux", "arm64"),
        ("linux", "x86_64"),
    }
)

_SEMVER_RE = re.compile(
    r"^(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)"
    r"(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*)?"
    r"(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$"
)
_DESC_ARTICLE_RE = re.compile(r"^(?:a|an|the)\s+", re.IGNORECASE)
_URL_CORE_VERSION_RE = re.compile(r"(?<![A-Za-z0-9])v(\d+\.\d+\.\d+)(?![.\d])")
_GITHUB_RELEASE_TAG_RE = re.compile(r"/releases/download/([^/]+)/")
_GITHUB_ARCHIVE_TAG_RE = re.compile(
    r"/archive/refs/tags/([^/]+?)(?:\.tar\.(?:gz|xz|bz2|zst)|\.tgz|\.zip)$"
)
_README_SEMVER_RE = re.compile(
    r"(?<![A-Za-z0-9._-])v?((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?)(?![A-Za-z0-9_-]|\.\d)"
)
_SPDX_TOKEN_RE = re.compile(r"\(|\)|[^\s()]+")
_MANPAGE_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*[A-Za-z0-9_.-]+\s*\}\}|@@[A-Z][A-Z0-9_]+@@|__[A-Z][A-Z0-9_]+__|%%[A-Z][A-Z0-9_]+%%"
)

_VALID_SPDX_LICENSES = frozenset(
    {
        "0BSD",
        "AGPL-3.0-only",
        "AGPL-3.0-or-later",
        "Apache-2.0",
        "Artistic-2.0",
        "BSD-2-Clause",
        "BSD-3-Clause",
        "BSL-1.0",
        "BlueOak-1.0.0",
        "CC-BY-4.0",
        "CC-BY-SA-4.0",
        "CC0-1.0",
        "EPL-2.0",
        "EUPL-1.2",
        "GPL-2.0-only",
        "GPL-2.0-or-later",
        "GPL-3.0-only",
        "GPL-3.0-or-later",
        "ISC",
        "LGPL-2.1-only",
        "LGPL-2.1-or-later",
        "LGPL-3.0-only",
        "LGPL-3.0-or-later",
        "MIT",
        "MIT-0",
        "MPL-2.0",
        "NCSA",
        "OFL-1.1",
        "PostgreSQL",
        "Python-2.0",
        "UPL-1.0",
        "Unlicense",
        "WTFPL",
        "Zlib",
    }
)
_VALID_SPDX_EXCEPTIONS = frozenset(
    {
        "Autoconf-exception-2.0",
        "Autoconf-exception-3.0",
        "Bison-exception-2.2",
        "Classpath-exception-2.0",
        "Font-exception-2.0",
        "GCC-exception-3.1",
        "LLVM-exception",
        "Libtool-exception",
        "Swift-exception",
    }
)


@dataclasses.dataclass(frozen=True)
class PlatformArtifact:
    os_name: str
    arch: str
    url: str
    sha256: str
    is_source_archive: bool
    has_rust_build_dep: bool


def expected_class_name(path: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0]
    return "".join(part.capitalize() for part in stem.split("-"))


def formula_name(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _strip_ruby_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for idx, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and (in_single or in_double):
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            return line[:idx]
    return line


def extract_ruby_block(text: str, opener_pattern: str) -> str | None:
    opener_re = re.compile(opener_pattern)
    lines = text.splitlines()
    start_idx: int | None = None
    for idx, line in enumerate(lines):
        code = _strip_ruby_comment(line)
        if opener_re.search(code):
            start_idx = idx
            break
    if start_idx is None:
        return None

    collected: list[str] = [lines[start_idx]]
    depth = 1
    for line in lines[start_idx + 1 :]:
        collected.append(line)
        code = _strip_ruby_comment(line).rstrip()
        if not code.strip():
            continue
        if _RUBY_END_RE.match(code):
            depth -= 1
            if depth == 0:
                return "\n".join(collected)
        elif _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
            depth += 1
    return None


def parse_platform_branches(text: str) -> list[PlatformArtifact]:
    """Parse (os, arch) artifact branches inside on_macos and on_linux blocks."""
    lines = text.splitlines()
    branches: list[PlatformArtifact] = []

    current_os: str | None = None
    os_depth = 0
    arch_if_depth: int | None = None
    if_primary_arch: str | None = None
    current_arch: str | None = None
    arch_block_depth: int | None = None
    branch_start_idx: int | None = None

    def _branch_has_rust_dep(start_i: int, end_i: int) -> bool:
        for scan_i in range(start_i, end_i):
            scan_code = _strip_ruby_comment(lines[scan_i]).rstrip()
            if _RUST_BUILD_DEP_RE.match(scan_code):
                return True
        return False

    idx = 0
    while idx < len(lines):
        code = _strip_ruby_comment(lines[idx]).rstrip()
        stripped = code.strip()
        if not stripped:
            idx += 1
            continue

        if current_os is None:
            if re.match(r"^\s*on_macos\s+do\b", code):
                current_os = "macos"
                os_depth = 1
            elif re.match(r"^\s*on_linux\s+do\b", code):
                current_os = "linux"
                os_depth = 1
            idx += 1
            continue

        if _RUBY_END_RE.match(code):
            if arch_block_depth is not None and os_depth == arch_block_depth:
                current_arch = None
                arch_block_depth = None
                branch_start_idx = None
            if arch_if_depth is not None and os_depth == arch_if_depth:
                current_arch = None
                if_primary_arch = None
                arch_if_depth = None
                branch_start_idx = None
            os_depth -= 1
            if os_depth == 0:
                current_os = None
            idx += 1
            continue

        if re.match(r"^\s*if\s+Hardware::CPU\.arm\?", code):
            os_depth += 1
            arch_if_depth = os_depth
            if_primary_arch = "arm64"
            current_arch = "arm64"
            branch_start_idx = idx + 1
            idx += 1
            continue

        if re.match(r"^\s*if\s+Hardware::CPU\.intel\?", code):
            os_depth += 1
            arch_if_depth = os_depth
            if_primary_arch = "x86_64"
            current_arch = "x86_64"
            branch_start_idx = idx + 1
            idx += 1
            continue

        if arch_if_depth is not None and os_depth == arch_if_depth:
            if re.match(r"^\s*elsif\s+Hardware::CPU\.arm\?", code):
                current_arch = "arm64"
                branch_start_idx = idx + 1
                idx += 1
                continue
            if re.match(r"^\s*elsif\s+Hardware::CPU\.intel\?", code):
                current_arch = "x86_64"
                branch_start_idx = idx + 1
                idx += 1
                continue
            if re.match(r"^\s*else\b", code):
                if if_primary_arch == "arm64":
                    current_arch = "x86_64"
                elif if_primary_arch == "x86_64":
                    current_arch = "arm64"
                branch_start_idx = idx + 1
                idx += 1
                continue

        if re.match(r"^\s*on_arm\s+do\b", code):
            os_depth += 1
            arch_block_depth = os_depth
            current_arch = "arm64"
            branch_start_idx = idx + 1
            idx += 1
            continue

        if re.match(r"^\s*on_intel\s+do\b", code):
            os_depth += 1
            arch_block_depth = os_depth
            current_arch = "x86_64"
            branch_start_idx = idx + 1
            idx += 1
            continue

        if _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
            os_depth += 1
            idx += 1
            continue

        url_m = _URL_LINE_CAPTURE_RE.match(code)
        if url_m and current_arch is not None and idx + 1 < len(lines):
            next_code = _strip_ruby_comment(lines[idx + 1]).rstrip()
            sha_m = _SHA_LINE_CAPTURE_RE.match(next_code)
            if sha_m:
                url = url_m.group(1)
                sha = sha_m.group(1)
                # Find end of this branch body to inspect depends_on directives.
                scan = idx + 2
                while scan < len(lines):
                    scan_code = _strip_ruby_comment(lines[scan]).rstrip()
                    if not scan_code.strip():
                        scan += 1
                        continue
                    if (
                        _RUBY_END_RE.match(scan_code)
                        or re.match(r"^\s*(?:else|elsif)\b", scan_code)
                        or _URL_LINE_CAPTURE_RE.match(scan_code)
                    ):
                        break
                    scan += 1

                start_scan = branch_start_idx if branch_start_idx is not None else idx
                has_rust = _branch_has_rust_dep(start_scan, scan)
                is_source = "/archive/refs/tags/" in url
                branches.append(
                    PlatformArtifact(
                        os_name=current_os,
                        arch=current_arch,
                        url=url,
                        sha256=sha,
                        is_source_archive=is_source,
                        has_rust_build_dep=has_rust,
                    )
                )
                idx += 2
                continue

        idx += 1

    return branches


def validate_platform_block(path: str, os_name: str, block: str | None) -> None:
    assert block is not None, f"{path}: missing or unclosed '{os_name} do ... end' block"

    has_arm_if = bool(re.search(r"\bHardware::CPU\.arm\?", block))
    has_intel_if = bool(re.search(r"\bHardware::CPU\.intel\?", block))
    has_else = bool(re.search(r"^\s*else\b", block, re.MULTILINE))
    has_on_arm = bool(re.search(r"^\s*on_arm\s+do\b", block, re.MULTILINE))
    has_on_intel = bool(re.search(r"^\s*on_intel\s+do\b", block, re.MULTILINE))

    covers_both_arches = (
        (has_arm_if or has_intel_if)
        and (has_else or (has_arm_if and has_intel_if))
    ) or (has_on_arm and has_on_intel)
    assert covers_both_arches, (
        f"{path}: {os_name} block must cover both arm and intel architectures"
    )

    block_url_count = len(_URL_LINE_RE.findall(block))
    assert block_url_count >= 2, (
        f"{path}: {os_name} block must declare url entries for both arm and intel "
        f"(found {block_url_count})"
    )


def validate_branch_alignment(
    path: str, text: str, branches: list[PlatformArtifact]
) -> None:
    """Verify every (os, arch) branch aligns with its URL target and Rust build dep."""
    seen_targets: set[tuple[str, str]] = set()
    for branch in branches:
        target = (branch.os_name, branch.arch)
        assert target not in seen_targets, (
            f"{path}: duplicate platform branch for ({branch.os_name}, {branch.arch})"
        )
        seen_targets.add(target)

        if branch.is_source_archive:
            assert branch.has_rust_build_dep, (
                f"{path}: ({branch.os_name}, {branch.arch}) source archive "
                f"{branch.url} is missing 'depends_on \"rust\" => :build'"
            )
            continue

        assert not branch.has_rust_build_dep, (
            f"{path}: ({branch.os_name}, {branch.arch}) prebuilt archive "
            f"{branch.url} has stray 'depends_on \"rust\" => :build'"
        )

        basename = posixpath.basename(urllib.parse.urlparse(branch.url).path).lower()
        has_macos = bool(_MACOS_TOKEN_RE.search(basename))
        has_linux = bool(_LINUX_TOKEN_RE.search(basename))
        assert has_macos != has_linux, (
            f"{path}: ({branch.os_name}, {branch.arch}) prebuilt url '{basename}' "
            "must unambiguously specify macOS or Linux"
        )
        url_os = "macos" if has_macos else "linux"
        assert url_os == branch.os_name, (
            f"{path}: ({branch.os_name}, {branch.arch}) branch uses {url_os} url '{basename}'"
        )

        has_universal = "universal" in basename
        if not (branch.os_name == "macos" and has_universal):
            has_arm = bool(_ARM_TOKEN_RE.search(basename))
            has_x64 = bool(_X64_TOKEN_RE.search(basename))
            assert has_arm != has_x64, (
                f"{path}: ({branch.os_name}, {branch.arch}) prebuilt url '{basename}' "
                "must unambiguously specify arm64 or x86_64"
            )
            url_arch = "arm64" if has_arm else "x86_64"
            assert url_arch == branch.arch, (
                f"{path}: ({branch.os_name}, {branch.arch}) branch uses "
                f"{url_arch} url '{basename}'"
            )

    missing_targets = sorted(_EXPECTED_PLATFORMS - seen_targets)
    assert not missing_targets, (
        f"{path}: missing (os, arch) branch coverage for {missing_targets}"
    )

    seen_urls: dict[str, PlatformArtifact] = {}
    for branch in branches:
        prev_url = seen_urls.get(branch.url)
        if prev_url is not None:
            same_source_archive = (
                prev_url.is_source_archive and branch.is_source_archive
            )
            same_universal_macos = (
                prev_url.os_name == "macos"
                and branch.os_name == "macos"
                and "universal"
                in posixpath.basename(urllib.parse.urlparse(branch.url).path).lower()
            )
            assert same_source_archive or same_universal_macos, (
                f"{path}: duplicate url {branch.url} shared by "
                f"({prev_url.os_name}, {prev_url.arch}) and ({branch.os_name}, {branch.arch})"
            )
        else:
            seen_urls[branch.url] = branch

    seen_digests: dict[str, PlatformArtifact] = {}
    for branch in branches:
        prev = seen_digests.get(branch.sha256)
        if prev is not None:
            same_source_archive = (
                prev.is_source_archive
                and branch.is_source_archive
                and prev.url == branch.url
            )
            same_universal_macos = (
                prev.os_name == "macos"
                and branch.os_name == "macos"
                and prev.url == branch.url
                and "universal" in posixpath.basename(
                    urllib.parse.urlparse(branch.url).path
                ).lower()
            )
            assert same_source_archive or same_universal_macos, (
                f"{path}: duplicate sha256 {branch.sha256} shared by "
                f"({prev.os_name}, {prev.arch}) and ({branch.os_name}, {branch.arch})"
            )
        else:
            seen_digests[branch.sha256] = branch

    if not any(branch.is_source_archive for branch in branches):
        has_any_rust_dep = any(
            _RUST_BUILD_DEP_RE.match(_strip_ruby_comment(line).rstrip())
            for line in text.splitlines()
        )
        assert not has_any_rust_dep, (
            f"{path}: prebuilt-only formula contains stray 'depends_on \"rust\" => :build'"
        )


def extract_bin_installs(path: str, install_block: str, bin_name: str) -> list[str]:
    """Extract and validate bin.install declarations inside def install."""
    found: list[str] = []
    for raw_line in install_block.splitlines():
        code = _strip_ruby_comment(raw_line).strip()
        if not re.search(r"\bbin\.install\b", code):
            continue
        rename_m = re.fullmatch(
            r'bin\.install\s+(["\'])([^"\']+)\1\s*=>\s*(["\'])([^"\']+)\3',
            code,
        )
        if rename_m:
            target = rename_m.group(4).strip()
        else:
            direct_m = re.fullmatch(r'bin\.install\s+(["\'])([^"\']+)\1', code)
            assert direct_m, f"{path}: malformed bin.install line: {raw_line.strip()!r}"
            raw_target = direct_m.group(2).strip()
            assert raw_target and ".." not in re.split(r"[/\\]", raw_target), (
                f"{path}: unsafe bin.install target {raw_target!r}"
            )
            target = posixpath.basename(raw_target)
        assert target == bin_name, (
            f"{path}: bin.install target {target!r} does not match expected "
            f"formula binary {bin_name!r}"
        )
        found.append(target)

    assert found, (
        f"{path}: def install must install expected binary '{bin_name}' via bin.install"
    )
    return found


def extract_man1_installs(path: str, install_block: str, bin_name: str) -> list[str]:
    """Extract and validate any man1.install targets declared in def install."""
    allowed = {f"{bin_name}.1", f"man/{bin_name}.1"}
    found: list[str] = []
    seen: set[str] = set()

    for raw_line in install_block.splitlines():
        code = _strip_ruby_comment(raw_line).rstrip()
        if not re.search(r"\bman1\.install\b", code):
            continue
        m = re.fullmatch(r'^\s*man1\.install\s+(["\'])([^"\']+)\1\s*$', code)
        assert m, f"{path}: malformed man1.install line: {raw_line.strip()!r}"
        relpath = m.group(2)
        assert relpath in allowed, (
            f"{path}: man1.install target {relpath!r} must be "
            f"'{bin_name}.1' or 'man/{bin_name}.1'"
        )
        assert relpath not in seen, (
            f"{path}: duplicate man1.install target {relpath!r}"
        )
        seen.add(relpath)
        found.append(relpath)

    return found


def has_man1_test_assertion(test_block: str, man_basename: str) -> bool:
    """Return True if test do asserts that man1/<man_basename> exists."""
    escaped = re.escape(man_basename)
    predicate_re = re.compile(
        rf'\bassert_predicate\s+\(?\s*man1\s*/\s*(["\']){escaped}\1\s*\)?\s*,\s*:exist\?'
    )
    exist_method_re = re.compile(
        rf'\bassert\b.*\(?\s*man1\s*/\s*(["\']){escaped}\1\s*\)?\.exist\?'
    )
    file_exist_re = re.compile(
        rf'\bassert\b.*File\.exist\?\(\s*man1\s*/\s*(["\']){escaped}\1\s*\)'
    )
    for raw_line in test_block.splitlines():
        code = _strip_ruby_comment(raw_line)
        if (
            predicate_re.search(code)
            or exist_method_re.search(code)
            or file_exist_re.search(code)
        ):
            return True
    return False


def _is_safe_tar_relpath(raw_path: str) -> bool:
    if not raw_path or raw_path.startswith(("/", "\\")):
        return False
    if re.match(r"^[A-Za-z]:", raw_path):
        return False
    parts = re.split(r"[/\\]", raw_path)
    return ".." not in parts


def validate_tar_safety(tar: tarfile.TarFile, context: str) -> list[tarfile.TarInfo]:
    """Validate every tar member path and link target stays safely within extraction root."""
    members = tar.getmembers()
    assert members, f"{context}: archive is empty"

    for member in members:
        name = member.name
        assert _is_safe_tar_relpath(name), (
            f"{context}: unsafe archive member path {name!r}"
        )
        assert not (member.isdev() or member.isfifo()), (
            f"{context}: special device/FIFO member not allowed: {name!r}"
        )

        if member.issym() or member.islnk():
            target = member.linkname
            assert target and not target.startswith(("/", "\\")), (
                f"{context}: unsafe absolute link target {target!r} for {name!r}"
            )
            assert not re.match(r"^[A-Za-z]:", target), (
                f"{context}: unsafe drive link target {target!r} for {name!r}"
            )
            if member.issym():
                member_norm = posixpath.normpath(name)
                base_dir = posixpath.dirname(member_norm)
                resolved = posixpath.normpath(
                    posixpath.join(base_dir, target) if base_dir else target
                )
                assert resolved != ".." and not resolved.startswith("../"), (
                    f"{context}: symlink {name!r} -> {target!r} escapes extraction root"
                )
            else:
                assert _is_safe_tar_relpath(target), (
                    f"{context}: hardlink {name!r} -> {target!r} escapes extraction root"
                )

    return members


def validate_binary_header(
    data: bytes, expected_os: str, expected_arch: str, context: str
) -> None:
    """Validate native ELF64 or Mach-O 64-bit / Fat Mach-O header matches (os, arch)."""
    assert len(data) >= 20, f"{context}: binary too small ({len(data)} bytes)"

    if expected_os == "linux":
        assert data[:4] == _ELF_MAGIC, (
            f"{context}: expected ELF magic (\\x7fELF), got {data[:4]!r}"
        )
        ei_class = data[4]
        assert ei_class == _ELFCLASS64, (
            f"{context}: expected ELF64 (EI_CLASS=2), got EI_CLASS={ei_class}"
        )
        ei_data = data[5]
        assert ei_data in {1, 2}, f"{context}: invalid ELF endianness EI_DATA={ei_data}"
        endian = "<" if ei_data == 1 else ">"
        (e_machine,) = struct.unpack_from(f"{endian}H", data, 18)
        expected_machine = _EM_AARCH64 if expected_arch == "arm64" else _EM_X86_64
        assert e_machine == expected_machine, (
            f"{context}: ELF64 e_machine mismatch for {expected_arch}: "
            f"got {e_machine}, expected {expected_machine}"
        )
        return

    if expected_os == "macos":
        expected_cputype = (
            _CPU_TYPE_ARM64 if expected_arch == "arm64" else _CPU_TYPE_X86_64
        )
        (magic_be,) = struct.unpack_from(">I", data, 0)

        if magic_be in {_MH_MAGIC_64, _MH_CIGAM_64}:
            endian = ">" if magic_be == _MH_MAGIC_64 else "<"
            (cputype,) = struct.unpack_from(f"{endian}I", data, 4)
            assert cputype == expected_cputype, (
                f"{context}: Mach-O 64-bit cputype mismatch for {expected_arch}: "
                f"got 0x{cputype:08x}, expected 0x{expected_cputype:08x}"
            )
            return

        fat_specs = {
            _FAT_MAGIC: (">", 20),
            _FAT_CIGAM: ("<", 20),
            _FAT_MAGIC_64: (">", 32),
            _FAT_CIGAM_64: ("<", 32),
        }
        if magic_be in fat_specs:
            endian, entry_size = fat_specs[magic_be]
            (nfat_arch,) = struct.unpack_from(f"{endian}I", data, 4)
            assert 1 <= nfat_arch <= 64, (
                f"{context}: invalid Fat Mach-O slice count {nfat_arch}"
            )
            header_end = 8 + nfat_arch * entry_size
            assert len(data) >= header_end, (
                f"{context}: truncated Fat Mach-O header ({len(data)} < {header_end})"
            )
            cputypes = {
                struct.unpack_from(f"{endian}I", data, 8 + i * entry_size)[0]
                for i in range(nfat_arch)
            }
            assert expected_cputype in cputypes, (
                f"{context}: Fat Mach-O missing cputype 0x{expected_cputype:08x} "
                f"for {expected_arch} (found {[hex(c) for c in sorted(cputypes)]})"
            )
            return

        raise AssertionError(
            f"{context}: expected Mach-O 64-bit or Fat Mach-O magic, got 0x{magic_be:08x}"
        )

    raise AssertionError(f"{context}: unsupported OS {expected_os!r}")


def extract_archive_relpaths(
    members: list[tarfile.TarInfo],
) -> dict[str, tarfile.TarInfo]:
    """Return archive regular-file paths relative to Homebrew's unpacked root directory."""
    file_entries: list[tuple[str, tarfile.TarInfo]] = []
    for member in members:
        if not member.isfile():
            continue
        norm = posixpath.normpath(member.name).removeprefix("./")
        file_entries.append((norm, member))

    if file_entries and all("/" in p for p, _ in file_entries):
        top_dirs = {p.split("/", 1)[0] for p, _ in file_entries}
        if len(top_dirs) == 1 and next(iter(top_dirs)) not in {
            "man",
            "bin",
            "share",
            "doc",
        }:
            return {p.split("/", 1)[1]: m for p, m in file_entries}

    return dict(file_entries)


def extract_zip_relpaths(
    zf: zipfile.ZipFile, context: str
) -> dict[str, zipfile.ZipInfo]:
    """Validate zip member path safety and return relative file paths mapped to ZipInfo."""
    infos = zf.infolist()
    assert infos, f"{context}: zip archive is empty"
    file_entries: list[tuple[str, zipfile.ZipInfo]] = []
    for info in infos:
        raw_name = info.filename
        cleaned = raw_name.rstrip("/")
        if cleaned:
            assert _is_safe_tar_relpath(cleaned), (
                f"{context}: unsafe zip archive member path {raw_name!r}"
            )
        if info.is_dir():
            continue
        norm = posixpath.normpath(raw_name).removeprefix("./")
        file_entries.append((norm, info))

    if file_entries and all("/" in p for p, _ in file_entries):
        top_dirs = {p.split("/", 1)[0] for p, _ in file_entries}
        if len(top_dirs) == 1 and next(iter(top_dirs)) not in {
            "man",
            "bin",
            "share",
            "doc",
        }:
            return {p.split("/", 1)[1]: info for p, info in file_entries}

    return dict(file_entries)


def _tokenize_roff_args(raw_args: str, context: str) -> list[str]:
    """Split roff macro arguments respecting double-quoted strings."""
    args: list[str] = []
    idx = 0
    n = len(raw_args)
    while idx < n:
        while idx < n and raw_args[idx].isspace():
            idx += 1
        if idx >= n:
            break
        if raw_args[idx] == '"':
            idx += 1
            buf: list[str] = []
            closed = False
            while idx < n:
                ch = raw_args[idx]
                if ch == '"':
                    if idx + 1 < n and raw_args[idx + 1] == '"':
                        buf.append('"')
                        idx += 2
                        continue
                    closed = True
                    idx += 1
                    break
                buf.append(ch)
                idx += 1
            assert closed, f"{context}: unclosed double quote in roff line: {raw_args!r}"
            args.append("".join(buf))
        else:
            start = idx
            while idx < n and not raw_args[idx].isspace():
                idx += 1
            args.append(raw_args[start:idx])
    return args


def validate_manpage_bytes(
    data: bytes,
    binary_name: str,
    context: str,
    *,
    run_groff: bool = True,
    groff_bin: str | None = None,
) -> str:
    """Validate man(1) UTF-8 encoding, .TH/.SH structure, placeholders, and optional groff roff lint."""
    assert data, f"{context}: manpage is empty"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AssertionError(f"{context}: manpage is not valid UTF-8: {exc}") from exc
    assert "\x00" not in text, f"{context}: manpage contains NUL byte"

    lines = text.splitlines()
    first_content_idx: int | None = None
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith(('.\\"', "'\\\"")):
            continue
        first_content_idx = idx
        break

    assert first_content_idx is not None, f"{context}: manpage contains no content"
    th_line = lines[first_content_idx].rstrip()
    assert re.match(r"^\.TH\s+", th_line), (
        f"{context}: manpage must start with a '.TH <NAME> 1' header, got {th_line!r}"
    )
    th_args = _tokenize_roff_args(th_line[3:].strip(), context)
    assert len(th_args) >= 2, (
        f"{context}: malformed .TH header (expected at least name and section): {th_line!r}"
    )
    th_name = th_args[0].replace(r"\-", "-")
    th_section = th_args[1]
    assert th_name.lower() == binary_name.lower(), (
        f"{context}: .TH title {th_args[0]!r} does not match expected binary {binary_name!r}"
    )
    assert th_section == "1", (
        f"{context}: .TH section must be '1' for man(1), got {th_section!r}"
    )

    headings: list[str] = []
    in_name_section = False
    name_section_has_body = False
    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped == ".":
            raise AssertionError(
                f"{context}: line {line_no} contains a lone '.' broken roff macro token"
            )
        if re.match(r"^\.TH\s*$", raw_line):
            raise AssertionError(f"{context}: line {line_no} contains an empty .TH macro")
        if re.match(r"^\.SH\s*$", raw_line):
            raise AssertionError(f"{context}: line {line_no} contains an empty .SH heading")

        placeholder_m = _MANPAGE_PLACEHOLDER_RE.search(raw_line)
        assert placeholder_m is None, (
            f"{context}: line {line_no} contains raw template placeholder "
            f"{placeholder_m.group(0)!r}"
        )

        if re.match(r"^\.SH\s+", raw_line):
            sh_args = _tokenize_roff_args(raw_line[3:].strip(), f"{context} line {line_no}")
            assert sh_args and sh_args[0].strip(), (
                f"{context}: line {line_no} has empty .SH heading title"
            )
            heading = " ".join(sh_args).strip().upper()
            headings.append(heading)
            in_name_section = heading == "NAME"
            continue

        if in_name_section and stripped and not stripped.startswith('.\\"'):
            name_section_has_body = True

    assert "NAME" in headings, f"{context}: manpage is missing required '.SH NAME' section"
    assert name_section_has_body, f"{context}: manpage '.SH NAME' section has no body"
    assert "SYNOPSIS" in headings, (
        f"{context}: manpage is missing required '.SH SYNOPSIS' section"
    )

    if not run_groff:
        return "structural-ok"

    groff_path = groff_bin if groff_bin is not None else shutil.which("groff")
    if not groff_path:
        return "groff-unavailable"

    proc = subprocess.run(
        [groff_path, "-Tutf8", "-man", "-ww", "-z"],
        input=data,
        capture_output=True,
        timeout=30,
        check=False,
    )
    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    assert proc.returncode == 0 and not stderr_text, (
        f"{context}: groff reported roff warning/error (rc={proc.returncode}): {stderr_text}"
    )
    return "groff-ok"


def validate_archive_manpages(
    data: bytes,
    expected_manpages: tuple[str, ...] | list[str],
    binary_name: str,
    context: str,
    *,
    is_zip: bool = False,
    run_groff: bool = True,
    groff_bin: str | None = None,
) -> list[str]:
    """Extract and validate declared man(1) files from a .tar.gz or .zip archive."""
    assert expected_manpages, f"{context}: no man1.install targets declared to verify"
    statuses: list[str] = []

    if is_zip:
        try:
            with zipfile.ZipFile(io.BytesIO(data), mode="r") as zf:
                relpaths = extract_zip_relpaths(zf, context)
                for man_relpath in expected_manpages:
                    man_info = relpaths.get(man_relpath)
                    assert man_info is not None, (
                        f"{context}: zip archive does not contain declared manpage "
                        f"'{man_relpath}'"
                    )
                    man_bytes = zf.read(man_info)
                    assert len(man_bytes) > 0, (
                        f"{context}: declared manpage '{man_relpath}' is empty"
                    )
                    statuses.append(
                        validate_manpage_bytes(
                            man_bytes,
                            binary_name=binary_name,
                            context=f"{context} ({man_relpath})",
                            run_groff=run_groff,
                            groff_bin=groff_bin,
                        )
                    )
        except zipfile.BadZipFile as exc:
            raise AssertionError(f"{context}: invalid zip archive: {exc}") from exc
        return statuses

    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            members = validate_tar_safety(tar, context)
            relpaths_tar = extract_archive_relpaths(members)
            for man_relpath in expected_manpages:
                man_member = relpaths_tar.get(man_relpath)
                assert man_member is not None, (
                    f"{context}: prebuilt archive does not contain declared manpage "
                    f"'{man_relpath}'"
                )
                assert man_member.size > 0, (
                    f"{context}: declared manpage '{man_relpath}' is empty"
                )
                extracted = tar.extractfile(man_member)
                assert extracted is not None, (
                    f"{context}: could not read declared manpage '{man_relpath}' from archive"
                )
                man_bytes = extracted.read()
                statuses.append(
                    validate_manpage_bytes(
                        man_bytes,
                        binary_name=binary_name,
                        context=f"{context} ({man_relpath})",
                        run_groff=run_groff,
                        groff_bin=groff_bin,
                    )
                )
    except tarfile.TarError as exc:
        raise AssertionError(f"{context}: invalid gzip tar archive: {exc}") from exc

    return statuses


def validate_archive_bytes(
    data: bytes,
    binary_name: str,
    branch: PlatformArtifact,
    context: str,
    expected_manpages: tuple[str, ...] | list[str] = (),
    *,
    verify_manpages: bool = False,
    run_groff: bool = True,
    groff_bin: str | None = None,
) -> list[str]:
    """Inspect a downloaded .tar.gz archive for path safety, Cargo.toml, binary headers, and manpages."""
    manpage_statuses: list[str] = []
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            members = validate_tar_safety(tar, context)

            if branch.is_source_archive:
                has_cargo = any(
                    m.isfile() and posixpath.basename(m.name) == "Cargo.toml"
                    for m in members
                )
                assert has_cargo, f"{context}: source archive does not contain Cargo.toml"
                return manpage_statuses

            relpaths = extract_archive_relpaths(members)
            for man_relpath in expected_manpages:
                man_member = relpaths.get(man_relpath)
                assert man_member is not None, (
                    f"{context}: prebuilt archive does not contain declared manpage "
                    f"'{man_relpath}'"
                )
                assert man_member.size > 0, (
                    f"{context}: declared manpage '{man_relpath}' is empty"
                )
                if verify_manpages:
                    man_file = tar.extractfile(man_member)
                    assert man_file is not None, (
                        f"{context}: could not read declared manpage '{man_relpath}'"
                    )
                    manpage_statuses.append(
                        validate_manpage_bytes(
                            man_file.read(),
                            binary_name=binary_name,
                            context=f"{context} ({man_relpath})",
                            run_groff=run_groff,
                            groff_bin=groff_bin,
                        )
                    )

            bin_member = next(
                (
                    m
                    for m in members
                    if m.isfile() and posixpath.basename(m.name) == binary_name
                ),
                None,
            )
            assert bin_member is not None, (
                f"{context}: prebuilt archive does not contain binary '{binary_name}'"
            )
            extracted = tar.extractfile(bin_member)
            assert extracted is not None, (
                f"{context}: could not read binary '{binary_name}' from archive"
            )
            bin_bytes = extracted.read()
    except tarfile.TarError as exc:
        raise AssertionError(f"{context}: invalid gzip tar archive: {exc}") from exc

    validate_binary_header(
        bin_bytes,
        expected_os=branch.os_name,
        expected_arch=branch.arch,
        context=context,
    )
    return manpage_statuses


def _is_retryable_http_status(code: int) -> bool:
    return code == 429 or 500 <= code <= 599


def download_artifact(
    url: str,
    timeout: int = 60,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
    token: str | None = None,
) -> bytes:
    """Download a release artifact with optional GITHUB_TOKEN auth and bounded retry/backoff."""
    headers = {"User-Agent": "homebrew-tap-ci"}
    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved_token and urllib.parse.urlparse(url).hostname in {
        "api.github.com",
        "github.com",
        "objects.githubusercontent.com",
    }:
        headers["Authorization"] = f"Bearer {resolved_token}"

    req = urllib.request.Request(url, headers=headers)
    attempt = 0
    while True:
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if not _is_retryable_http_status(exc.code) or attempt >= max_retries:
                raise
            delay = backoff_base * (2**attempt)
            retry_after = exc.headers.get("Retry-After") if exc.headers else None
            if retry_after and retry_after.strip().isdigit() and backoff_base > 0:
                delay = min(max(delay, float(retry_after.strip())), 10.0)
            exc.close()
            sleep_fn(delay)
            attempt += 1
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt >= max_retries:
                raise
            sleep_fn(backoff_base * (2**attempt))
            attempt += 1


def validate_spdx_license(expression: str) -> bool:
    """Return True if expression is a valid SPDX license identifier or compound expression."""
    tokens = _SPDX_TOKEN_RE.findall(expression.strip())
    if not tokens:
        return False

    pos = 0

    def parse_expr() -> bool:
        if not parse_term():
            return False
        nonlocal pos
        while pos < len(tokens) and tokens[pos] in {"AND", "OR"}:
            pos += 1
            if not parse_term():
                return False
        return True

    def parse_term() -> bool:
        nonlocal pos
        if pos >= len(tokens):
            return False
        tok = tokens[pos]
        if tok == "(":
            pos += 1
            if not parse_expr():
                return False
            if pos >= len(tokens) or tokens[pos] != ")":
                return False
            pos += 1
            return True
        if tok not in _VALID_SPDX_LICENSES:
            return False
        pos += 1
        if pos < len(tokens) and tokens[pos] == "WITH":
            pos += 1
            if pos >= len(tokens) or tokens[pos] not in _VALID_SPDX_EXCEPTIONS:
                return False
            pos += 1
        return True

    return parse_expr() and pos == len(tokens)


def extract_desc(path: str, text: str, name: str | None = None) -> str:
    """Extract and validate Homebrew strict audit rules for desc."""
    target_name = formula_name(path) if name is None else name
    for raw_line in text.splitlines():
        code = _strip_ruby_comment(raw_line).strip()
        m = re.fullmatch(r'desc\s+(["\'])(.*)\1', code)
        if not m:
            continue
        desc = m.group(2)
        assert desc.strip(), f"{path}: desc must be non-empty"
        assert desc == desc.strip(), (
            f"{path}: desc must not have leading or trailing whitespace: {desc!r}"
        )
        assert len(desc) <= 80, f"{path}: desc exceeds 80 chars ({len(desc)})"
        assert desc[0].isupper(), (
            f"{path}: desc must start with an uppercase letter, got {desc!r}"
        )
        assert not desc.endswith("."), f"{path}: desc should not end with a period"
        assert not desc.endswith("!"), (
            f"{path}: desc should not end with an exclamation mark"
        )
        assert not _DESC_ARTICLE_RE.match(desc), (
            f"{path}: desc should not start with an article ('A', 'An', or 'The'): {desc!r}"
        )
        name_variants = {target_name}
        if "-" in target_name:
            name_variants.add(target_name.replace("-", " "))
        if "_" in target_name:
            name_variants.add(target_name.replace("_", " "))
        for variant in sorted(name_variants):
            if re.search(
                rf"(?<![A-Za-z0-9]){re.escape(variant)}(?![A-Za-z0-9])",
                desc,
                re.IGNORECASE,
            ):
                raise AssertionError(
                    f"{path}: desc should not repeat formula name {target_name!r}: {desc!r}"
                )
        return desc
    raise AssertionError(f"{path}: missing desc")


def extract_version(path: str, text: str) -> str:
    """Extract and validate that version is a valid SemVer string."""
    for raw_line in text.splitlines():
        code = _strip_ruby_comment(raw_line).strip()
        m = re.fullmatch(r'version\s+(["\'])([^"\']*)\1', code)
        if m:
            version = m.group(2)
            assert _SEMVER_RE.fullmatch(version), (
                f"{path}: version must be valid SemVer (MAJOR.MINOR.PATCH), got {version!r}"
            )
            return version
    raise AssertionError(f"{path}: missing version")


def extract_homepage(path: str, text: str) -> str:
    """Extract and validate that homepage is a well-formed https:// URL."""
    for raw_line in text.splitlines():
        code = _strip_ruby_comment(raw_line).strip()
        m = re.fullmatch(r'homepage\s+(["\'])([^"\']*)\1', code)
        if m:
            url = m.group(2)
            parsed = urllib.parse.urlparse(url)
            assert (
                parsed.scheme == "https"
                and bool(parsed.hostname)
                and not any(ch.isspace() for ch in url)
            ), f"{path}: homepage must be a valid https:// URL, got {url!r}"
            return url
    raise AssertionError(f"{path}: missing https homepage")


def extract_license(path: str, text: str) -> str:
    """Extract and validate that license is present and a valid SPDX expression."""
    for raw_line in text.splitlines():
        code = _strip_ruby_comment(raw_line).strip()
        m = re.fullmatch(r'license\s+(["\'])([^"\']*)\1', code)
        if m:
            value = m.group(2).strip()
            assert value, f"{path}: license must be non-empty"
            assert validate_spdx_license(value), (
                f"{path}: invalid SPDX license {value!r}"
            )
            return value
    raise AssertionError(f"{path}: missing license")


def validate_url_version(path: str, url: str, version: str) -> None:
    """Validate that an artifact URL is valid HTTPS and references only the exact formula version."""
    parsed = urllib.parse.urlparse(url)
    assert (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not any(ch.isspace() for ch in url)
    ), f"{path}: artifact url must be a valid https:// URL, got {url!r}"

    expected_tag = f"v{version}"
    rel_m = _GITHUB_RELEASE_TAG_RE.search(parsed.path)
    if rel_m is not None:
        assert rel_m.group(1) == expected_tag, (
            f"{path}: url {url} release tag {rel_m.group(1)!r} does not match {expected_tag!r}"
        )
    arch_m = _GITHUB_ARCHIVE_TAG_RE.search(parsed.path)
    if arch_m is not None:
        assert arch_m.group(1) == expected_tag, (
            f"{path}: url {url} archive tag {arch_m.group(1)!r} does not match {expected_tag!r}"
        )

    assert re.search(rf"(?<![A-Za-z0-9])v{re.escape(version)}(?![0-9]|\.\d)", url), (
        f"{path}: url {url} does not reference v{version}"
    )

    core_version = version.split("-", 1)[0].split("+", 1)[0]
    for found_core in _URL_CORE_VERSION_RE.findall(parsed.path):
        assert found_core == core_version, (
            f"{path}: url {url} embeds mismatched version 'v{found_core}', expected 'v{version}'"
        )


def validate_test_block(
    path: str,
    test_block: str,
    bin_name: str,
    version: str,
    expected_manpages: list[str],
) -> None:
    """Validate that test do exercises --version on the installed binary and checks man1 pages."""
    active_lines = [
        _strip_ruby_comment(raw_line)
        for raw_line in test_block.splitlines()
        if _strip_ruby_comment(raw_line).strip()
    ]
    active_code = "\n".join(active_lines)

    has_version_ref = bool(
        re.search(rf"(?<!\d){re.escape(version)}(?!\d)", active_code)
        or re.search(r"\bversion\.to_s\b|#\{version\}", active_code)
    )
    assert has_version_ref, (
        f"{path}: test do block does not reference declared version '{version}'"
    )

    escaped_bin = re.escape(bin_name)
    has_version_cmd = any(
        re.search(r"--version\b", line)
        and (
            re.search(rf"#\{{bin\}}/{escaped_bin}\b", line)
            or re.search(rf'\bbin\s*/\s*(["\']){escaped_bin}\1', line)
        )
        for line in active_lines
    )
    assert has_version_cmd, (
        f"{path}: test do block must execute '{bin_name} --version' via bin"
    )

    for man_relpath in expected_manpages:
        man_basename = posixpath.basename(man_relpath)
        assert has_man1_test_assertion(test_block, man_basename), (
            f'{path}: test do block must assert man1/"{man_basename}" exists '
            f'(declared via man1.install "{man_relpath}")'
        )


def _fetch_verified_archive(
    path: str,
    branch: PlatformArtifact,
    downloaded_cache: dict[str, bytes],
) -> tuple[bytes, bool]:
    """Download or retrieve a cached release archive and verify its exact SHA-256."""
    if branch.url in downloaded_cache:
        return downloaded_cache[branch.url], True

    data = download_artifact(branch.url)
    got_sha = hashlib.sha256(data).hexdigest()
    if got_sha != branch.sha256:
        raise AssertionError(
            f"{path}: SHA-256 mismatch for {branch.url}: "
            f"got {got_sha}, expected {branch.sha256}"
        )
    downloaded_cache[branch.url] = data
    return data, False


def validate_formula(
    path: str,
    verify_sha: bool = False,
    *,
    verify_manpages: bool = False,
    downloaded_cache: dict[str, bytes] | None = None,
) -> int:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    cls = expected_class_name(path)
    assert re.search(rf"\bclass\s+{re.escape(cls)}\s+<\s+Formula\b", text), (
        f"{path}: expected 'class {cls} < Formula'"
    )

    bin_name = formula_name(path)
    extract_desc(path, text, bin_name)

    version = extract_version(path, text)
    extract_homepage(path, text)
    extract_license(path, text)

    install_block = extract_ruby_block(text, r"^\s*def\s+install\b")
    assert install_block is not None, f"{path}: missing or unclosed def install block"

    extract_bin_installs(path, install_block, bin_name)
    expected_manpages = extract_man1_installs(path, install_block, bin_name)
    if verify_manpages:
        assert expected_manpages, (
            f"{path}: def install must declare man1.install for '{bin_name}.1'"
        )

    test_block = extract_ruby_block(text, r"^\s*test\s+do\b")
    assert test_block is not None, f"{path}: missing or unclosed test do block"
    validate_test_block(path, test_block, bin_name, version, expected_manpages)

    validate_platform_block(
        path, "on_macos", extract_ruby_block(text, r"^\s*on_macos\s+do\b")
    )
    validate_platform_block(
        path, "on_linux", extract_ruby_block(text, r"^\s*on_linux\s+do\b")
    )

    url_count = len(_URL_LINE_RE.findall(text))
    sha_count = len(_SHA_LINE_RE.findall(text))
    pairs = _URL_SHA_PAIR_RE.findall(text)
    assert url_count > 0, f"{path}: no url entries found"
    assert len(pairs) == url_count, (
        f"{path}: matched {len(pairs)} valid (url, sha256) pair(s) for {url_count} "
        "url line(s); check for missing, non-HTTPS, or malformed 64-char hex sha256"
    )
    assert sha_count == len(pairs), (
        f"{path}: found {sha_count} sha256 line(s) for {len(pairs)} matched "
        "(url, sha256) pair(s)"
    )

    branches = parse_platform_branches(text)
    assert len(branches) == len(pairs), (
        f"{path}: parsed {len(branches)} platform branch(es) for {len(pairs)} "
        "(url, sha256) pair(s)"
    )
    validate_branch_alignment(path, text, branches)

    cache = downloaded_cache if downloaded_cache is not None else {}
    groff_unavailable_noted = False
    for branch in branches:
        validate_url_version(path, branch.url, version)
        if verify_sha:
            data, was_cached = _fetch_verified_archive(path, branch, cache)
            if not was_cached:
                print(
                    f"  OK {path} [{branch.os_name}/{branch.arch}]: "
                    f"{branch.url} ({len(data)} bytes, sha256={branch.sha256[:12]}...)"
                )

            statuses = validate_archive_bytes(
                data,
                binary_name=bin_name,
                branch=branch,
                context=f"{path} [{branch.os_name}/{branch.arch}]",
                expected_manpages=expected_manpages,
                verify_manpages=verify_manpages,
            )
            if "groff-unavailable" in statuses and not groff_unavailable_noted:
                print(
                    "  NOTE: groff not installed; ran UTF-8, .TH, and .SH man(1) checks only."
                )
                groff_unavailable_noted = True

    if verify_manpages and not verify_sha:
        prebuilt_branches = [b for b in branches if not b.is_source_archive]
        assert prebuilt_branches, (
            f"{path}: no prebuilt archive branch found to verify manpages"
        )
        chosen = prebuilt_branches[0]
        try:
            host_os, host_arch = detect_host_platform()
        except AssertionError:
            host_os, host_arch = "", ""
        for candidate in prebuilt_branches:
            if candidate.os_name == host_os and candidate.arch == host_arch:
                chosen = candidate
                break

        data, _ = _fetch_verified_archive(path, chosen, cache)
        is_zip = urllib.parse.urlparse(chosen.url).path.lower().endswith(".zip")
        statuses = validate_archive_manpages(
            data,
            expected_manpages=expected_manpages,
            binary_name=bin_name,
            context=f"{path} [{chosen.os_name}/{chosen.arch}]",
            is_zip=is_zip,
        )
        mode_label = (
            "groff-ok"
            if all(s == "groff-ok" for s in statuses)
            else "structural-only (groff not installed)"
        )
        print(
            f"  MAN {path} [{chosen.os_name}/{chosen.arch}]: "
            f"{', '.join(expected_manpages)} ({mode_label})"
        )

    return len(pairs)


def detect_host_platform() -> tuple[str, str]:
    os_map = {"linux": "linux", "darwin": "macos"}
    arch_map = {"x86_64": "x86_64", "amd64": "x86_64", "aarch64": "arm64", "arm64": "arm64"}
    host_os = os_map.get(sys.platform)
    host_arch = arch_map.get(platform.machine().lower())
    if host_os is None or host_arch is None:
        raise AssertionError(
            f"Unsupported host platform for native smoke test: "
            f"{sys.platform}/{platform.machine()}"
        )
    return host_os, host_arch


def smoke_test_native(
    formula_dir: str = "Formula",
    *,
    verify_manpages: bool = True,
    downloaded_cache: dict[str, bytes] | None = None,
) -> int:
    """Download (or reuse cached), verify binary + manpages, and execute native prebuilt formulas."""
    host_os, host_arch = detect_host_platform()
    formulas = sorted(glob.glob(os.path.join(formula_dir, "*.rb")))
    assert formulas, f"No formulas found in {os.path.join(formula_dir, '*.rb')}"

    cache = downloaded_cache if downloaded_cache is not None else {}
    groff_unavailable_noted = False
    tested = 0
    for path in formulas:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        name = formula_name(path)
        version = extract_version(path, text)
        install_block = extract_ruby_block(text, r"^\s*def\s+install\b")
        expected_manpages = (
            extract_man1_installs(path, install_block, name)
            if install_block is not None
            else []
        )
        if verify_manpages:
            assert expected_manpages, (
                f"{path}: def install must declare man1.install for '{name}.1'"
            )

        branches = parse_platform_branches(text)
        branch = next(
            (b for b in branches if b.os_name == host_os and b.arch == host_arch),
            None,
        )
        assert branch is not None, (
            f"{path}: missing ({host_os}, {host_arch}) branch for native smoke test"
        )
        if branch.is_source_archive:
            print(
                f"SKIP {name:12s} {version} ({host_os}/{host_arch}): "
                "uses Cargo source fallback"
            )
            continue

        data, _ = _fetch_verified_archive(path, branch, cache)
        statuses = validate_archive_bytes(
            data,
            binary_name=name,
            branch=branch,
            context=f"{path} [{host_os}/{host_arch}]",
            expected_manpages=expected_manpages,
            verify_manpages=verify_manpages,
        )
        if "groff-unavailable" in statuses and not groff_unavailable_noted:
            print(
                "NOTE: groff not installed; ran UTF-8, .TH, and .SH man(1) checks only."
            )
            groff_unavailable_noted = True

        with tempfile.TemporaryDirectory(prefix=f"smoke-{name}-") as tmp_dir:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
                tar.extractall(tmp_dir, filter="data")
            bin_path: str | None = None
            for root, _, files in os.walk(tmp_dir):
                if name in files:
                    bin_path = os.path.join(root, name)
                    break
            assert bin_path is not None, (
                f"{path}: extracted archive did not contain binary '{name}'"
            )
            os.chmod(bin_path, 0o755)
            proc = subprocess.run(
                [bin_path, "--version"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            assert proc.returncode == 0, (
                f"{path}: '{name} --version' exited {proc.returncode}: {proc.stderr}"
            )
            assert version in proc.stdout, (
                f"{path}: '{name} --version' output {proc.stdout!r} "
                f"did not contain version {version!r}"
            )
            man_note = ""
            if verify_manpages and statuses:
                man_note = (
                    " [man1 groff-ok]"
                    if all(s == "groff-ok" for s in statuses)
                    else " [man1 structural-ok]"
                )
            print(
                f"PASS {name:12s} {version} ({host_os}/{host_arch}): "
                f"{proc.stdout.strip()}{man_note}"
            )
            tested += 1

    assert tested > 0, (
        f"No prebuilt formulas found to smoke test on {host_os}/{host_arch}"
    )
    return tested


def _parse_readme_table_rows(
    readme_text: str,
) -> tuple[dict[str, str], dict[int, str]]:
    entries: dict[str, str] = {}
    table_row_formulas: dict[int, str] = {}
    in_table = False
    seen_separator = False

    for line_no, raw_line in enumerate(readme_text.splitlines(), start=1):
        line = raw_line.strip()
        if not line.startswith("|"):
            if in_table:
                break
            continue

        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 2:
            if in_table:
                break
            continue

        if not in_table:
            if cells[0].lower() == "formula" and cells[1].lower() == "version":
                in_table = True
            continue

        if not seen_separator:
            if all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                seen_separator = True
                continue
            break

        name = cells[0].strip("`").strip()
        version = cells[1].strip("`").strip()
        assert name, "README.md: empty formula name in Formulas table"
        assert version, f"README.md: empty version for formula '{name}'"
        assert name not in entries, f"README.md: duplicate formula entry '{name}'"
        entries[name] = version
        table_row_formulas[line_no] = name

    return entries, table_row_formulas


def parse_readme_formulas(readme_text: str) -> dict[str, str]:
    entries, _ = _parse_readme_table_rows(readme_text)
    return entries


def find_stale_readme_versions(
    readme_text: str,
    formula_versions: dict[str, str],
    table_row_formulas: dict[int, str] | None = None,
) -> list[str]:
    """Return descriptions of any stale SemVer strings anywhere in README.md."""
    if table_row_formulas is None:
        _, table_row_formulas = _parse_readme_table_rows(readme_text)

    current_versions = set(formula_versions.values())
    stale: list[str] = []

    for line_no, line in enumerate(readme_text.splitlines(), start=1):
        row_formula = table_row_formulas.get(line_no)
        for m in _README_SEMVER_RE.finditer(line):
            found = m.group(1)
            raw_token = m.group(0)
            if row_formula is not None:
                expected = formula_versions.get(row_formula)
                if expected is not None and found != expected:
                    stale.append(
                        f"line {line_no}: stale version {raw_token!r} on '{row_formula}' row "
                        f"(expected {expected!r})"
                    )
                continue

            if found not in current_versions:
                stale.append(
                    f"line {line_no}: stale version {raw_token!r} does not match any "
                    f"current formula version ({', '.join(sorted(current_versions))})"
                )
                continue

            for fname, expected in sorted(formula_versions.items()):
                if found == expected:
                    continue
                if re.search(
                    rf"(?<![A-Za-z0-9_-]){re.escape(fname)}"
                    rf"(?:/releases/(?:tag|download)/|[@\s:=]+)"
                    rf"v?{re.escape(found)}(?![A-Za-z0-9_-]|\.\d)",
                    line,
                ):
                    stale.append(
                        f"line {line_no}: stale version {raw_token!r} for formula '{fname}' "
                        f"(expected {expected!r})"
                    )

    return stale


def validate_readme(readme_path: str, formula_versions: dict[str, str]) -> None:
    assert os.path.isfile(readme_path), f"Missing README file: {readme_path}"
    with open(readme_path, encoding="utf-8") as fh:
        readme_text = fh.read()

    readme_versions, table_row_formulas = _parse_readme_table_rows(readme_text)
    assert readme_versions, (
        f"{readme_path}: missing '| Formula | Version |' table with formula entries"
    )

    missing = sorted(set(formula_versions) - set(readme_versions))
    assert not missing, (
        f"{readme_path}: missing formula(s) from table: {', '.join(missing)}"
    )

    extra = sorted(set(readme_versions) - set(formula_versions))
    assert not extra, (
        f"{readme_path}: table lists unknown formula(s) not in Formula/*.rb: "
        f"{', '.join(extra)}"
    )

    mismatches = [
        f"{name} (README={readme_versions[name]}, Formula={formula_versions[name]})"
        for name in sorted(formula_versions)
        if readme_versions[name] != formula_versions[name]
    ]
    assert not mismatches, (
        f"{readme_path}: version drift detected: {', '.join(mismatches)}"
    )

    stale = find_stale_readme_versions(readme_text, formula_versions, table_row_formulas)
    assert not stale, (
        f"{readme_path}: stale version reference(s) detected: {'; '.join(stale)}"
    )


def validate_tap(
    formula_dir: str = "Formula",
    readme_path: str | None = "README.md",
    verify_sha: bool = False,
    *,
    verify_manpages: bool = False,
    downloaded_cache: dict[str, bytes] | None = None,
) -> tuple[int, int]:
    formulas = sorted(glob.glob(os.path.join(formula_dir, "*.rb")))
    if not formulas:
        raise AssertionError(f"No formulas found in {os.path.join(formula_dir, '*.rb')}")

    cache = downloaded_cache if downloaded_cache is not None else {}
    total_pairs = 0
    formula_versions: dict[str, str] = {}
    for path in formulas:
        total_pairs += validate_formula(
            path,
            verify_sha=verify_sha,
            verify_manpages=verify_manpages,
            downloaded_cache=cache,
        )
        with open(path, encoding="utf-8") as fh:
            formula_versions[formula_name(path)] = extract_version(path, fh.read())

    if readme_path is not None:
        validate_readme(readme_path, formula_versions)

    return len(formulas), total_pairs


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verify-sha",
        action="store_true",
        help="Download each unique release URL, verify SHA-256, tar safety, and binary headers.",
    )
    parser.add_argument(
        "--verify-manpages",
        action="store_true",
        help="Verify declared man1.install man(1) pages inside release archives (UTF-8, .TH/.SH structure, and groff -man -ww -z when installed).",
    )
    parser.add_argument(
        "--smoke-native",
        action="store_true",
        help="Download, verify (including bundled manpages), and execute every prebuilt formula matching the host OS/arch.",
    )
    parser.add_argument(
        "--formula-dir",
        default="Formula",
        help="Directory containing Homebrew formula *.rb files (default: Formula).",
    )
    parser.add_argument(
        "--readme",
        default="README.md",
        help="Path to README.md for 1:1 formula/version verification (default: README.md).",
    )
    parser.add_argument(
        "--check-readme",
        action="store_true",
        help="Enforce strict README.md formula table and stale-version drift checks (enabled by default for tap validation).",
    )
    args = parser.parse_args(argv)

    try:
        downloaded_cache: dict[str, bytes] = {}
        if (
            args.smoke_native
            and not args.verify_sha
            and not args.check_readme
            and not args.verify_manpages
        ):
            tested = smoke_test_native(
                formula_dir=args.formula_dir,
                verify_manpages=True,
                downloaded_cache=downloaded_cache,
            )
            print(f"Native smoke test passed for {tested} prebuilt formula(s).")
            return 0

        formula_count, total_pairs = validate_tap(
            formula_dir=args.formula_dir,
            readme_path=args.readme,
            verify_sha=args.verify_sha,
            verify_manpages=args.verify_manpages,
            downloaded_cache=downloaded_cache,
        )
        print(
            f"Validated {formula_count} formula(s), {total_pairs} artifact entry/entries, "
            f"and {args.readme} 1:1 sync."
        )
        if args.smoke_native:
            tested = smoke_test_native(
                formula_dir=args.formula_dir,
                verify_manpages=True,
                downloaded_cache=downloaded_cache,
            )
            print(f"Native smoke test passed for {tested} prebuilt formula(s).")
    except (AssertionError, urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
