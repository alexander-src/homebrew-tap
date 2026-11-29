#!/usr/bin/env python3
"""Validate Homebrew formula metadata, class names, URLs, and SHA-256 digests."""
import argparse
import glob
import hashlib
import os
import re
import sys
import urllib.request


def expected_class_name(path: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0]
    return "".join(part.capitalize() for part in stem.split("-"))


def validate_formula(path: str, verify_sha: bool) -> int:
    text = open(path, encoding="utf-8").read()
    cls = expected_class_name(path)
    assert re.search(rf"\bclass\s+{re.escape(cls)}\s+<\s+Formula\b", text), (
        f"{path}: expected 'class {cls} < Formula'"
    )

    desc_m = re.search(r'^\s*desc\s+"([^"]+)"', text, re.M)
    assert desc_m, f"{path}: missing desc"
    desc = desc_m.group(1)
    assert len(desc) <= 80, f"{path}: desc exceeds 80 chars ({len(desc)})"
    assert not desc.endswith("."), f"{path}: desc should not end with a period"

    ver_m = re.search(r'^\s*version\s+"([^"]+)"', text, re.M)
    assert ver_m, f"{path}: missing version"
    version = ver_m.group(1)

    assert re.search(r'^\s*homepage\s+"https://[^"]+"', text, re.M), f"{path}: missing https homepage"
    assert re.search(r'^\s*license\s+"[^"]+"', text, re.M), f"{path}: missing license"
    assert re.search(r"^\s*def\s+install\b", text, re.M), f"{path}: missing def install"
    assert re.search(r"^\s*test\s+do\b", text, re.M), f"{path}: missing test do"

    pairs = re.findall(r'url\s+"(https://[^"]+)"\s*\n\s*sha256\s+"([0-9a-f]{64})"', text)
    assert pairs, f"{path}: no url/sha256 pairs found"
    seen_urls = set()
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
                    f"{path}: SHA-256 mismatch for {url}: got {got_sha}, expected {expected_sha}"
                )
            print(f"  OK {path}: {url} ({len(data)} bytes, sha256={got_sha[:12]}...)")
    return len(pairs)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify-sha", action="store_true")
    args = parser.parse_args()

    formulas = sorted(glob.glob("Formula/*.rb"))
    if not formulas:
        sys.exit("No formulas found in Formula/*.rb")

    total_pairs = 0
    for path in formulas:
        total_pairs += validate_formula(path, args.verify_sha)
    print(f"Validated {len(formulas)} formula(s) and {total_pairs} artifact entry/entries.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
