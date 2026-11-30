#!/usr/bin/env python3
"""Validate Homebrew formula metadata, class names, platforms, URLs, SHA-256 digests, and README sync."""
from __future__ import annotations

import argparse
import glob
import hashlib
import os
import re
import sys
import urllib.request

_RUBY_BLOCK_OPEN_RE = re.compile(
    r"^\s*(?:if|unless|case|while|until|for|def|class|module|begin)\b"
)
_RUBY_DO_OPEN_RE = re.compile(r"\bdo(?:\s*\|[^|]*\|)?\s*$")
_RUBY_END_RE = re.compile(r"^\s*end\b")
_URL_LINE_RE = re.compile(r'^\s*url\s+"', re.MULTILINE)
_SHA_LINE_RE = re.compile(r'^\s*sha256\s+"', re.MULTILINE)
_URL_SHA_PAIR_RE = re.compile(
    r'^\s*url\s+"(https://[^"]+)"\s*\n\s*sha256\s+"([0-9a-f]{64})"',
    re.MULTILINE,
)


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


def extract_version(path: str, text: str) -> str:
    ver_m = re.search(r'^\s*version\s+"([^"]+)"', text, re.MULTILINE)
    assert ver_m, f"{path}: missing version"
    return ver_m.group(1)


def validate_formula(path: str, verify_sha: bool = False) -> int:
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    cls = expected_class_name(path)
    assert re.search(rf"\bclass\s+{re.escape(cls)}\s+<\s+Formula\b", text), (
        f"{path}: expected 'class {cls} < Formula'"
    )

    desc_m = re.search(r'^\s*desc\s+"([^"]+)"', text, re.MULTILINE)
    assert desc_m, f"{path}: missing desc"
    desc = desc_m.group(1)
    assert len(desc) <= 80, f"{path}: desc exceeds 80 chars ({len(desc)})"
    assert not desc.endswith("."), f"{path}: desc should not end with a period"

    version = extract_version(path, text)

    assert re.search(
        r'^\s*homepage\s+"https://[^"]+"', text, re.MULTILINE
    ), f"{path}: missing https homepage"
    assert re.search(r'^\s*license\s+"[^"]+"', text, re.MULTILINE), f"{path}: missing license"
    assert re.search(r"^\s*def\s+install\b", text, re.MULTILINE), f"{path}: missing def install"

    test_block = extract_ruby_block(text, r"^\s*test\s+do\b")
    assert test_block is not None, f"{path}: missing or unclosed test do block"
    has_version_ref = bool(
        re.search(rf"(?<!\d){re.escape(version)}(?!\d)", test_block)
        or re.search(r"\bversion\.to_s\b|#\{version\}", test_block)
    )
    assert has_version_ref, (
        f"{path}: test do block does not reference declared version '{version}'"
    )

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

    seen_urls: set[str] = set()
    for url, expected_sha in pairs:
        assert f"v{version}" in url, f"{path}: url {url} does not reference v{version}"
        if verify_sha and url not in seen_urls:
            seen_urls.add(url)
            req = urllib.request.Request(url, headers={"User-Agent": "homebrew-tap-ci"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            got_sha = hashlib.sha256(data).hexdigest()
            if got_sha != expected_sha:
                raise AssertionError(
                    f"{path}: SHA-256 mismatch for {url}: "
                    f"got {got_sha}, expected {expected_sha}"
                )
            print(f"  OK {path}: {url} ({len(data)} bytes, sha256={got_sha[:12]}...)")
    return len(pairs)


def parse_readme_formulas(readme_text: str) -> dict[str, str]:
    entries: dict[str, str] = {}
    in_table = False
    seen_separator = False

    for raw_line in readme_text.splitlines():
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

    return entries


def validate_readme(readme_path: str, formula_versions: dict[str, str]) -> None:
    assert os.path.isfile(readme_path), f"Missing README file: {readme_path}"
    with open(readme_path, encoding="utf-8") as fh:
        readme_text = fh.read()

    readme_versions = parse_readme_formulas(readme_text)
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


def validate_tap(
    formula_dir: str = "Formula",
    readme_path: str | None = "README.md",
    verify_sha: bool = False,
) -> tuple[int, int]:
    formulas = sorted(glob.glob(os.path.join(formula_dir, "*.rb")))
    if not formulas:
        raise AssertionError(f"No formulas found in {os.path.join(formula_dir, '*.rb')}")

    total_pairs = 0
    formula_versions: dict[str, str] = {}
    for path in formulas:
        total_pairs += validate_formula(path, verify_sha=verify_sha)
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
        help="Download each unique release URL and verify its SHA-256 digest.",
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
    args = parser.parse_args(argv)

    try:
        formula_count, total_pairs = validate_tap(
            formula_dir=args.formula_dir,
            readme_path=args.readme,
            verify_sha=args.verify_sha,
        )
    except AssertionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(
        f"Validated {formula_count} formula(s), {total_pairs} artifact entry/entries, "
        f"and {args.readme} 1:1 sync."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
