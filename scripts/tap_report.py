#!/usr/bin/env python3
"""Generate an offline status and platform coverage report across Formula/*.rb."""
from __future__ import annotations

import argparse
import dataclasses
import glob
import json
import os
import posixpath
import sys

_SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

import validate_formulas

EXPECTED_PLATFORMS: tuple[tuple[str, str], ...] = (
    ("macos", "arm64"),
    ("macos", "x86_64"),
    ("linux", "arm64"),
    ("linux", "x86_64"),
)
EXPECTED_PLATFORM_KEYS: tuple[str, ...] = tuple(
    f"{os_name}/{arch}" for os_name, arch in EXPECTED_PLATFORMS
)


@dataclasses.dataclass(frozen=True)
class FormulaReport:
    name: str
    path: str
    desc: str | None
    version: str | None
    license: str | None
    homepage: str | None
    platforms: dict[str, str]
    prebuilt_count: int
    sha256_count: int
    unique_sha256_count: int
    unique_url_count: int
    man1_installs: tuple[str, ...]
    has_man1_install: bool
    has_man1_test: bool
    complete: bool
    issues: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "path": self.path,
            "desc": self.desc,
            "version": self.version,
            "license": self.license,
            "homepage": self.homepage,
            "platforms": dict(self.platforms),
            "prebuilt_count": self.prebuilt_count,
            "sha256_count": self.sha256_count,
            "unique_sha256_count": self.unique_sha256_count,
            "unique_url_count": self.unique_url_count,
            "man1_installs": list(self.man1_installs),
            "has_man1_install": self.has_man1_install,
            "has_man1_test": self.has_man1_test,
            "complete": self.complete,
            "issues": list(self.issues),
        }


def inspect_formula(path: str) -> FormulaReport:
    """Inspect a single formula file offline without failing on incomplete fields."""
    with open(path, encoding="utf-8") as fh:
        text = fh.read()

    name = validate_formulas.formula_name(path)
    issues: list[str] = []

    try:
        desc: str | None = validate_formulas.extract_desc(path, text, name)
    except AssertionError as exc:
        desc = None
        issues.append(str(exc))

    try:
        version: str | None = validate_formulas.extract_version(path, text)
    except AssertionError as exc:
        version = None
        issues.append(str(exc))

    try:
        homepage: str | None = validate_formulas.extract_homepage(path, text)
    except AssertionError as exc:
        homepage = None
        issues.append(str(exc))

    try:
        license_name: str | None = validate_formulas.extract_license(path, text)
    except AssertionError as exc:
        license_name = None
        issues.append(str(exc))

    branches = validate_formulas.parse_platform_branches(text)
    url_line_count = len(validate_formulas._URL_LINE_RE.findall(text))
    sha_line_count = len(validate_formulas._SHA_LINE_RE.findall(text))
    if url_line_count != len(branches) or sha_line_count != len(branches):
        issues.append(
            f"parsed {len(branches)} valid (url, sha256) platform branch(es) for "
            f"{url_line_count} url line(s) and {sha_line_count} sha256 line(s)"
        )

    platforms: dict[str, str] = {key: "missing" for key in EXPECTED_PLATFORM_KEYS}
    seen_targets: set[str] = set()
    for branch in branches:
        key = f"{branch.os_name}/{branch.arch}"
        if key in seen_targets:
            issues.append(f"duplicate platform branch: {key}")
            continue
        seen_targets.add(key)
        if key in platforms:
            platforms[key] = "source" if branch.is_source_archive else "prebuilt"
        if version is not None:
            try:
                validate_formulas.validate_url_version(path, branch.url, version)
            except AssertionError as exc:
                issues.append(str(exc))

    for key in EXPECTED_PLATFORM_KEYS:
        status = platforms[key]
        if status == "missing":
            issues.append(f"missing prebuilt platform: {key}")
        elif status == "source":
            issues.append(f"platform uses source fallback instead of prebuilt binary: {key}")

    prebuilt_count = sum(1 for status in platforms.values() if status == "prebuilt")
    sha256_count = len(branches)
    unique_sha256_count = len({branch.sha256 for branch in branches})
    unique_url_count = len({branch.url for branch in branches})

    if len(seen_targets) == len(EXPECTED_PLATFORM_KEYS):
        try:
            validate_formulas.validate_branch_alignment(path, text, branches)
        except AssertionError as exc:
            issues.append(str(exc))
    else:
        seen_digests: dict[str, str] = {}
        seen_urls: dict[str, str] = {}
        for branch in branches:
            target = f"{branch.os_name}/{branch.arch}"
            if branch.url in seen_urls and not branch.is_source_archive:
                issues.append(
                    f"duplicate url {branch.url} shared by {seen_urls[branch.url]} and {target}"
                )
            else:
                seen_urls[branch.url] = target
            if branch.sha256 in seen_digests and not branch.is_source_archive:
                issues.append(
                    f"duplicate sha256 {branch.sha256} shared by {seen_digests[branch.sha256]} and {target}"
                )
            else:
                seen_digests[branch.sha256] = target

    install_block = validate_formulas.extract_ruby_block(text, r"^\s*def\s+install\b")
    man1_installs: list[str] = []
    if install_block is None:
        issues.append("missing def install block")
    else:
        try:
            validate_formulas.extract_bin_installs(path, install_block, name)
        except AssertionError as exc:
            issues.append(str(exc))
        try:
            man1_installs = validate_formulas.extract_man1_installs(
                path, install_block, name
            )
        except AssertionError as exc:
            issues.append(str(exc))

    has_man1_install = bool(man1_installs)
    if not has_man1_install:
        issues.append(f'missing man1.install "{name}.1"')

    test_block = validate_formulas.extract_ruby_block(text, r"^\s*test\s+do\b")
    if test_block is None:
        has_man1_test = False
        issues.append("missing test do block")
    else:
        expected_basenames = (
            [posixpath.basename(rel) for rel in man1_installs]
            if man1_installs
            else [f"{name}.1"]
        )
        missing_man_tests = [
            base
            for base in expected_basenames
            if not validate_formulas.has_man1_test_assertion(test_block, base)
        ]
        has_man1_test = not missing_man_tests
        for base in missing_man_tests:
            issues.append(f'missing test do assertion for man1/"{base}"')

    return FormulaReport(
        name=name,
        path=path,
        desc=desc,
        version=version,
        license=license_name,
        homepage=homepage,
        platforms=platforms,
        prebuilt_count=prebuilt_count,
        sha256_count=sha256_count,
        unique_sha256_count=unique_sha256_count,
        unique_url_count=unique_url_count,
        man1_installs=tuple(man1_installs),
        has_man1_install=has_man1_install,
        has_man1_test=has_man1_test,
        complete=not issues,
        issues=tuple(issues),
    )


def _resolve_readme_path(
    formula_dir: str, readme_path: str | None, check_readme: bool
) -> str | None:
    if readme_path is not None:
        return readme_path
    abs_formula_dir = os.path.abspath(formula_dir)
    sibling_readme = os.path.join(os.path.dirname(abs_formula_dir), "README.md")
    if check_readme:
        return (
            sibling_readme
            if os.path.basename(abs_formula_dir) == "Formula"
            else "README.md"
        )
    if (
        os.path.basename(abs_formula_dir) == "Formula"
        and os.path.isfile(sibling_readme)
    ):
        return sibling_readme
    return None


def build_tap_report(
    formula_dir: str = "Formula",
    readme_path: str | None = None,
    check_readme: bool = False,
) -> dict[str, object]:
    """Build a structured coverage report across every Formula/*.rb in formula_dir."""
    pattern = os.path.join(formula_dir, "*.rb")
    paths = sorted(glob.glob(pattern))
    if not paths:
        raise ValueError(f"No formulas found matching {pattern}")

    reports = [inspect_formula(path) for path in paths]
    formula_count = len(reports)
    complete_count = sum(1 for r in reports if r.complete)
    incomplete_count = formula_count - complete_count
    prebuilt_covered = sum(r.prebuilt_count for r in reports)
    prebuilt_total = formula_count * len(EXPECTED_PLATFORM_KEYS)
    man1_install_count = sum(1 for r in reports if r.has_man1_install)
    man1_test_count = sum(1 for r in reports if r.has_man1_test)
    total_sha256 = sum(r.sha256_count for r in reports)

    resolved_readme = _resolve_readme_path(formula_dir, readme_path, check_readme)
    readme_checked = resolved_readme is not None
    readme_issues: list[str] = []
    readme_synced: bool | None = None

    if resolved_readme is not None:
        formula_versions = {r.name: r.version for r in reports if r.version is not None}
        if len(formula_versions) != len(reports):
            readme_issues.append(
                "cannot verify README sync while one or more formulas have invalid versions"
            )
        else:
            try:
                validate_formulas.validate_readme(resolved_readme, formula_versions)
            except AssertionError as exc:
                readme_issues.append(str(exc))
        readme_synced = not readme_issues

    return {
        "formula_dir": formula_dir,
        "readme_path": resolved_readme,
        "summary": {
            "formula_count": formula_count,
            "complete_count": complete_count,
            "incomplete_count": incomplete_count,
            "all_complete": incomplete_count == 0 and (readme_synced is not False),
            "total_sha256_digests": total_sha256,
            "prebuilt_platforms_covered": prebuilt_covered,
            "prebuilt_platforms_total": prebuilt_total,
            "prebuilt_coverage": f"{prebuilt_covered}/{prebuilt_total}",
            "man1_install_coverage": f"{man1_install_count}/{formula_count}",
            "man1_test_coverage": f"{man1_test_count}/{formula_count}",
            "readme_checked": readme_checked,
            "readme_synced": readme_synced,
            "readme_issues": readme_issues,
        },
        "formulas": [r.to_dict() for r in reports],
    }


def format_json(report: dict[str, object]) -> str:
    return json.dumps(report, indent=2)


def format_markdown(report: dict[str, object]) -> str:
    formulas = report["formulas"]
    summary = report["summary"]
    assert isinstance(formulas, list)
    assert isinstance(summary, dict)

    lines = [
        "| Formula | Version | License | macOS arm64 | macOS x86_64 | Linux arm64 | Linux x86_64 | man1.install | man1 test | SHA-256s | Status |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for item in formulas:
        assert isinstance(item, dict)
        name = str(item["name"])
        homepage = item["homepage"]
        label = f"[`{name}`]({homepage})" if isinstance(homepage, str) and homepage else f"`{name}`"
        version = f"`{item['version']}`" if item["version"] else "missing"
        license_val = f"`{item['license']}`" if item["license"] else "missing"
        platforms = item["platforms"]
        assert isinstance(platforms, dict)
        man1_list = item["man1_installs"]
        assert isinstance(man1_list, list)
        man1_cell = ", ".join(f"`{m}`" for m in man1_list) if man1_list else "missing"
        man1_test_cell = "yes" if item["has_man1_test"] else "no"
        sha_cell = str(item["sha256_count"])
        status_cell = "complete" if item["complete"] else "incomplete"
        lines.append(
            f"| {label} | {version} | {license_val} "
            f"| {platforms['macos/arm64']} | {platforms['macos/x86_64']} "
            f"| {platforms['linux/arm64']} | {platforms['linux/x86_64']} "
            f"| {man1_cell} | {man1_test_cell} | {sha_cell} | {status_cell} |"
        )

    lines.append("")
    lines.append(
        f"Summary: {summary['complete_count']}/{summary['formula_count']} complete, "
        f"{summary['prebuilt_coverage']} prebuilt platforms, "
        f"{summary['man1_install_coverage']} man1.install, "
        f"{summary['man1_test_coverage']} man1 tests, "
        f"{summary['total_sha256_digests']} SHA-256 digests."
    )
    return "\n".join(lines)


def format_text(report: dict[str, object]) -> str:
    formulas = report["formulas"]
    summary = report["summary"]
    assert isinstance(formulas, list)
    assert isinstance(summary, dict)

    lines: list[str] = []
    for item in formulas:
        assert isinstance(item, dict)
        status = "COMPLETE  " if item["complete"] else "INCOMPLETE"
        version = str(item["version"] or "missing")
        license_val = str(item["license"] or "missing")
        man1_list = item["man1_installs"]
        assert isinstance(man1_list, list)
        man_label = ",".join(str(m) for m in man1_list) if man1_list else "none"
        test_label = "yes" if item["has_man1_test"] else "no"
        lines.append(
            f"{status} {item['name']!s:12s} {version:8s} "
            f"license={license_val:10s} prebuilt={item['prebuilt_count']}/4 "
            f"man1={man_label:12s} man1_test={test_label:3s} sha256={item['sha256_count']}"
        )

    lines.append(
        f"Summary: {summary['complete_count']}/{summary['formula_count']} complete, "
        f"{summary['prebuilt_coverage']} prebuilt platforms, "
        f"{summary['man1_install_coverage']} man1.install, "
        f"{summary['man1_test_coverage']} man1 tests, "
        f"{summary['total_sha256_digests']} SHA-256 digests."
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--formula-dir",
        default="Formula",
        help="Directory containing Homebrew formula *.rb files (default: Formula).",
    )
    fmt_group = parser.add_mutually_exclusive_group()
    fmt_group.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON status report.",
    )
    fmt_group.add_argument(
        "--markdown",
        action="store_true",
        help="Emit a GitHub-Flavored Markdown coverage matrix.",
    )
    parser.add_argument(
        "--readme",
        default=None,
        help="Path to README.md for formula table and stale-version drift verification.",
    )
    parser.add_argument(
        "--check-readme",
        action="store_true",
        help="Exit non-zero if README.md is missing or out of sync with Formula/*.rb.",
    )
    parser.add_argument(
        "--check-complete",
        action="store_true",
        help="Exit non-zero if any formula fails DSL/artifact/manpage checks or README sync.",
    )
    args = parser.parse_args(argv)

    try:
        report = build_tap_report(
            formula_dir=args.formula_dir,
            readme_path=args.readme,
            check_readme=args.check_readme,
        )
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(format_json(report))
    elif args.markdown:
        print(format_markdown(report))
    else:
        print(format_text(report))

    summary = report["summary"]
    formulas = report["formulas"]
    assert isinstance(summary, dict)
    assert isinstance(formulas, list)

    failed = False
    if args.check_complete and not summary["all_complete"]:
        failed = True
        for item in formulas:
            assert isinstance(item, dict)
            if not item["complete"]:
                issue_list = item["issues"]
                assert isinstance(issue_list, list)
                joined = "; ".join(str(msg) for msg in issue_list)
                print(f"INCOMPLETE {item['name']}: {joined}", file=sys.stderr)

    readme_issues = summary.get("readme_issues", [])
    assert isinstance(readme_issues, list)
    if (args.check_readme or args.check_complete) and summary["readme_synced"] is False:
        failed = True
        for msg in readme_issues:
            print(f"README DRIFT: {msg}", file=sys.stderr)

    if failed:
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
