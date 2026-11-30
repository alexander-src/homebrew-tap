#!/usr/bin/env python3
"""Check GitHub Releases for Homebrew formula drift and render safe formula bumps."""
from __future__ import annotations

import argparse
import dataclasses
import difflib
import glob
import hashlib
import io
import json
import os
import posixpath
import re
import shutil
import sys
import tarfile
import tempfile
import textwrap
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping

try:
    import validate_formulas
except ImportError:  # pragma: no cover
    from scripts import validate_formulas  # type: ignore[no-redef]

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_API_DIGEST_RE = re.compile(r"^sha256:([0-9a-fA-F]{64})$")
_SHA256SUM_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")
_VERSION_LINE_RE = re.compile(r'^([ \t]*version\s+")([^"]+)(")', re.MULTILINE)
_HOMEPAGE_LINE_RE = re.compile(r'^[ \t]*homepage\s+"(https://[^"]+)"', re.MULTILINE)
_GITHUB_REPO_RE = re.compile(r"^https://github\.com/([^/]+/[^/\s#?]+)")
_URL_LINE_CAPTURE_RE = re.compile(r'^([ \t]*url\s+")(https://[^"]+)(")([ \t]*\r?\n?)$')
_SHA_LINE_CAPTURE_RE = re.compile(
    r'^([ \t]*sha256\s+")([0-9a-fA-F]{64})(")([ \t]*\r?\n?)$'
)
_RUST_BUILD_DEP_RE = re.compile(r'^[ \t]*depends_on\s+"rust"\s*=>\s*:build\b')
_URL_SHA_PAIR_RE = re.compile(
    r'^([ \t]*url\s+")(https://[^"]+)("\s*\n[ \t]*sha256\s+")([0-9a-fA-F]{64})(")',
    re.MULTILINE,
)
_SEMVER_RE = re.compile(
    r"^[vV]?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)
_RUBY_BLOCK_OPEN_RE = re.compile(
    r"^\s*(?:if|unless|case|while|until|for|def|class|module|begin)\b"
)
_RUBY_DO_OPEN_RE = re.compile(r"\bdo(?:\s*\|[^|]*\|)?\s*$")
_RUBY_END_RE = re.compile(r"^\s*end\b")
_ARM_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:aarch64|arm64)(?![a-z0-9])")
_X64_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:x86_64|amd64)(?![a-z0-9])")
_MACOS_TOKEN_RE = re.compile(r"(?<![a-z0-9])(?:apple-darwin|darwin|macos|osx)(?![a-z0-9])")
_LINUX_TOKEN_RE = re.compile(r"(?<![a-z0-9])linux(?![a-z0-9])")

ALL_PREBUILT_PLATFORMS_TEXT = "macOS (arm64/x86_64), Linux (x86_64/arm64)"
_SUMS_ASSET_NAMES = frozenset({"SHA256SUMS", "SHA256SUMS.TXT"})


@dataclasses.dataclass(frozen=True)
class FormulaMetadata:
    name: str
    path: str
    version: str
    homepage: str
    repo: str
    artifacts: tuple[tuple[str, str], ...]


@dataclasses.dataclass(frozen=True)
class PlatformBranch:
    os_name: str
    arch: str
    url: str
    sha256: str
    url_line_idx: int
    sha_line_idx: int
    rust_dep_line_idx: int | None
    is_source_fallback: bool


@dataclasses.dataclass(frozen=True)
class UpdateCheckResult:
    formula: FormulaMetadata
    latest_tag: str
    latest_version: str
    comparison: int  # -1 = outdated, 0 = up-to-date, 1 = ahead
    release_url: str

    @property
    def status(self) -> str:
        if self.comparison < 0:
            return "outdated"
        if self.comparison > 0:
            return "ahead"
        return "up-to-date"


def normalize_version(version: str) -> str:
    cleaned = version.strip()
    if cleaned.startswith(("v", "V")):
        cleaned = cleaned[1:]
    if not cleaned:
        raise ValueError(f"Invalid empty version: {version!r}")
    return cleaned


def _parse_semver(version: str) -> tuple[tuple[int, ...], tuple[str, ...] | None]:
    m = _SEMVER_RE.match(version.strip())
    if not m:
        raise ValueError(f"Unsupported version format: {version!r}")
    core = tuple(int(part) for part in m.group(1).split("."))
    prerelease = tuple(m.group(2).split(".")) if m.group(2) is not None else None
    return core, prerelease


def _compare_prerelease(left: tuple[str, ...], right: tuple[str, ...]) -> int:
    for a, b in zip(left, right):
        if a == b:
            continue
        a_num = a.isdigit()
        b_num = b.isdigit()
        if a_num and b_num:
            return -1 if int(a) < int(b) else 1
        if a_num != b_num:
            # Per SemVer 2.0.0 section 11.4.3, numeric identifiers have lower precedence.
            return -1 if a_num else 1
        return -1 if a < b else 1
    if len(left) == len(right):
        return 0
    return -1 if len(left) < len(right) else 1


def compare_versions(current: str, latest: str) -> int:
    """Compare two version strings; return -1 if current < latest, 0 if equal, 1 if >."""
    cur_core, cur_pre = _parse_semver(current)
    lat_core, lat_pre = _parse_semver(latest)

    max_len = max(len(cur_core), len(lat_core))
    cur_padded = cur_core + (0,) * (max_len - len(cur_core))
    lat_padded = lat_core + (0,) * (max_len - len(lat_core))
    if cur_padded != lat_padded:
        return -1 if cur_padded < lat_padded else 1

    if cur_pre is None and lat_pre is None:
        return 0
    if cur_pre is None:
        return 1
    if lat_pre is None:
        return -1
    return _compare_prerelease(cur_pre, lat_pre)


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse a SHA256SUMS.txt file into {asset_basename: lowercase_sha256}."""
    digests: dict[str, str] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = _SHA256SUM_LINE_RE.match(line)
        if not m:
            raise ValueError(f"Malformed SHA256SUMS line {line_no}: {raw_line!r}")
        digest = m.group(1).lower()
        asset_path = m.group(2).strip()
        asset_name = os.path.basename(asset_path)
        if not asset_name:
            raise ValueError(f"Missing filename on SHA256SUMS line {line_no}: {raw_line!r}")
        if asset_name in digests and digests[asset_name] != digest:
            raise ValueError(
                f"Conflicting SHA-256 digests for '{asset_name}' on line {line_no}"
            )
        digests[asset_name] = digest
    return digests


def extract_formula_metadata(path: str, text: str | None = None) -> FormulaMetadata:
    """Extract name, version, homepage, GitHub owner/repo, and (url, sha256) pairs."""
    if text is None:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()

    name = os.path.splitext(os.path.basename(path))[0]

    ver_m = _VERSION_LINE_RE.search(text)
    if not ver_m:
        raise ValueError(f"{path}: missing version declaration")
    version = ver_m.group(2)

    hp_m = _HOMEPAGE_LINE_RE.search(text)
    if not hp_m:
        raise ValueError(f"{path}: missing https homepage declaration")
    homepage = hp_m.group(1)

    repo_m = _GITHUB_REPO_RE.match(homepage)
    if repo_m:
        repo = repo_m.group(1).removesuffix(".git").rstrip("/")
    else:
        repo = f"alexander-src/{name}"

    artifacts = tuple(
        (m.group(2), m.group(4).lower()) for m in _URL_SHA_PAIR_RE.finditer(text)
    )
    if not artifacts:
        raise ValueError(f"{path}: no (url, sha256) entries found")

    return FormulaMetadata(
        name=name,
        path=path,
        version=version,
        homepage=homepage,
        repo=repo,
        artifacts=artifacts,
    )


def _classify_asset_platform(asset_name: str) -> tuple[tuple[str, str], int] | None:
    low = asset_name.lower()
    if not low.endswith(".tar.gz"):
        return None

    if _MACOS_TOKEN_RE.search(low):
        os_name = "macos"
    elif _LINUX_TOKEN_RE.search(low):
        os_name = "linux"
    else:
        return None

    if _ARM_TOKEN_RE.search(low):
        arch = "arm64"
    elif _X64_TOKEN_RE.search(low):
        arch = "x86_64"
    else:
        return None

    if os_name == "linux":
        if "linux-gnu" in low:
            priority = 0
        elif "musl" not in low:
            priority = 1
        else:
            priority = 2
    else:
        priority = 0 if "apple-darwin" in low else 1

    return (os_name, arch), priority


def match_release_platform_assets(
    release_data: Mapping[str, object],
) -> dict[tuple[str, str], str]:
    """Match prebuilt .tar.gz release assets to (os, arch) platform targets."""
    best: dict[tuple[str, str], tuple[int, str, str]] = {}
    assets = release_data.get("assets", [])
    if not isinstance(assets, list):
        return {}

    for asset in assets:
        if not isinstance(asset, Mapping):
            continue
        name = asset.get("name")
        dl_url = asset.get("browser_download_url")
        if not isinstance(name, str) or not isinstance(dl_url, str):
            continue
        classified = _classify_asset_platform(name)
        if classified is None:
            continue
        platform, priority = classified
        candidate = (priority, name, dl_url)
        current = best.get(platform)
        if current is None or candidate < current:
            best[platform] = candidate

    return {platform: entry[2] for platform, entry in best.items()}


def parse_formula_platform_branches(text: str) -> list[PlatformBranch]:
    """Parse (os, arch) url/sha256 branches inside on_macos and on_linux blocks."""
    lines = text.splitlines(keepends=True)
    branches: list[PlatformBranch] = []

    current_os: str | None = None
    os_depth = 0
    arch_if_depth: int | None = None
    if_primary_arch: str | None = None
    current_arch: str | None = None
    arch_block_depth: int | None = None

    idx = 0
    while idx < len(lines):
        raw_line = lines[idx]
        code = raw_line.rstrip("\r\n")
        stripped = code.strip()

        if not stripped or stripped.startswith("#"):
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
            if arch_if_depth is not None and os_depth == arch_if_depth:
                current_arch = None
                if_primary_arch = None
                arch_if_depth = None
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
            idx += 1
            continue

        if re.match(r"^\s*if\s+Hardware::CPU\.intel\?", code):
            os_depth += 1
            arch_if_depth = os_depth
            if_primary_arch = "x86_64"
            current_arch = "x86_64"
            idx += 1
            continue

        if arch_if_depth is not None and os_depth == arch_if_depth:
            if re.match(r"^\s*elsif\s+Hardware::CPU\.arm\?", code):
                current_arch = "arm64"
                idx += 1
                continue
            if re.match(r"^\s*elsif\s+Hardware::CPU\.intel\?", code):
                current_arch = "x86_64"
                idx += 1
                continue
            if re.match(r"^\s*else\b", code):
                if if_primary_arch == "arm64":
                    current_arch = "x86_64"
                elif if_primary_arch == "x86_64":
                    current_arch = "arm64"
                idx += 1
                continue

        if re.match(r"^\s*on_arm\s+do\b", code):
            os_depth += 1
            arch_block_depth = os_depth
            current_arch = "arm64"
            idx += 1
            continue

        if re.match(r"^\s*on_intel\s+do\b", code):
            os_depth += 1
            arch_block_depth = os_depth
            current_arch = "x86_64"
            idx += 1
            continue

        if _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
            os_depth += 1
            idx += 1
            continue

        url_m = _URL_LINE_CAPTURE_RE.match(raw_line)
        if url_m and current_arch is not None and idx + 1 < len(lines):
            sha_m = _SHA_LINE_CAPTURE_RE.match(lines[idx + 1])
            if sha_m:
                url = url_m.group(2)
                sha = sha_m.group(2).lower()
                rust_dep_idx: int | None = None
                scan = idx + 2
                while scan < len(lines):
                    scan_code = lines[scan].rstrip("\r\n")
                    scan_stripped = scan_code.strip()
                    if not scan_stripped or scan_stripped.startswith("#"):
                        scan += 1
                        continue
                    if (
                        _RUBY_END_RE.match(scan_code)
                        or re.match(r"^\s*(?:else|elsif)\b", scan_code)
                        or _URL_LINE_CAPTURE_RE.match(lines[scan])
                    ):
                        break
                    if _RUST_BUILD_DEP_RE.match(scan_code):
                        rust_dep_idx = scan
                        break
                    scan += 1

                is_fallback = (
                    "/archive/refs/tags/" in url or rust_dep_idx is not None
                )
                branches.append(
                    PlatformBranch(
                        os_name=current_os,
                        arch=current_arch,
                        url=url,
                        sha256=sha,
                        url_line_idx=idx,
                        sha_line_idx=idx + 1,
                        rust_dep_line_idx=rust_dep_idx,
                        is_source_fallback=is_fallback,
                    )
                )
                idx += 2
                continue

        idx += 1

    return branches


def has_source_fallback(text: str) -> bool:
    """Return True if the formula still uses any source archive or Rust build dependency."""
    branches = parse_formula_platform_branches(text)
    if branches:
        return any(branch.is_source_fallback for branch in branches)
    return "/archive/refs/tags/" in text or bool(
        re.search(r'^\s*depends_on\s+"rust"\s*=>\s*:build\b', text, re.MULTILINE)
    )


def plan_updated_urls(
    text: str,
    old_version: str,
    new_version: str,
    platform_assets: Mapping[tuple[str, str], str] | None = None,
) -> list[str]:
    """Return the list of artifact URLs needed after version bump and multi-arch promotion."""
    old_ver = normalize_version(old_version)
    new_ver = normalize_version(new_version)
    assets_map = dict(platform_assets or {})
    branches = parse_formula_platform_branches(text)
    if branches:
        planned: list[str] = []
        for branch in branches:
            promoted = assets_map.get((branch.os_name, branch.arch))
            if branch.is_source_fallback and promoted is not None:
                planned.append(promoted)
            else:
                planned.append(branch.url.replace(f"v{old_ver}", f"v{new_ver}"))
        return planned

    return [
        m.group(2).replace(f"v{old_ver}", f"v{new_ver}")
        for m in _URL_SHA_PAIR_RE.finditer(text)
    ]


def _simplify_install_block(text: str) -> str:
    """Simplify Cargo.toml fallback branching in def install when no source fallback remains."""
    lines = text.splitlines(keepends=True)
    start_idx: int | None = None
    end_idx: int | None = None

    for idx, line in enumerate(lines):
        if re.match(r"^[ \t]*def\s+install\b", line):
            start_idx = idx
            depth = 1
            for j in range(idx + 1, len(lines)):
                code = lines[j].rstrip("\r\n")
                stripped = code.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue
                if _RUBY_END_RE.match(code):
                    depth -= 1
                    if depth == 0:
                        end_idx = j
                        break
                elif _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
                    depth += 1
            break

    if start_idx is None or end_idx is None:
        return text

    body_lines = lines[start_idx + 1 : end_idx]
    non_empty = [
        (i, ln)
        for i, ln in enumerate(body_lines)
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    if not non_empty:
        return text

    first_idx, first_line = non_empty[0]
    last_idx, last_line = non_empty[-1]
    if not re.match(
        r'^[ \t]*if\s+File\.exist\?\(\s*["\']Cargo\.toml["\']\s*\)\s*$',
        first_line.rstrip("\r\n"),
    ):
        return text
    if not _RUBY_END_RE.match(last_line.rstrip("\r\n")):
        return text

    # Locate the matching top-level else inside that if block.
    else_idx: int | None = None
    nested = 0
    for i in range(first_idx + 1, last_idx):
        code = body_lines[i].rstrip("\r\n")
        stripped = code.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        if _RUBY_END_RE.match(code):
            nested -= 1
        elif nested == 0 and re.match(r"^[ \t]*else\b", code):
            else_idx = i
            break
        elif _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
            nested += 1

    if else_idx is None:
        return text

    else_body = "".join(body_lines[else_idx + 1 : last_idx])
    if not else_body.strip():
        return text

    def_indent_m = re.match(r"^([ \t]*)", lines[start_idx])
    def_indent = def_indent_m.group(1) if def_indent_m else ""
    dedented = textwrap.dedent(else_body)
    reindented = "".join(
        f"{def_indent}  {ln}" if ln.strip() else ln
        for ln in dedented.splitlines(keepends=True)
    )
    return "".join(lines[: start_idx + 1]) + reindented + "".join(lines[end_idx:])


def _replace_version_in_test_block(text: str, old_ver: str, new_ver: str) -> str:
    lines = text.splitlines(keepends=True)
    start_idx: int | None = None
    end_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^\s*test\s+do\b", line):
            start_idx = idx
            depth = 1
            for j in range(idx + 1, len(lines)):
                code = lines[j].rstrip("\r\n")
                stripped = code.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue
                if _RUBY_END_RE.match(code):
                    depth -= 1
                    if depth == 0:
                        end_idx = j
                        break
                elif _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
                    depth += 1
            break

    if start_idx is None or end_idx is None:
        return text

    old_block = "".join(lines[start_idx : end_idx + 1])
    updated_block = re.sub(
        rf"(?<!\d){re.escape(old_ver)}(?!\d)",
        new_ver,
        old_block,
    )
    return "".join(lines[:start_idx]) + updated_block + "".join(lines[end_idx + 1 :])


def detect_manpage_in_archive(data: bytes, formula_name: str) -> str | None:
    """Return '<name>.1' or 'man/<name>.1' if present and non-empty in a .tar.gz archive."""
    try:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            members = tar.getmembers()
            relpaths = validate_formulas.extract_archive_relpaths(members)
    except tarfile.TarError as exc:
        raise ValueError(f"Invalid gzip tar archive while checking manpages: {exc}") from exc

    for candidate in (f"{formula_name}.1", f"man/{formula_name}.1"):
        member = relpaths.get(candidate)
        if member is not None and member.size > 0:
            return candidate
    return None


def detect_release_manpage(
    urls: Iterable[str],
    formula_name: str,
    expected_digests_by_url: Mapping[str, str] | None = None,
    expected_digests_by_asset: Mapping[str, str] | None = None,
    downloader: Callable[[str], bytes] | None = None,
    token: str | None = None,
) -> str | None:
    """Inspect one prebuilt .tar.gz from a release to detect a bundled man1 page."""
    prebuilt_url = next(
        (
            url
            for url in urls
            if "/archive/refs/tags/" not in url
            and urllib.parse.urlparse(url).path.lower().endswith(".tar.gz")
        ),
        None,
    )
    if prebuilt_url is None:
        return None

    fetch = downloader or (lambda u: download_bytes(u, token=token))
    data = fetch(prebuilt_url)

    by_url = {k: v.lower() for k, v in (expected_digests_by_url or {}).items()}
    by_asset = {
        os.path.basename(k): v.lower()
        for k, v in (expected_digests_by_asset or {}).items()
    }
    asset_name = os.path.basename(urllib.parse.urlparse(prebuilt_url).path)
    expected_sha = by_url.get(prebuilt_url) or by_asset.get(asset_name)
    if expected_sha is not None:
        actual_sha = hashlib.sha256(data).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(
                f"SHA-256 mismatch while inspecting {prebuilt_url}: "
                f"got {actual_sha}, expected {expected_sha}"
            )

    return detect_manpage_in_archive(data, formula_name)


def ensure_manpage_install(text: str, manpage_relpath: str) -> str:
    """Idempotently ensure def install contains man1.install for manpage_relpath."""
    relpath = manpage_relpath.strip()
    if not relpath or not relpath.endswith(".1"):
        raise ValueError(f"Invalid manpage relative path: {manpage_relpath!r}")
    basename = posixpath.basename(relpath)

    lines = text.splitlines(keepends=True)
    start_idx: int | None = None
    end_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^[ \t]*def\s+install\b", line):
            start_idx = idx
            depth = 1
            for j in range(idx + 1, len(lines)):
                code = lines[j].rstrip("\r\n")
                stripped = code.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue
                if _RUBY_END_RE.match(code):
                    depth -= 1
                    if depth == 0:
                        end_idx = j
                        break
                elif _RUBY_BLOCK_OPEN_RE.match(code) or _RUBY_DO_OPEN_RE.search(code):
                    depth += 1
            break

    if start_idx is None or end_idx is None:
        return text

    existing_man_re = re.compile(
        r'^([ \t]*man1\.install\s+)(["\'])([^"\']+)\2([ \t]*\r?\n?)$'
    )
    bin_install_idx: int | None = None
    bin_install_indent = "    "

    for idx in range(start_idx + 1, end_idx):
        m = existing_man_re.match(lines[idx])
        if m:
            existing_target = m.group(3)
            if existing_target == relpath:
                return text
            if posixpath.basename(existing_target) == basename:
                lines[idx] = f'{m.group(1)}"{relpath}"{m.group(4)}'
                return "".join(lines)
        bin_m = re.match(r"^([ \t]*)bin\.install\b", lines[idx])
        if bin_m:
            bin_install_idx = idx
            bin_install_indent = bin_m.group(1)

    if bin_install_idx is not None:
        insert_at = bin_install_idx + 1
        indent = bin_install_indent
    else:
        def_indent_m = re.match(r"^([ \t]*)", lines[start_idx])
        indent = (def_indent_m.group(1) if def_indent_m else "") + "  "
        insert_at = end_idx

    lines.insert(insert_at, f'{indent}man1.install "{relpath}"\n')
    return "".join(lines)


def render_updated_formula(
    text: str,
    old_version: str,
    new_version: str,
    sha256_by_url: Mapping[str, str] | None = None,
    sha256_by_asset: Mapping[str, str] | None = None,
    platform_assets: Mapping[tuple[str, str], str] | None = None,
    manpage_path: str | None = None,
) -> str:
    """Return formula source updated from old_version to new_version with verified digests."""
    old_ver = normalize_version(old_version)
    new_ver = normalize_version(new_version)
    by_url = {k: v.lower() for k, v in (sha256_by_url or {}).items()}
    by_asset = {os.path.basename(k): v.lower() for k, v in (sha256_by_asset or {}).items()}
    assets_map = dict(platform_assets or {})

    ver_m = _VERSION_LINE_RE.search(text)
    if not ver_m or ver_m.group(2) != old_ver:
        raise ValueError(f"Formula does not declare expected version {old_ver!r}")

    updated = _VERSION_LINE_RE.sub(
        lambda m: f"{m.group(1)}{new_ver}{m.group(3)}",
        text,
        count=1,
    )

    def _resolve_sha(new_url: str, old_sha: str) -> str:
        asset_name = os.path.basename(urllib.parse.urlparse(new_url).path)
        new_sha: str | None = by_url.get(new_url)
        if new_sha is None:
            new_sha = by_asset.get(asset_name)
        if new_sha is None:
            if old_ver == new_ver:
                new_sha = old_sha.lower()
            else:
                raise ValueError(
                    f"Missing SHA-256 digest for updated artifact URL: {new_url}"
                )
        if not _SHA256_RE.fullmatch(new_sha):
            raise ValueError(
                f"Invalid SHA-256 digest {new_sha!r} for artifact URL: {new_url}"
            )
        return new_sha

    branches = parse_formula_platform_branches(updated)
    if branches and assets_map:
        lines = updated.splitlines(keepends=True)
        drop_indices: set[int] = set()
        any_fallback_remaining = False

        for branch in branches:
            promoted_url = assets_map.get((branch.os_name, branch.arch))
            if branch.is_source_fallback and promoted_url is not None:
                new_url = promoted_url
                if branch.rust_dep_line_idx is not None:
                    drop_indices.add(branch.rust_dep_line_idx)
            else:
                new_url = branch.url.replace(f"v{old_ver}", f"v{new_ver}")
                if branch.is_source_fallback:
                    any_fallback_remaining = True

            new_sha = _resolve_sha(new_url, branch.sha256)

            url_m = _URL_LINE_CAPTURE_RE.match(lines[branch.url_line_idx])
            sha_m = _SHA_LINE_CAPTURE_RE.match(lines[branch.sha_line_idx])
            if not url_m or not sha_m:
                raise ValueError("Failed to rewrite platform url/sha256 lines")

            lines[branch.url_line_idx] = (
                f"{url_m.group(1)}{new_url}{url_m.group(3)}{url_m.group(4)}"
            )
            lines[branch.sha_line_idx] = (
                f"{sha_m.group(1)}{new_sha}{sha_m.group(3)}{sha_m.group(4)}"
            )

        updated = "".join(
            line for idx, line in enumerate(lines) if idx not in drop_indices
        )
        if not any_fallback_remaining:
            updated = _simplify_install_block(updated)
    else:

        def _replace_pair(match: re.Match[str]) -> str:
            prefix, old_url, middle, old_sha, suffix = match.groups()
            new_url = old_url.replace(f"v{old_ver}", f"v{new_ver}")
            new_sha = _resolve_sha(new_url, old_sha)
            return f"{prefix}{new_url}{middle}{new_sha}{suffix}"

        updated, pair_count = _URL_SHA_PAIR_RE.subn(_replace_pair, updated)
        if pair_count == 0:
            raise ValueError("Formula contains no (url, sha256) pairs to update")

    if manpage_path is not None:
        updated = ensure_manpage_install(updated, manpage_path)

    updated = _replace_version_in_test_block(updated, old_ver, new_ver)
    return updated


def render_updated_readme(
    readme_text: str,
    formula_name: str,
    new_version: str,
    platforms: str | None = None,
) -> str:
    """Update a formula's version (and optionally Platforms) cell in README.md."""
    new_ver = normalize_version(new_version)
    if platforms is not None:
        row_re = re.compile(
            rf"^(\|\s*`?{re.escape(formula_name)}`?\s*\|\s*)(`?)([^|`\s]+)(`?)(\s*\|\s*)([^|]+?)(\s*\|.*)$",
            re.MULTILINE,
        )
        updated, count = row_re.subn(
            lambda m: (
                f"{m.group(1)}{m.group(2)}{new_ver}{m.group(4)}"
                f"{m.group(5)}{platforms}{m.group(7)}"
            ),
            readme_text,
            count=1,
        )
        if count > 0:
            return updated

    row_re = re.compile(
        rf"^(\|\s*`?{re.escape(formula_name)}`?\s*\|\s*)(`?)([^|`\s]+)(`?)(\s*\|.*)$",
        re.MULTILINE,
    )
    updated, count = row_re.subn(
        lambda m: f"{m.group(1)}{m.group(2)}{new_ver}{m.group(4)}{m.group(5)}",
        readme_text,
        count=1,
    )
    if count == 0:
        raise ValueError(f"README does not contain a table row for formula {formula_name!r}")
    return updated


def github_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": "homebrew-tap-update-checker",
        "Accept": "application/vnd.github+json",
    }
    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved_token:
        headers["Authorization"] = f"Bearer {resolved_token}"
    return headers


def _is_retryable_http_status(code: int) -> bool:
    return code == 429 or 500 <= code <= 599


def _urlopen_with_retry(
    req: urllib.request.Request,
    timeout: int,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> bytes:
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


def fetch_latest_release(
    repo: str,
    token: str | None = None,
    timeout: int = 30,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, object]:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers=github_headers(token))
    payload = _urlopen_with_retry(
        req,
        timeout=timeout,
        max_retries=max_retries,
        backoff_base=backoff_base,
        sleep_fn=sleep_fn,
    )
    return json.loads(payload.decode("utf-8"))


def download_bytes(
    url: str,
    token: str | None = None,
    timeout: int = 60,
    max_retries: int = 3,
    backoff_base: float = 0.5,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> bytes:
    headers = {"User-Agent": "homebrew-tap-update-checker"}
    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved_token and urllib.parse.urlparse(url).hostname in {
        "api.github.com",
        "github.com",
        "objects.githubusercontent.com",
    }:
        headers["Authorization"] = f"Bearer {resolved_token}"
    req = urllib.request.Request(url, headers=headers)
    return _urlopen_with_retry(
        req,
        timeout=timeout,
        max_retries=max_retries,
        backoff_base=backoff_base,
        sleep_fn=sleep_fn,
    )


def _extract_api_asset_digests(release_data: Mapping[str, object]) -> dict[str, str]:
    digests: dict[str, str] = {}
    assets = release_data.get("assets", [])
    if not isinstance(assets, list):
        return digests

    for asset in assets:
        if not isinstance(asset, Mapping):
            continue
        raw_name = asset.get("name")
        raw_digest = asset.get("digest")
        if not isinstance(raw_name, str) or not isinstance(raw_digest, str):
            continue
        cleaned_digest = raw_digest.strip()
        if not cleaned_digest:
            continue
        m = _API_DIGEST_RE.fullmatch(cleaned_digest)
        if not m:
            raise ValueError(
                f"Malformed GitHub API digest for asset '{raw_name}': {raw_digest!r}"
            )
        asset_name = os.path.basename(raw_name.strip())
        digests[asset_name] = m.group(1).lower()

    return digests


def resolve_release_digests(
    new_urls: Iterable[str],
    release_data: Mapping[str, object],
    downloader: Callable[[str], bytes] | None = None,
    token: str | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve and cross-check SHA-256 digests from GitHub API, SHA256SUMS, and downloads."""
    fetch = downloader or (lambda u: download_bytes(u, token=token))
    api_digests = _extract_api_asset_digests(release_data)
    sums_digests: dict[str, str] = {}
    sha256_by_url: dict[str, str] = {}

    assets = release_data.get("assets", [])
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, Mapping):
                continue
            name = str(asset.get("name", ""))
            dl_url = asset.get("browser_download_url")
            if isinstance(dl_url, str) and name.upper() in _SUMS_ASSET_NAMES:
                sums_bytes = fetch(dl_url)
                expected_sums_digest = api_digests.get(os.path.basename(name))
                if expected_sums_digest is not None:
                    actual_sums_digest = hashlib.sha256(sums_bytes).hexdigest()
                    if actual_sums_digest != expected_sums_digest:
                        raise ValueError(
                            f"SHA-256 mismatch for '{name}': downloaded {actual_sums_digest}, "
                            f"GitHub API digest is {expected_sums_digest}"
                        )
                parsed_sums = parse_sha256sums(sums_bytes.decode("utf-8"))
                for asset_name, digest in parsed_sums.items():
                    if asset_name in sums_digests and sums_digests[asset_name] != digest:
                        raise ValueError(
                            f"Conflicting SHA256SUMS digests for '{asset_name}'"
                        )
                    sums_digests[asset_name] = digest

    for asset_name, sums_sha in sums_digests.items():
        api_sha = api_digests.get(asset_name)
        if api_sha is not None and api_sha != sums_sha:
            raise ValueError(
                f"SHA-256 mismatch for '{asset_name}': GitHub API digest is {api_sha}, "
                f"SHA256SUMS has {sums_sha}"
            )

    sha256_by_asset = {
        name: digest
        for name, digest in {**api_digests, **sums_digests}.items()
        if name.upper() not in _SUMS_ASSET_NAMES
    }

    seen: set[str] = set()
    for url in new_urls:
        if url in seen:
            continue
        seen.add(url)
        asset_name = os.path.basename(urllib.parse.urlparse(url).path)
        if asset_name in sha256_by_asset:
            continue
        data = fetch(url)
        sha256_by_url[url] = hashlib.sha256(data).hexdigest()

    return sha256_by_url, sha256_by_asset


def validate_staged_changes(
    formula_dir: str,
    staged_formulas: Mapping[str, str],
    readme_path: str | None = None,
    staged_readme: str | None = None,
) -> None:
    """Validate all formulas and README as they will appear on disk before committing."""
    staged_by_abs = {
        os.path.abspath(path): content for path, content in staged_formulas.items()
    }
    with tempfile.TemporaryDirectory(prefix="homebrew-tap-stage-") as tmp_dir:
        tmp_formula_dir = os.path.join(tmp_dir, "Formula")
        os.makedirs(tmp_formula_dir)

        existing_paths = sorted(glob.glob(os.path.join(formula_dir, "*.rb")))
        written_names: set[str] = set()
        for existing in existing_paths:
            abs_existing = os.path.abspath(existing)
            basename = os.path.basename(existing)
            written_names.add(basename)
            if abs_existing in staged_by_abs:
                content = staged_by_abs[abs_existing]
            else:
                with open(existing, encoding="utf-8") as fh:
                    content = fh.read()
            with open(os.path.join(tmp_formula_dir, basename), "w", encoding="utf-8") as fh:
                fh.write(content)

        for abs_path, content in staged_by_abs.items():
            basename = os.path.basename(abs_path)
            if basename not in written_names:
                with open(
                    os.path.join(tmp_formula_dir, basename), "w", encoding="utf-8"
                ) as fh:
                    fh.write(content)

        tmp_readme_path: str | None = None
        if staged_readme is not None:
            tmp_readme_path = os.path.join(tmp_dir, "README.md")
            with open(tmp_readme_path, "w", encoding="utf-8") as fh:
                fh.write(staged_readme)
        elif readme_path and os.path.isfile(readme_path):
            tmp_readme_path = os.path.join(tmp_dir, "README.md")
            with open(readme_path, encoding="utf-8") as src, open(
                tmp_readme_path, "w", encoding="utf-8"
            ) as dst:
                dst.write(src.read())

        validate_formulas.validate_tap(
            formula_dir=tmp_formula_dir,
            readme_path=tmp_readme_path,
            verify_sha=False,
        )


def atomic_write_files(staged_files: Mapping[str, str]) -> None:
    """Write all staged files via same-directory temp files and os.replace."""
    prepared: list[tuple[str, str]] = []
    try:
        for target_path, content in staged_files.items():
            abs_target = os.path.abspath(target_path)
            parent_dir = os.path.dirname(abs_target)
            base_name = os.path.basename(abs_target)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=parent_dir,
                prefix=f".{base_name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_fh:
                tmp_path = tmp_fh.name
                tmp_fh.write(content)
                tmp_fh.flush()
                os.fsync(tmp_fh.fileno())
            if os.path.exists(abs_target):
                shutil.copymode(abs_target, tmp_path)
            prepared.append((tmp_path, abs_target))

        while prepared:
            tmp_path, abs_target = prepared.pop(0)
            os.replace(tmp_path, abs_target)
    except Exception:
        for tmp_path, _ in prepared:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        raise


def check_formulas(
    formula_paths: Iterable[str],
    release_fetcher: Callable[[str], Mapping[str, object]] | None = None,
    token: str | None = None,
) -> list[tuple[UpdateCheckResult, Mapping[str, object]]]:
    fetcher = release_fetcher or (lambda repo: fetch_latest_release(repo, token=token))
    results: list[tuple[UpdateCheckResult, Mapping[str, object]]] = []
    for path in formula_paths:
        meta = extract_formula_metadata(path)
        release = fetcher(meta.repo)
        tag = str(release.get("tag_name", "")).strip()
        if not tag:
            raise ValueError(f"{meta.repo}: latest release payload missing tag_name")
        latest_ver = normalize_version(tag)
        cmp = compare_versions(meta.version, latest_ver)
        release_url = str(
            release.get("html_url")
            or f"https://github.com/{meta.repo}/releases/tag/{tag}"
        )
        results.append(
            (
                UpdateCheckResult(
                    formula=meta,
                    latest_tag=tag,
                    latest_version=latest_ver,
                    comparison=cmp,
                    release_url=release_url,
                ),
                release,
            )
        )
    return results


def summarize_release_assets(release_data: Mapping[str, object]) -> dict[str, object]:
    """Return a machine-readable summary of release assets and matched platforms."""
    platform_assets = match_release_platform_assets(release_data)
    raw_assets = release_data.get("assets", [])
    asset_list = raw_assets if isinstance(raw_assets, list) else []
    has_sha256sums = any(
        isinstance(asset, Mapping)
        and str(asset.get("name", "")).upper() in _SUMS_ASSET_NAMES
        for asset in asset_list
    )
    prebuilt_platforms = {
        f"{os_name}/{arch}": os.path.basename(urllib.parse.urlparse(url).path)
        for (os_name, arch), url in sorted(platform_assets.items())
    }
    return {
        "total": len(asset_list),
        "prebuilt_platforms": prebuilt_platforms,
        "has_sha256sums": has_sha256sums,
    }


def build_json_report(
    checked: Iterable[tuple[UpdateCheckResult, Mapping[str, object]]],
) -> list[dict[str, object]]:
    """Build the JSON payload emitted by check_updates.py --json."""
    return [
        {
            "formula": res.formula.name,
            "repo": res.formula.repo,
            "current_version": res.formula.version,
            "latest_version": res.latest_version,
            "latest_tag": res.latest_tag,
            "status": res.status,
            "release_url": res.release_url,
            "assets": summarize_release_assets(rel),
        }
        for res, rel in checked
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--formula-dir",
        default="Formula",
        help="Directory containing Homebrew formula *.rb files (default: Formula).",
    )
    parser.add_argument(
        "--readme",
        default="README.md",
        help="Path to README.md to keep in sync when updating (default: README.md).",
    )
    parser.add_argument(
        "--formula",
        action="append",
        dest="formulas",
        help="Filter to specific formula name(s); repeatable.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with code 1 if any formula is behind the latest GitHub release.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve digests and print unified diffs for outdated formulas without writing.",
    )
    mode_group.add_argument(
        "--write",
        action="store_true",
        help="Resolve digests, validate staged edits, and atomically write updates to disk.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON status output.",
    )
    args = parser.parse_args(argv)

    all_paths = sorted(glob.glob(os.path.join(args.formula_dir, "*.rb")))
    if args.formulas:
        wanted = set(args.formulas)
        formula_paths = [
            p
            for p in all_paths
            if os.path.splitext(os.path.basename(p))[0] in wanted
        ]
        found = {os.path.splitext(os.path.basename(p))[0] for p in formula_paths}
        unknown = sorted(wanted - found)
        if unknown:
            print(
                f"ERROR: unknown formula(s): {', '.join(unknown)}",
                file=sys.stderr,
            )
            return 2
    else:
        formula_paths = all_paths

    if not formula_paths:
        print(
            f"ERROR: no formulas found in {os.path.join(args.formula_dir, '*.rb')}",
            file=sys.stderr,
        )
        return 2

    try:
        checked = check_formulas(formula_paths)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            exc.close()
        print(f"ERROR: failed to check releases: {exc}", file=sys.stderr)
        return 2

    outdated = [(res, rel) for res, rel in checked if res.comparison < 0]

    if args.as_json:
        print(json.dumps(build_json_report(checked), indent=2))
    else:
        for res, _ in checked:
            if res.comparison < 0:
                print(
                    f"OUTDATED   {res.formula.name:12s} "
                    f"{res.formula.version} -> {res.latest_version} "
                    f"({res.release_url})"
                )
            elif res.comparison > 0:
                print(
                    f"AHEAD      {res.formula.name:12s} "
                    f"{res.formula.version} > {res.latest_version}"
                )
            else:
                print(f"UP-TO-DATE {res.formula.name:12s} {res.formula.version}")

    if (args.dry_run or args.write) and outdated:
        readme_text: str | None = None
        if args.readme and os.path.isfile(args.readme):
            with open(args.readme, encoding="utf-8") as fh:
                readme_text = fh.read()
        updated_readme = readme_text

        staged_formulas: dict[str, str] = {}
        originals: dict[str, str] = {}
        updated_versions: dict[str, str] = {}

        for res, rel in outdated:
            meta = res.formula
            with open(meta.path, encoding="utf-8") as fh:
                old_text = fh.read()
            originals[meta.path] = old_text

            had_fallback = has_source_fallback(old_text)
            platform_assets = match_release_platform_assets(rel)
            planned_urls = plan_updated_urls(
                old_text,
                old_version=meta.version,
                new_version=res.latest_version,
                platform_assets=platform_assets,
            )
            try:
                by_url, by_asset = resolve_release_digests(planned_urls, rel)
                manpage_path = detect_release_manpage(
                    planned_urls,
                    formula_name=meta.name,
                    expected_digests_by_url=by_url,
                    expected_digests_by_asset=by_asset,
                )
                new_text = render_updated_formula(
                    old_text,
                    old_version=meta.version,
                    new_version=res.latest_version,
                    sha256_by_url=by_url,
                    sha256_by_asset=by_asset,
                    platform_assets=platform_assets,
                    manpage_path=manpage_path,
                )
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                if isinstance(exc, urllib.error.HTTPError):
                    exc.close()
                print(
                    f"ERROR: failed to render update for {meta.name}: {exc}",
                    file=sys.stderr,
                )
                return 2

            staged_formulas[meta.path] = new_text
            updated_versions[meta.path] = res.latest_version

            promoted_to_all_prebuilt = had_fallback and not has_source_fallback(new_text)
            if updated_readme is not None:
                try:
                    updated_readme = render_updated_readme(
                        updated_readme,
                        meta.name,
                        res.latest_version,
                        platforms=(
                            ALL_PREBUILT_PLATFORMS_TEXT
                            if promoted_to_all_prebuilt
                            else None
                        ),
                    )
                except ValueError:
                    pass

        if args.dry_run:
            if not args.as_json:
                for path, new_text in staged_formulas.items():
                    diff = difflib.unified_diff(
                        originals[path].splitlines(keepends=True),
                        new_text.splitlines(keepends=True),
                        fromfile=path,
                        tofile=path,
                    )
                    sys.stdout.writelines(diff)
                if (
                    readme_text is not None
                    and updated_readme is not None
                    and updated_readme != readme_text
                ):
                    diff = difflib.unified_diff(
                        readme_text.splitlines(keepends=True),
                        updated_readme.splitlines(keepends=True),
                        fromfile=args.readme,
                        tofile=args.readme,
                    )
                    sys.stdout.writelines(diff)
        elif args.write:
            try:
                validate_staged_changes(
                    formula_dir=args.formula_dir,
                    staged_formulas=staged_formulas,
                    readme_path=args.readme if readme_text is not None else None,
                    staged_readme=updated_readme if readme_text is not None else None,
                )
            except AssertionError as exc:
                print(
                    f"ERROR: staged validation failed; no files written: {exc}",
                    file=sys.stderr,
                )
                return 2

            files_to_commit: dict[str, str] = dict(staged_formulas)
            if (
                readme_text is not None
                and updated_readme is not None
                and updated_readme != readme_text
            ):
                files_to_commit[args.readme] = updated_readme

            try:
                atomic_write_files(files_to_commit)
            except OSError as exc:
                print(f"ERROR: failed to commit staged updates: {exc}", file=sys.stderr)
                return 2

            if not args.as_json:
                for path in staged_formulas:
                    print(f"UPDATED    {path} -> {updated_versions[path]}")
                if args.readme in files_to_commit:
                    print(f"UPDATED    {args.readme}")

    if args.check and outdated:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
