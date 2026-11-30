"""Offline unit tests for scripts/validate_formulas.py and scripts/check_updates.py."""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from typing import Self
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_updates
import validate_formulas

SHA_A = "a" * 64
SHA_B = "b" * 64
SHA_C = "c" * 64
SHA_D = "d" * 64


def make_valid_formula(
    name: str = "demo-tool",
    class_name: str = "DemoTool",
    version: str = "0.2.0",
    desc: str = "Compact test CLI tool for formula validation",
    sha_mac_arm: str = SHA_A,
    sha_mac_intel: str = SHA_B,
    sha_lin_intel: str = SHA_C,
    sha_lin_arm: str = SHA_B,
    test_version: str | None = None,
) -> str:
    shown_version = version if test_version is None else test_version
    return f'''class {class_name} < Formula
  desc "{desc}"
  homepage "https://github.com/alexander-src/{name}"
  version "{version}"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/{name}/releases/download/v{version}/{name}-v{version}-aarch64-apple-darwin.tar.gz"
      sha256 "{sha_mac_arm}"
    else
      url "https://github.com/alexander-src/{name}/archive/refs/tags/v{version}.tar.gz"
      sha256 "{sha_mac_intel}"
      depends_on "rust" => :build
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/{name}/releases/download/v{version}/{name}-v{version}-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "{sha_lin_intel}"
    else
      url "https://github.com/alexander-src/{name}/archive/refs/tags/v{version}.tar.gz"
      sha256 "{sha_lin_arm}"
      depends_on "rust" => :build
    end
  end

  def install
    if File.exist?("Cargo.toml")
      system "cargo", "install", *std_cargo_args
    else
      bin.install "{name}"
    end
  end

  test do
    assert_match "{name} {shown_version}", shell_output("#{{bin}}/{name} --version")
  end
end
'''


def make_readme(rows: list[tuple[str, str]]) -> str:
    lines = [
        "# homebrew-tap",
        "",
        "## Formulas",
        "",
        "| Formula | Version | Platforms | Description |",
        "| --- | --- | --- | --- |",
    ]
    for name, version in rows:
        lines.append(f"| `{name}` | `{version}` | macOS + Linux | Demo tool |")
    lines.append("")
    return "\n".join(lines)


class _FakeResponse:
    def __init__(self, payload: bytes) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return self._payload

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None


class TestValidateFormulas(unittest.TestCase):
    def _write_formula(self, directory: str, filename: str, content: str) -> str:
        path = os.path.join(directory, filename)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        return path

    def test_real_repository_formulas_and_readme_pass(self) -> None:
        formula_count, total_pairs = validate_formulas.validate_tap(
            formula_dir=str(REPO_ROOT / "Formula"),
            readme_path=str(REPO_ROOT / "README.md"),
            verify_sha=False,
        )
        self.assertEqual(formula_count, 4)
        self.assertEqual(total_pairs, 16)

    def test_valid_formula_using_on_arm_and_on_intel_blocks(self) -> None:
        content = f'''class Sample < Formula
  desc "Sample CLI using on_arm and on_intel blocks"
  homepage "https://github.com/alexander-src/sample"
  version "1.2.3"
  license "MIT"

  on_macos do
    on_arm do
      url "https://github.com/alexander-src/sample/releases/download/v1.2.3/sample-macos-arm64.tar.gz"
      sha256 "{SHA_A}"
    end
    on_intel do
      url "https://github.com/alexander-src/sample/releases/download/v1.2.3/sample-macos-x86_64.tar.gz"
      sha256 "{SHA_B}"
    end
  end

  on_linux do
    on_arm do
      url "https://github.com/alexander-src/sample/releases/download/v1.2.3/sample-linux-aarch64.tar.gz"
      sha256 "{SHA_C}"
    end
    on_intel do
      url "https://github.com/alexander-src/sample/releases/download/v1.2.3/sample-linux-x86_64.tar.gz"
      sha256 "{SHA_D}"
    end
  end

  def install
    bin.install "sample"
  end

  test do
    assert_match "sample 1.2.3", shell_output("#{{bin}}/sample --version")
  end
end
'''
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "sample.rb", content)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_rejects_63_char_sha256_when_other_urls_match(self) -> None:
        content = make_valid_formula(sha_lin_intel="c" * 63)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with self.assertRaisesRegex(
                AssertionError, r"matched 3 valid \(url, sha256\) pair\(s\) for 4 url"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_non_hex_and_uppercase_sha256(self) -> None:
        for bad_sha in ("g" + "a" * 63, "A" * 64, "a" * 65):
            with self.subTest(bad_sha=bad_sha):
                content = make_valid_formula(sha_mac_arm=bad_sha)
                with tempfile.TemporaryDirectory() as tmp:
                    path = self._write_formula(tmp, "demo-tool.rb", content)
                    with self.assertRaisesRegex(
                        AssertionError, r"matched 3 valid \(url, sha256\) pair\(s\) for 4 url"
                    ):
                        validate_formulas.validate_formula(path)

    def test_rejects_missing_sha256_for_one_url(self) -> None:
        content = make_valid_formula().replace(f'      sha256 "{SHA_C}"\n', "")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with self.assertRaisesRegex(
                AssertionError, r"matched 3 valid \(url, sha256\) pair\(s\) for 4 url"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_non_https_url(self) -> None:
        content = make_valid_formula().replace(
            'url "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz"',
            'url "http://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz"',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with self.assertRaisesRegex(
                AssertionError, r"matched 3 valid \(url, sha256\) pair\(s\) for 4 url"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_stray_extra_sha256_line(self) -> None:
        content = make_valid_formula().replace(
            f'      sha256 "{SHA_A}"\n',
            f'      sha256 "{SHA_A}"\n      sha256 "{SHA_D}"\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with self.assertRaisesRegex(
                AssertionError, r"found 5 sha256 line\(s\) for 4 matched"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_missing_on_linux_block(self) -> None:
        content = make_valid_formula()
        linux_block = validate_formulas.extract_ruby_block(content, r"^\s*on_linux\s+do\b")
        assert linux_block is not None
        broken = content.replace(linux_block, "")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", broken)
            with self.assertRaisesRegex(AssertionError, r"missing or unclosed 'on_linux"):
                validate_formulas.validate_formula(path)

    def test_rejects_missing_on_macos_block(self) -> None:
        content = make_valid_formula()
        macos_block = validate_formulas.extract_ruby_block(content, r"^\s*on_macos\s+do\b")
        assert macos_block is not None
        broken = content.replace(macos_block, "")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", broken)
            with self.assertRaisesRegex(AssertionError, r"missing or unclosed 'on_macos"):
                validate_formulas.validate_formula(path)

    def test_rejects_platform_block_missing_second_arch(self) -> None:
        content = make_valid_formula()
        single_arch_macos = f'''  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz"
      sha256 "{SHA_A}"
    end
  end'''
        macos_block = validate_formulas.extract_ruby_block(content, r"^\s*on_macos\s+do\b")
        assert macos_block is not None
        broken = content.replace(macos_block, single_arch_macos)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", broken)
            with self.assertRaisesRegex(
                AssertionError, r"on_macos block must cover both arm and intel"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_empty_else_branch_without_url(self) -> None:
        content = make_valid_formula()
        broken_linux = f'''  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "{SHA_C}"
    else
      # Missing URL
    end
  end'''
        linux_block = validate_formulas.extract_ruby_block(content, r"^\s*on_linux\s+do\b")
        assert linux_block is not None
        broken = content.replace(linux_block, broken_linux)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", broken)
            with self.assertRaisesRegex(
                AssertionError, r"on_linux block must declare url entries for both arm and intel"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_test_do_stale_version(self) -> None:
        content = make_valid_formula(version="0.2.0", test_version="0.1.9")
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with self.assertRaisesRegex(
                AssertionError, r"test do block does not reference declared version '0\.2\.0'"
            ):
                validate_formulas.validate_formula(path)

    def test_accepts_version_to_s_in_test_do(self) -> None:
        content = make_valid_formula(version="0.2.0").replace(
            'assert_match "demo-tool 0.2.0"',
            'assert_match version.to_s',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_readme_sync_detects_version_drift_missing_extra_and_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            self._write_formula(formula_dir, "demo-tool.rb", make_valid_formula(version="0.2.0"))

            readme_ok = os.path.join(tmp, "README.md")
            with open(readme_ok, "w", encoding="utf-8") as fh:
                fh.write(make_readme([("demo-tool", "0.2.0")]))
            self.assertEqual(
                validate_formulas.validate_tap(formula_dir, readme_ok),
                (1, 4),
            )

            # Version drift
            with open(readme_ok, "w", encoding="utf-8") as fh:
                fh.write(make_readme([("demo-tool", "0.1.9")]))
            with self.assertRaisesRegex(AssertionError, r"version drift detected: demo-tool"):
                validate_formulas.validate_tap(formula_dir, readme_ok)

            # Missing formula from README
            with open(readme_ok, "w", encoding="utf-8") as fh:
                fh.write(make_readme([("other-tool", "1.0.0")]))
            with self.assertRaisesRegex(AssertionError, r"missing formula\(s\) from table: demo-tool"):
                validate_formulas.validate_tap(formula_dir, readme_ok)

            # Extra formula in README
            with open(readme_ok, "w", encoding="utf-8") as fh:
                fh.write(make_readme([("demo-tool", "0.2.0"), ("ghost", "9.9.9")]))
            with self.assertRaisesRegex(AssertionError, r"unknown formula\(s\).*ghost"):
                validate_formulas.validate_tap(formula_dir, readme_ok)

            # Duplicate formula in README
            with open(readme_ok, "w", encoding="utf-8") as fh:
                fh.write(make_readme([("demo-tool", "0.2.0"), ("demo-tool", "0.2.0")]))
            with self.assertRaisesRegex(AssertionError, r"duplicate formula entry 'demo-tool'"):
                validate_formulas.validate_tap(formula_dir, readme_ok)

    def test_verify_sha_mocked_dedup_and_mismatch(self) -> None:
        blobs = {
            "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz": b"mac-arm",
            "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.2.0.tar.gz": b"src-tar",
            "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz": b"lin-x64",
        }
        digests = {u: hashlib.sha256(b).hexdigest() for u, b in blobs.items()}
        src_url = "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.2.0.tar.gz"
        content = make_valid_formula(
            sha_mac_arm=digests[
                "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz"
            ],
            sha_mac_intel=digests[src_url],
            sha_lin_intel=digests[
                "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz"
            ],
            sha_lin_arm=digests[src_url],
        )

        called_urls: list[str] = []

        def fake_urlopen(req, timeout=60):
            called_urls.append(req.full_url)
            return _FakeResponse(blobs[req.full_url])

        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", content)
            with (
                mock.patch("urllib.request.urlopen", side_effect=fake_urlopen),
                redirect_stdout(io.StringIO()),
            ):
                count = validate_formulas.validate_formula(path, verify_sha=True)
            self.assertEqual(count, 4)
            # Shared source tarball URL is only downloaded once.
            self.assertEqual(len(called_urls), 3)

            # Corrupt one payload and confirm mismatch is detected.
            blobs[src_url] = b"tampered"
            with (
                mock.patch("urllib.request.urlopen", side_effect=fake_urlopen),
                redirect_stdout(io.StringIO()),
                self.assertRaisesRegex(AssertionError, r"SHA-256 mismatch"),
            ):
                validate_formulas.validate_formula(path, verify_sha=True)


class TestCheckUpdates(unittest.TestCase):
    def test_compare_versions_ordering(self) -> None:
        self.assertEqual(check_updates.compare_versions("0.2.1", "0.10.0"), -1)
        self.assertEqual(check_updates.compare_versions("0.10.0", "0.2.1"), 1)
        self.assertEqual(check_updates.compare_versions("v0.10.0", "0.10.0"), 0)
        self.assertEqual(check_updates.compare_versions("1.0", "1.0.0"), 0)
        self.assertEqual(check_updates.compare_versions("1.0.0-rc.1", "1.0.0"), -1)
        self.assertEqual(check_updates.compare_versions("1.0.0", "1.0.0-rc.1"), 1)
        self.assertEqual(check_updates.compare_versions("1.0.0-rc.2", "1.0.0-rc.10"), -1)
        self.assertEqual(check_updates.compare_versions("1.0.0-alpha.1", "1.0.0-alpha.beta"), -1)
        self.assertEqual(check_updates.compare_versions("1.2.3+build.1", "1.2.3+build.9"), 0)

        with self.assertRaises(ValueError):
            check_updates.compare_versions("not-a-version", "1.0.0")

    def test_parse_sha256sums_valid_and_invalid(self) -> None:
        raw = f"""
# Release checksums
{SHA_A.upper()}  demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz
{SHA_B} *./dist/demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz
{SHA_C} oa-macos-arm64.tar.gz
"""
        parsed = check_updates.parse_sha256sums(raw)
        self.assertEqual(
            parsed,
            {
                "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": SHA_A,
                "demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz": SHA_B,
                "oa-macos-arm64.tar.gz": SHA_C,
            },
        )

        # Duplicate identical entry is allowed; conflicting digest is rejected.
        self.assertEqual(
            check_updates.parse_sha256sums(f"{SHA_A}  foo.tar.gz\n{SHA_A}  foo.tar.gz\n"),
            {"foo.tar.gz": SHA_A},
        )
        with self.assertRaisesRegex(ValueError, "Conflicting SHA-256"):
            check_updates.parse_sha256sums(f"{SHA_A}  foo.tar.gz\n{SHA_B}  foo.tar.gz\n")

        for bad_line in (
            f"{'a' * 63}  short.tar.gz",
            f"{'z' * 64}  nonhex.tar.gz",
            f"{SHA_A}",
            "garbage line without digest",
        ):
            with self.subTest(bad_line=bad_line), self.assertRaises(ValueError):
                check_updates.parse_sha256sums(bad_line)

    def test_extract_formula_metadata_on_real_formulas(self) -> None:
        expected = {
            "bincompat": "0.2.0",
            "convto": "0.2.1",
            "isa-audit": "0.4.0",
            "oa": "0.10.0",
        }
        for name, version in expected.items():
            path = str(REPO_ROOT / "Formula" / f"{name}.rb")
            meta = check_updates.extract_formula_metadata(path)
            self.assertEqual(meta.name, name)
            self.assertEqual(meta.version, version)
            self.assertEqual(meta.repo, f"alexander-src/{name}")
            self.assertEqual(len(meta.artifacts), 4)

    def test_render_updated_formula_produces_valid_formula(self) -> None:
        old_text = make_valid_formula(version="0.2.0")
        new_mac_sha = "1" * 64
        new_lin_sha = "2" * 64
        new_src_sha = "3" * 64
        new_src_url = (
            "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz"
        )

        updated = check_updates.render_updated_formula(
            old_text,
            old_version="0.2.0",
            new_version="v0.3.0",
            sha256_by_url={new_src_url: new_src_sha},
            sha256_by_asset={
                "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": new_mac_sha,
                "demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz": new_lin_sha,
            },
        )
        self.assertIn('version "0.3.0"', updated)
        self.assertIn(f'sha256 "{new_mac_sha}"', updated)
        self.assertIn(f'sha256 "{new_lin_sha}"', updated)
        self.assertEqual(updated.count(f'sha256 "{new_src_sha}"'), 2)
        self.assertIn('assert_match "demo-tool 0.3.0"', updated)
        self.assertNotIn("0.2.0", updated)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_render_updated_real_oa_formula_updates_doctor_test_version(self) -> None:
        oa_path = REPO_ROOT / "Formula" / "oa.rb"
        old_text = oa_path.read_text(encoding="utf-8")
        updated = check_updates.render_updated_formula(
            old_text,
            old_version="0.10.0",
            new_version="0.11.0",
            sha256_by_asset={
                "oa-macos-arm64.tar.gz": "1" * 64,
                "oa-macos-x86_64.tar.gz": "2" * 64,
                "oa-linux-aarch64.tar.gz": "3" * 64,
                "oa-linux-x86_64.tar.gz": "4" * 64,
            },
        )
        self.assertIn('assert_match "oa 0.11.0"', updated)
        self.assertIn('\'"version": "0.11.0"\'', updated)
        self.assertNotIn("0.10.0", updated)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "oa.rb")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_render_updated_formula_rejects_missing_or_bad_digest(self) -> None:
        old_text = make_valid_formula(version="0.2.0")
        with self.assertRaisesRegex(ValueError, "Missing SHA-256"):
            check_updates.render_updated_formula(
                old_text,
                old_version="0.2.0",
                new_version="0.3.0",
                sha256_by_asset={"demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64},
            )
        with self.assertRaisesRegex(ValueError, "Invalid SHA-256"):
            check_updates.render_updated_formula(
                old_text,
                old_version="0.2.0",
                new_version="0.3.0",
                sha256_by_asset={
                    "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": "not-hex",
                },
            )

    def test_render_updated_readme(self) -> None:
        readme = make_readme([("demo-tool", "0.2.0"), ("other", "1.0.0")])
        updated = check_updates.render_updated_readme(readme, "demo-tool", "v0.3.0")
        self.assertIn("| `demo-tool` | `0.3.0` |", updated)
        self.assertIn("| `other` | `1.0.0` |", updated)

        plain_table = "| Formula | Version |\n| --- | --- |\n| demo-tool | 0.2.0 |\n"
        updated_plain = check_updates.render_updated_readme(plain_table, "demo-tool", "0.3.0")
        self.assertIn("| demo-tool | 0.3.0 |", updated_plain)

        with self.assertRaises(ValueError):
            check_updates.render_updated_readme(readme, "missing", "0.3.0")

    def test_resolve_release_digests_prefers_sha256sums_and_hashes_fallback(self) -> None:
        mac_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz"
        src_url = "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz"
        sums_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/SHA256SUMS.txt"

        src_bytes = b"source-archive-v0.3.0"
        expected_src_sha = hashlib.sha256(src_bytes).hexdigest()
        sums_bytes = f"{'1' * 64}  demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz\n".encode()

        downloaded: list[str] = []

        def fake_download(url: str) -> bytes:
            downloaded.append(url)
            if url == sums_url:
                return sums_bytes
            if url == src_url:
                return src_bytes
            raise AssertionError(f"Unexpected download: {url}")

        release_payload = {
            "tag_name": "v0.3.0",
            "assets": [
                {"name": "SHA256SUMS.txt", "browser_download_url": sums_url},
            ],
        }
        by_url, by_asset = check_updates.resolve_release_digests(
            [mac_url, src_url, src_url],
            release_payload,
            downloader=fake_download,
        )
        self.assertEqual(by_asset, {"demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64})
        self.assertEqual(by_url, {src_url: expected_src_sha})
        self.assertEqual(downloaded, [sums_url, src_url])

    def test_github_headers_honors_github_token(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            headers = check_updates.github_headers()
            self.assertNotIn("Authorization", headers)
        with mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_secret"}, clear=True):
            headers = check_updates.github_headers()
            self.assertEqual(headers["Authorization"], "Bearer ghp_secret")

    def test_cli_check_dry_run_and_write_offline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            formula_path = os.path.join(formula_dir, "demo-tool.rb")
            readme_path = os.path.join(tmp, "README.md")

            original_formula = make_valid_formula(version="0.2.0")
            original_readme = make_readme([("demo-tool", "0.2.0")])
            with open(formula_path, "w", encoding="utf-8") as fh:
                fh.write(original_formula)
            with open(readme_path, "w", encoding="utf-8") as fh:
                fh.write(original_readme)

            # 1. Up-to-date --check returns 0.
            up_to_date_release = {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/alexander-src/demo-tool/releases/tag/v0.2.0",
                "assets": [],
            }
            out = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", return_value=up_to_date_release
                ),
                redirect_stdout(out),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--check"]
                )
            self.assertEqual(rc, 0)
            self.assertIn("UP-TO-DATE", out.getvalue())

            # 2. Outdated --check --json returns 1 and reports drift.
            sums_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/SHA256SUMS.txt"
            src_url = "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz"
            outdated_release = {
                "tag_name": "v0.3.0",
                "html_url": "https://github.com/alexander-src/demo-tool/releases/tag/v0.3.0",
                "assets": [{"name": "SHA256SUMS.txt", "browser_download_url": sums_url}],
            }
            sums_bytes = (
                f"{'1' * 64}  demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz\n"
                f"{'2' * 64}  demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz\n"
            ).encode()
            src_bytes = b"source-0.3.0"

            def fake_download(url: str, token: str | None = None, timeout: int = 60) -> bytes:
                if url == sums_url:
                    return sums_bytes
                if url == src_url:
                    return src_bytes
                raise AssertionError(f"Unexpected URL: {url}")

            out = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", return_value=outdated_release
                ),
                redirect_stdout(out),
            ):
                rc = check_updates.main(
                    [
                        "--formula-dir",
                        formula_dir,
                        "--readme",
                        readme_path,
                        "--check",
                        "--json",
                    ]
                )
            self.assertEqual(rc, 1)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload[0]["status"], "outdated")
            self.assertEqual(payload[0]["latest_version"], "0.3.0")

            # 3. --dry-run prints diff without modifying disk.
            out = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", return_value=outdated_release
                ),
                mock.patch.object(check_updates, "download_bytes", side_effect=fake_download),
                redirect_stdout(out),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--dry-run"]
                )
            self.assertEqual(rc, 0)
            self.assertIn('+  version "0.3.0"', out.getvalue())
            self.assertIn("+| `demo-tool` | `0.3.0` |", out.getvalue())
            self.assertEqual(pathlib.Path(formula_path).read_text(encoding="utf-8"), original_formula)
            self.assertEqual(pathlib.Path(readme_path).read_text(encoding="utf-8"), original_readme)

            # 4. --write updates formula and README, and strict validator passes.
            out = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", return_value=outdated_release
                ),
                mock.patch.object(check_updates, "download_bytes", side_effect=fake_download),
                redirect_stdout(out),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--write"]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(validate_formulas.validate_tap(formula_dir, readme_path), (1, 4))
            self.assertIn('version "0.3.0"', pathlib.Path(formula_path).read_text(encoding="utf-8"))
            self.assertIn("| `demo-tool` | `0.3.0` |", pathlib.Path(readme_path).read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
