"""Offline unit tests for scripts/tap_report.py (zero network calls)."""
from __future__ import annotations

import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import tap_report

SHA_1 = "1" * 64
SHA_2 = "2" * 64
SHA_3 = "3" * 64
SHA_4 = "4" * 64


def make_formula_text(
    *,
    name: str = "demo-tool",
    version: str = "1.2.3",
    homepage: str = "https://github.com/alexander-src/demo-tool",
    license_name: str = "MIT",
    mac_arm_url: str | None = "https://github.com/alexander-src/demo-tool/releases/download/v1.2.3/demo-tool-v1.2.3-aarch64-apple-darwin.tar.gz",
    mac_x64_url: str | None = "https://github.com/alexander-src/demo-tool/releases/download/v1.2.3/demo-tool-v1.2.3-x86_64-apple-darwin.tar.gz",
    lin_x64_url: str | None = "https://github.com/alexander-src/demo-tool/releases/download/v1.2.3/demo-tool-v1.2.3-x86_64-unknown-linux-gnu.tar.gz",
    lin_arm_url: str | None = "https://github.com/alexander-src/demo-tool/releases/download/v1.2.3/demo-tool-v1.2.3-aarch64-unknown-linux-gnu.tar.gz",
    bin_install_line: str | None = '    bin.install "demo-tool"',
    man1_install_line: str | None = '    man1.install "demo-tool.1"',
    man1_test_line: str | None = '    assert_predicate man1/"demo-tool.1", :exist?',
) -> str:
    cls = "".join(part.capitalize() for part in name.split("-"))
    lines = [
        f"class {cls} < Formula",
        '  desc "Compact synthetic CLI formula for tap report tests"',
        f'  homepage "{homepage}"',
        f'  version "{version}"',
        f'  license "{license_name}"',
        "",
        "  on_macos do",
        "    if Hardware::CPU.arm?",
    ]
    if mac_arm_url is not None:
        lines.append(f'      url "{mac_arm_url}"')
        lines.append(f'      sha256 "{SHA_1}"')
    lines.append("    else")
    if mac_x64_url is not None:
        lines.append(f'      url "{mac_x64_url}"')
        lines.append(f'      sha256 "{SHA_2}"')
        if "/archive/refs/tags/" in mac_x64_url:
            lines.append('      depends_on "rust" => :build')
    lines.extend(
        [
            "    end",
            "  end",
            "",
            "  on_linux do",
            "    if Hardware::CPU.intel?",
        ]
    )
    if lin_x64_url is not None:
        lines.append(f'      url "{lin_x64_url}"')
        lines.append(f'      sha256 "{SHA_3}"')
    lines.append("    else")
    if lin_arm_url is not None:
        lines.append(f'      url "{lin_arm_url}"')
        lines.append(f'      sha256 "{SHA_4}"')
        if "/archive/refs/tags/" in lin_arm_url:
            lines.append('      depends_on "rust" => :build')
    lines.extend(["    end", "  end", "", "  def install"])
    if bin_install_line is not None:
        lines.append(bin_install_line)
    if man1_install_line is not None:
        lines.append(man1_install_line)
    lines.extend(
        [
            "  end",
            "",
            "  test do",
            f'    assert_match "{name} {version}", shell_output("#{{bin}}/{name} --version")',
        ]
    )
    if man1_test_line is not None:
        lines.append(man1_test_line)
    lines.extend(["  end", "end", ""])
    return "\n".join(lines)


class TestTapReport(unittest.TestCase):
    def test_real_repository_formulas_all_complete(self) -> None:
        report = tap_report.build_tap_report(str(REPO_ROOT / "Formula"))
        summary = report["summary"]
        formulas = report["formulas"]
        assert isinstance(summary, dict)
        assert isinstance(formulas, list)

        self.assertEqual(summary["formula_count"], 4)
        self.assertEqual(summary["complete_count"], 4)
        self.assertEqual(summary["incomplete_count"], 0)
        self.assertTrue(summary["all_complete"])
        self.assertEqual(summary["prebuilt_coverage"], "16/16")
        self.assertEqual(summary["man1_install_coverage"], "4/4")
        self.assertEqual(summary["man1_test_coverage"], "4/4")
        self.assertEqual(summary["total_sha256_digests"], 16)

        names = [item["name"] for item in formulas]
        self.assertEqual(names, ["bincompat", "convto", "isa-audit", "oa"])
        for item in formulas:
            self.assertTrue(item["complete"], msg=item)
            self.assertEqual(item["issues"], [])
            self.assertEqual(item["prebuilt_count"], 4)
            self.assertEqual(item["sha256_count"], 4)
            self.assertEqual(item["unique_sha256_count"], 4)
            self.assertTrue(item["has_man1_install"])
            self.assertTrue(item["has_man1_test"])
            self.assertEqual(
                item["platforms"],
                {
                    "macos/arm64": "prebuilt",
                    "macos/x86_64": "prebuilt",
                    "linux/arm64": "prebuilt",
                    "linux/x86_64": "prebuilt",
                },
            )

    def test_cli_json_markdown_and_text_outputs_on_real_tap(self) -> None:
        formula_dir = str(REPO_ROOT / "Formula")

        out_json = io.StringIO()
        err_json = io.StringIO()
        with redirect_stdout(out_json), redirect_stderr(err_json):
            rc = tap_report.main(
                ["--formula-dir", formula_dir, "--json", "--check-complete"]
            )
        self.assertEqual(rc, 0)
        self.assertEqual(err_json.getvalue(), "")
        payload = json.loads(out_json.getvalue())
        self.assertTrue(payload["summary"]["all_complete"])
        self.assertEqual(len(payload["formulas"]), 4)

        out_md = io.StringIO()
        with redirect_stdout(out_md):
            rc = tap_report.main(
                ["--formula-dir", formula_dir, "--markdown", "--check-complete"]
            )
        self.assertEqual(rc, 0)
        md_text = out_md.getvalue()
        self.assertIn("| Formula | Version | License | macOS arm64 |", md_text)
        self.assertIn("[`oa`](https://github.com/alexander-src/oa)", md_text)
        self.assertIn("Summary: 4/4 complete, 16/16 prebuilt platforms", md_text)
        self.assertNotIn("\u2014", md_text)
        self.assertNotIn("\u2013", md_text)

        out_txt = io.StringIO()
        with redirect_stdout(out_txt):
            rc = tap_report.main(["--formula-dir", formula_dir, "--check-complete"])
        self.assertEqual(rc, 0)
        self.assertIn("COMPLETE   oa", out_txt.getvalue())

    def test_check_complete_detects_missing_platform_and_source_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pathlib.Path(os.path.join(tmp, "demo-tool.rb")).write_text(
                make_formula_text(lin_arm_url=None),
                encoding="utf-8",
            )
            pathlib.Path(os.path.join(tmp, "src-tool.rb")).write_text(
                make_formula_text(
                    name="src-tool",
                    mac_x64_url="https://github.com/alexander-src/src-tool/archive/refs/tags/v1.2.3.tar.gz",
                    lin_arm_url="https://github.com/alexander-src/src-tool/archive/refs/tags/v1.2.3.tar.gz",
                    bin_install_line='    bin.install "src-tool"',
                    man1_install_line='    man1.install "src-tool.1"',
                    man1_test_line='    assert_predicate man1/"src-tool.1", :exist?',
                ),
                encoding="utf-8",
            )

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rc = tap_report.main(
                    ["--formula-dir", tmp, "--json", "--check-complete"]
                )
            self.assertEqual(rc, 1)
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["summary"]["all_complete"])
            self.assertEqual(payload["summary"]["prebuilt_coverage"], "5/8")

            by_name = {f["name"]: f for f in payload["formulas"]}
            self.assertEqual(by_name["demo-tool"]["platforms"]["linux/arm64"], "missing")
            self.assertEqual(by_name["demo-tool"]["sha256_count"], 3)
            self.assertEqual(by_name["src-tool"]["platforms"]["macos/x86_64"], "source")
            self.assertEqual(by_name["src-tool"]["platforms"]["linux/arm64"], "source")
            self.assertIn("INCOMPLETE demo-tool", err.getvalue())
            self.assertIn("INCOMPLETE src-tool", err.getvalue())

            # Without --check-complete, CLI still emits report and exits 0.
            out_no_check = io.StringIO()
            with redirect_stdout(out_no_check):
                rc_no_check = tap_report.main(["--formula-dir", tmp, "--json"])
            self.assertEqual(rc_no_check, 0)
            self.assertFalse(json.loads(out_no_check.getvalue())["summary"]["all_complete"])

    def test_check_complete_detects_missing_man1_install_and_man1_test(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            # Missing man1.install
            pathlib.Path(os.path.join(tmp, "no-man.rb")).write_text(
                make_formula_text(
                    name="no-man",
                    bin_install_line='    bin.install "no-man"',
                    man1_install_line=None,
                    man1_test_line='    assert_predicate man1/"no-man.1", :exist?',
                ),
                encoding="utf-8",
            )
            # Has man1.install in man/ subdir, but test assertion is commented out
            pathlib.Path(os.path.join(tmp, "no-test.rb")).write_text(
                make_formula_text(
                    name="no-test",
                    bin_install_line='    bin.install "no-test"',
                    man1_install_line='    man1.install "man/no-test.1"',
                    man1_test_line='    # assert_predicate man1/"no-test.1", :exist?',
                ),
                encoding="utf-8",
            )
            # Valid man/ subdir manpage + valid test assertion
            pathlib.Path(os.path.join(tmp, "good-man.rb")).write_text(
                make_formula_text(
                    name="good-man",
                    bin_install_line='    bin.install "good-man"',
                    man1_install_line='    man1.install "man/good-man.1"',
                    man1_test_line='    assert_predicate man1/"good-man.1", :exist?',
                ),
                encoding="utf-8",
            )

            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rc = tap_report.main(
                    ["--formula-dir", tmp, "--json", "--check-complete"]
                )
            self.assertEqual(rc, 1)
            payload = json.loads(out.getvalue())
            by_name = {f["name"]: f for f in payload["formulas"]}

            self.assertFalse(by_name["no-man"]["has_man1_install"])
            self.assertFalse(by_name["no-man"]["complete"])
            self.assertTrue(by_name["no-test"]["has_man1_install"])
            self.assertFalse(by_name["no-test"]["has_man1_test"])
            self.assertFalse(by_name["no-test"]["complete"])
            self.assertTrue(by_name["good-man"]["complete"])
            self.assertEqual(payload["summary"]["man1_install_coverage"], "2/3")
            self.assertEqual(payload["summary"]["man1_test_coverage"], "2/3")

    def test_incomplete_metadata_and_empty_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            err_empty = io.StringIO()
            with redirect_stderr(err_empty):
                rc_empty = tap_report.main(["--formula-dir", tmp, "--check-complete"])
            self.assertEqual(rc_empty, 1)
            self.assertIn("No formulas found", err_empty.getvalue())

            pathlib.Path(os.path.join(tmp, "bad-meta.rb")).write_text(
                make_formula_text(
                    name="bad-meta",
                    homepage="http://example.com/bad",
                    license_name="   ",
                    bin_install_line='    bin.install "wrong-bin"',
                    man1_install_line='    man1.install "bad-meta.1"',
                    man1_test_line='    assert_predicate man1/"bad-meta.1", :exist?',
                ),
                encoding="utf-8",
            )
            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rc = tap_report.main(
                    ["--formula-dir", tmp, "--markdown", "--check-complete"]
                )
            self.assertEqual(rc, 1)
            self.assertIn("| `bad-meta` | `1.2.3` | missing |", out.getvalue())
            self.assertIn("homepage must be a valid https:// URL", err.getvalue())
            self.assertIn("license must be non-empty", err.getvalue())
            self.assertIn("does not match expected formula binary", err.getvalue())

    def test_tap_report_detects_dsl_duplicate_sha_mismatched_url_and_readme_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            readme_path = os.path.join(tmp, "README.md")

            good_formula = make_formula_text(name="demo-tool", version="1.2.3")
            pathlib.Path(os.path.join(formula_dir, "demo-tool.rb")).write_text(
                good_formula, encoding="utf-8"
            )
            good_readme = (
                "# tap\n\n"
                "| Formula | Version | Platforms | Description |\n"
                "| --- | --- | --- | --- |\n"
                "| `demo-tool` | `1.2.3` | macOS + Linux | Compact synthetic CLI |\n"
            )
            pathlib.Path(readme_path).write_text(good_readme, encoding="utf-8")

            # Clean formula + synced README passes --check-complete --check-readme.
            out = io.StringIO()
            err = io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                rc = tap_report.main(
                    ["--formula-dir", formula_dir, "--check-complete", "--check-readme", "--json"]
                )
            self.assertEqual(rc, 0, msg=err.getvalue())
            payload = json.loads(out.getvalue())
            self.assertTrue(payload["summary"]["all_complete"])
            self.assertTrue(payload["summary"]["readme_checked"])
            self.assertTrue(payload["summary"]["readme_synced"])
            self.assertEqual(payload["summary"]["readme_issues"], [])
            self.assertEqual(payload["formulas"][0]["unique_url_count"], 4)

            # README table version drift fails --check-complete.
            pathlib.Path(readme_path).write_text(
                good_readme.replace("`1.2.3`", "`1.2.2`"), encoding="utf-8"
            )
            err_drift = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err_drift):
                rc_drift = tap_report.main(
                    ["--formula-dir", formula_dir, "--check-complete", "--json"]
                )
            self.assertEqual(rc_drift, 1)
            self.assertIn("README DRIFT:", err_drift.getvalue())
            self.assertIn("version drift detected: demo-tool", err_drift.getvalue())

            # Stale version in README prose fails --check-readme.
            pathlib.Path(readme_path).write_text(
                good_readme + "\nLegacy notes for v1.1.0.\n", encoding="utf-8"
            )
            err_stale = io.StringIO()
            with redirect_stdout(io.StringIO()), redirect_stderr(err_stale):
                rc_stale = tap_report.main(
                    ["--formula-dir", formula_dir, "--check-readme", "--json"]
                )
            self.assertEqual(rc_stale, 1)
            self.assertIn("stale version reference", err_stale.getvalue())

            # Restore clean README, then introduce bad desc, invalid SPDX, duplicate SHA-256,
            # and mismatched URL version in the formula.
            pathlib.Path(readme_path).write_text(good_readme, encoding="utf-8")
            broken_formula = (
                good_formula.replace(
                    'desc "Compact synthetic CLI formula for tap report tests"',
                    'desc "A bad description with trailing period."',
                )
                .replace('license "MIT"', 'license "Fake-License"')
                .replace(f'sha256 "{SHA_2}"', f'sha256 "{SHA_1}"')
                .replace(
                    "demo-tool-v1.2.3-x86_64-unknown-linux-gnu.tar.gz",
                    "demo-tool-v1.2.2-x86_64-unknown-linux-gnu.tar.gz",
                )
            )
            pathlib.Path(os.path.join(formula_dir, "demo-tool.rb")).write_text(
                broken_formula, encoding="utf-8"
            )
            out_bad = io.StringIO()
            err_bad = io.StringIO()
            with redirect_stdout(out_bad), redirect_stderr(err_bad):
                rc_bad = tap_report.main(
                    ["--formula-dir", formula_dir, "--check-complete", "--check-readme", "--json"]
                )
            self.assertEqual(rc_bad, 1)
            bad_payload = json.loads(out_bad.getvalue())
            self.assertFalse(bad_payload["summary"]["all_complete"])
            issues_joined = "\n".join(bad_payload["formulas"][0]["issues"])
            self.assertIn("desc should not end with a period", issues_joined)
            self.assertIn("invalid SPDX license 'Fake-License'", issues_joined)
            self.assertIn("duplicate sha256", issues_joined)
            self.assertIn("embeds mismatched version 'v1.2.2'", issues_joined)


if __name__ == "__main__":
    unittest.main()
