"""Offline unit tests for scripts/validate_formulas.py and scripts/check_updates.py."""
from __future__ import annotations

import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from email.message import Message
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


def make_elf64_header(e_machine: int, ei_class: int = 2, little_endian: bool = True) -> bytes:
    ei_data = 1 if little_endian else 2
    endian = "<" if little_endian else ">"
    ident = b"\x7fELF" + bytes([ei_class, ei_data, 1]) + b"\x00" * 9
    return ident + struct.pack(f"{endian}HH", 2, e_machine) + b"\x00" * 44


def make_macho64_header(cputype: int, little_endian: bool = True) -> bytes:
    if little_endian:
        return struct.pack("<II", 0xFEEDFACF, cputype) + b"\x00" * 24
    return struct.pack(">II", 0xFEEDFACF, cputype) + b"\x00" * 24


def make_fat_macho_header(cputypes: list[int]) -> bytes:
    parts = [struct.pack(">II", 0xCAFEBABE, len(cputypes))]
    for cputype in cputypes:
        parts.append(struct.pack(">IIIII", cputype, 0, 0x1000, 0x100, 12))
    return b"".join(parts)


def make_targz_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for name, data in files.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(data)
            info.mode = 0o755
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def make_zip_bytes(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, mode="w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def make_valid_manpage(name: str = "demo-tool", version: str = "1.0.0") -> bytes:
    escaped = name.upper().replace("-", r"\-")
    lower_escaped = name.replace("-", r"\-")
    return (
        f'.TH {escaped} 1 "2026-11-30" "{lower_escaped} {version}" "User Commands"\n'
        ".SH NAME\n"
        f"{lower_escaped} \\- synthetic test CLI\n"
        ".SH SYNOPSIS\n"
        f".B {lower_escaped}\n"
        "[OPTIONS]\n"
    ).encode()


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
  desc "Compact CLI using on_arm and on_intel blocks"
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
            "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz": make_targz_bytes(
                {"demo-tool-v0.2.0-aarch64-apple-darwin/demo-tool": make_macho64_header(0x0100000C)}
            ),
            "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.2.0.tar.gz": make_targz_bytes(
                {"demo-tool-0.2.0/Cargo.toml": b'[package]\nname = "demo-tool"\n'}
            ),
            "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz": make_targz_bytes(
                {"demo-tool-v0.2.0-x86_64-unknown-linux-gnu/demo-tool": make_elf64_header(62)}
            ),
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

    def test_rejects_swapped_arch_urls(self) -> None:
        # Put x86_64 macOS URL into the arm? branch.
        swapped_macos = make_valid_formula().replace(
            "demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
            "demo-tool-v0.2.0-x86_64-apple-darwin.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", swapped_macos)
            with self.assertRaisesRegex(
                AssertionError, r"\(macos, arm64\) branch uses x86_64 url"
            ):
                validate_formulas.validate_formula(path)

        # Put aarch64 Linux URL into the intel? branch.
        swapped_linux = make_valid_formula().replace(
            "demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz",
            "demo-tool-v0.2.0-aarch64-unknown-linux-gnu.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", swapped_linux)
            with self.assertRaisesRegex(
                AssertionError, r"\(linux, x86_64\) branch uses arm64 url"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_wrong_os_url_in_branch(self) -> None:
        # Put Linux arm64 URL inside on_macos arm? branch.
        wrong_os = make_valid_formula().replace(
            "demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
            "demo-tool-v0.2.0-aarch64-unknown-linux-gnu.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", wrong_os)
            with self.assertRaisesRegex(
                AssertionError, r"\(macos, arm64\) branch uses linux url"
            ):
                validate_formulas.validate_formula(path)

        # Put macOS x86_64 URL inside on_linux intel? branch.
        wrong_os_linux = make_valid_formula().replace(
            "demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz",
            "demo-tool-v0.2.0-x86_64-apple-darwin.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", wrong_os_linux)
            with self.assertRaisesRegex(
                AssertionError, r"\(linux, x86_64\) branch uses macos url"
            ):
                validate_formulas.validate_formula(path)

    def test_rejects_missing_or_stray_rust_build_dep(self) -> None:
        # Missing depends_on "rust" => :build in a source-fallback branch.
        missing_rust = make_valid_formula().replace('      depends_on "rust" => :build\n', "", 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", missing_rust)
            with self.assertRaisesRegex(
                AssertionError, r'missing \'depends_on "rust" => :build\''
            ):
                validate_formulas.validate_formula(path)

        # Stray depends_on "rust" => :build inside a prebuilt branch.
        stray_branch_rust = make_valid_formula().replace(
            f'      sha256 "{SHA_A}"\n',
            f'      sha256 "{SHA_A}"\n      depends_on "rust" => :build\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "demo-tool.rb", stray_branch_rust)
            with self.assertRaisesRegex(
                AssertionError, r'has stray \'depends_on "rust" => :build\''
            ):
                validate_formulas.validate_formula(path)

        # Stray top-level depends_on "rust" => :build on a 4-arch prebuilt formula.
        oa_text = (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8")
        stray_top_rust = oa_text.replace(
            '  license "MIT"\n',
            '  license "MIT"\n  depends_on "rust" => :build\n',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write_formula(tmp, "oa.rb", stray_top_rust)
            with self.assertRaisesRegex(
                AssertionError, r'prebuilt-only formula contains stray'
            ):
                validate_formulas.validate_formula(path)

    def test_validate_tar_safety_rejects_traversal_and_unsafe_links(self) -> None:
        def _tar_with_member(info: tarfile.TarInfo, payload: bytes = b"") -> bytes:
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tar:
                if info.isfile():
                    info.size = len(payload)
                    tar.addfile(info, io.BytesIO(payload))
                else:
                    tar.addfile(info)
            return buf.getvalue()

        for bad_name in ("../evil", "foo/../../evil", "/etc/passwd"):
            with self.subTest(bad_name=bad_name):
                info = tarfile.TarInfo(name=bad_name)
                raw = _tar_with_member(info, b"x")
                with (
                    tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar,
                    self.assertRaisesRegex(AssertionError, "unsafe archive member path"),
                ):
                    validate_formulas.validate_tar_safety(tar, "test")

        # Symlink escaping archive root.
        sym = tarfile.TarInfo(name="dir/link")
        sym.type = tarfile.SYMTYPE
        sym.linkname = "../../etc/passwd"
        raw_sym = _tar_with_member(sym)
        with (
            tarfile.open(fileobj=io.BytesIO(raw_sym), mode="r:gz") as tar,
            self.assertRaisesRegex(AssertionError, "escapes extraction root"),
        ):
            validate_formulas.validate_tar_safety(tar, "test")

        # Hardlink with parent traversal.
        hlnk = tarfile.TarInfo(name="dir/hard")
        hlnk.type = tarfile.LNKTYPE
        hlnk.linkname = "../secret"
        raw_hlnk = _tar_with_member(hlnk)
        with (
            tarfile.open(fileobj=io.BytesIO(raw_hlnk), mode="r:gz") as tar,
            self.assertRaisesRegex(AssertionError, "escapes extraction root"),
        ):
            validate_formulas.validate_tar_safety(tar, "test")

        # Safe relative symlink inside archive root passes.
        ok_sym = tarfile.TarInfo(name="dir/alias")
        ok_sym.type = tarfile.SYMTYPE
        ok_sym.linkname = "./bin"
        raw_ok = _tar_with_member(ok_sym)
        with tarfile.open(fileobj=io.BytesIO(raw_ok), mode="r:gz") as tar:
            members = validate_formulas.validate_tar_safety(tar, "test")
            self.assertEqual(len(members), 1)

    def test_validate_binary_header_elf64_match_and_mismatch(self) -> None:
        elf_x64 = make_elf64_header(62)
        elf_arm64 = make_elf64_header(183)
        elf32_x64 = make_elf64_header(62, ei_class=1)

        validate_formulas.validate_binary_header(elf_x64, "linux", "x86_64", "ctx")
        validate_formulas.validate_binary_header(elf_arm64, "linux", "arm64", "ctx")

        with self.assertRaisesRegex(AssertionError, "e_machine mismatch"):
            validate_formulas.validate_binary_header(elf_x64, "linux", "arm64", "ctx")
        with self.assertRaisesRegex(AssertionError, "e_machine mismatch"):
            validate_formulas.validate_binary_header(elf_arm64, "linux", "x86_64", "ctx")
        with self.assertRaisesRegex(AssertionError, "expected ELF64"):
            validate_formulas.validate_binary_header(elf32_x64, "linux", "x86_64", "ctx")
        with self.assertRaisesRegex(AssertionError, "expected ELF magic"):
            validate_formulas.validate_binary_header(
                make_macho64_header(0x0100000C), "linux", "arm64", "ctx"
            )

    def test_validate_binary_header_macho64_and_fat_match_and_mismatch(self) -> None:
        macho_arm64 = make_macho64_header(0x0100000C, little_endian=True)
        macho_x64 = make_macho64_header(0x01000007, little_endian=True)
        macho_arm64_be = make_macho64_header(0x0100000C, little_endian=False)
        fat_both = make_fat_macho_header([0x0100000C, 0x01000007])
        fat_x64_only = make_fat_macho_header([0x01000007])

        validate_formulas.validate_binary_header(macho_arm64, "macos", "arm64", "ctx")
        validate_formulas.validate_binary_header(macho_x64, "macos", "x86_64", "ctx")
        validate_formulas.validate_binary_header(macho_arm64_be, "macos", "arm64", "ctx")
        validate_formulas.validate_binary_header(fat_both, "macos", "arm64", "ctx")
        validate_formulas.validate_binary_header(fat_both, "macos", "x86_64", "ctx")
        validate_formulas.validate_binary_header(fat_x64_only, "macos", "x86_64", "ctx")

        with self.assertRaisesRegex(AssertionError, "cputype mismatch"):
            validate_formulas.validate_binary_header(macho_arm64, "macos", "x86_64", "ctx")
        with self.assertRaisesRegex(AssertionError, "cputype mismatch"):
            validate_formulas.validate_binary_header(macho_x64, "macos", "arm64", "ctx")
        with self.assertRaisesRegex(AssertionError, "Fat Mach-O missing cputype"):
            validate_formulas.validate_binary_header(fat_x64_only, "macos", "arm64", "ctx")
        with self.assertRaisesRegex(AssertionError, "expected Mach-O 64-bit or Fat Mach-O magic"):
            validate_formulas.validate_binary_header(
                make_elf64_header(62), "macos", "x86_64", "ctx"
            )

    def test_validate_archive_bytes_source_cargo_toml_and_missing_binary(self) -> None:
        src_branch = validate_formulas.PlatformArtifact(
            os_name="macos",
            arch="x86_64",
            url="https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.2.0.tar.gz",
            sha256=SHA_B,
            is_source_archive=True,
            has_rust_build_dep=True,
        )
        ok_src = make_targz_bytes({"demo-tool-0.2.0/Cargo.toml": b"[package]\n"})
        validate_formulas.validate_archive_bytes(ok_src, "demo-tool", src_branch, "src")

        no_cargo = make_targz_bytes({"demo-tool-0.2.0/README.md": b"hi"})
        with self.assertRaisesRegex(AssertionError, "does not contain Cargo.toml"):
            validate_formulas.validate_archive_bytes(no_cargo, "demo-tool", src_branch, "src")

        bin_branch = validate_formulas.PlatformArtifact(
            os_name="linux",
            arch="arm64",
            url="https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-unknown-linux-gnu.tar.gz",
            sha256=SHA_C,
            is_source_archive=False,
            has_rust_build_dep=False,
        )
        missing_bin = make_targz_bytes({"demo-tool/other-bin": make_elf64_header(183)})
        with self.assertRaisesRegex(AssertionError, "does not contain binary 'demo-tool'"):
            validate_formulas.validate_archive_bytes(missing_bin, "demo-tool", bin_branch, "bin")

    def test_download_artifact_retry_and_github_token(self) -> None:
        sleeps: list[float] = []
        seen_auth: list[str | None] = []
        calls = 0

        def flaky(req, timeout=60):
            nonlocal calls
            calls += 1
            seen_auth.append(req.get_header("Authorization"))
            if calls == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 429, "Too Many Requests", Message(), io.BytesIO()
                )
            if calls == 2:
                raise urllib.error.HTTPError(
                    req.full_url, 503, "Service Unavailable", Message(), io.BytesIO()
                )
            return _FakeResponse(b"archive-bytes")

        with (
            mock.patch.dict(os.environ, {"GITHUB_TOKEN": "ghp_tok"}, clear=True),
            mock.patch("urllib.request.urlopen", side_effect=flaky),
        ):
            data = validate_formulas.download_artifact(
                "https://github.com/alexander-src/oa/releases/download/v0.10.0/oa-linux-x86_64.tar.gz",
                max_retries=3,
                backoff_base=0.1,
                sleep_fn=sleeps.append,
            )
        self.assertEqual(data, b"archive-bytes")
        self.assertEqual(calls, 3)
        self.assertEqual(sleeps, [0.1, 0.2])
        self.assertEqual(seen_auth, ["Bearer ghp_tok"] * 3)

        # HTTP 404 fails immediately without retry.
        no_retry_sleeps: list[float] = []

        def fail_404(req, timeout=60):
            raise urllib.error.HTTPError(
                req.full_url, 404, "Not Found", Message(), io.BytesIO()
            )

        with (
            mock.patch("urllib.request.urlopen", side_effect=fail_404),
            self.assertRaises(urllib.error.HTTPError) as cm,
        ):
            validate_formulas.download_artifact(
                "https://github.com/alexander-src/oa/releases/download/v9.9.9/missing.tar.gz",
                max_retries=3,
                backoff_base=0.1,
                sleep_fn=no_retry_sleeps.append,
            )
        cm.exception.close()
        self.assertEqual(no_retry_sleeps, [])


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
        readme_versions = validate_formulas.parse_readme_formulas(
            (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        )
        formula_paths = sorted((REPO_ROOT / "Formula").glob("*.rb"))
        self.assertEqual(len(formula_paths), 4)
        for path in formula_paths:
            name = path.stem
            meta = check_updates.extract_formula_metadata(str(path))
            self.assertEqual(meta.name, name)
            self.assertEqual(meta.version, readme_versions[name])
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
        old_version = check_updates.extract_formula_metadata(str(oa_path), old_text).version
        new_version = "99.0.0"
        updated = check_updates.render_updated_formula(
            old_text,
            old_version=old_version,
            new_version=new_version,
            sha256_by_asset={
                "oa-macos-arm64.tar.gz": "1" * 64,
                "oa-macos-x86_64.tar.gz": "2" * 64,
                "oa-linux-aarch64.tar.gz": "3" * 64,
                "oa-linux-x86_64.tar.gz": "4" * 64,
            },
        )
        self.assertIn(f'assert_match "oa {new_version}"', updated)
        self.assertIn(f'\'"version": "{new_version}"\'', updated)
        self.assertNotIn(old_version, updated)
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

            # 2. Outdated --check --json returns 1 and reports drift + asset summary.
            sums_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/SHA256SUMS.txt"
            mac_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz"
            src_url = "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz"
            mac_tar_bytes = make_targz_bytes(
                {"demo-tool-v0.3.0-aarch64-apple-darwin/demo-tool": make_macho64_header(0x0100000C)}
            )
            mac_sha = hashlib.sha256(mac_tar_bytes).hexdigest()
            outdated_release = {
                "tag_name": "v0.3.0",
                "html_url": "https://github.com/alexander-src/demo-tool/releases/tag/v0.3.0",
                "assets": [
                    {"name": "SHA256SUMS.txt", "browser_download_url": sums_url},
                    {
                        "name": "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz",
                        "browser_download_url": mac_url,
                    },
                ],
            }
            sums_bytes = (
                f"{mac_sha}  demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz\n"
                f"{'2' * 64}  demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz\n"
            ).encode()
            src_bytes = b"source-0.3.0"

            def fake_download(url: str, token: str | None = None, timeout: int = 60) -> bytes:
                if url == sums_url:
                    return sums_bytes
                if url == src_url:
                    return src_bytes
                if url == mac_url:
                    return mac_tar_bytes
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
            self.assertEqual(payload[0]["assets"]["total"], 2)
            self.assertTrue(payload[0]["assets"]["has_sha256sums"])
            self.assertEqual(
                payload[0]["assets"]["prebuilt_platforms"],
                {"macos/arm64": "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz"},
            )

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

    def test_match_release_platform_assets_rust_triples_and_oa_naming(self) -> None:
        rust_release = {
            "tag_name": "v0.5.0",
            "assets": [
                {
                    "name": "isa-audit-v0.5.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": "https://example.test/mac-arm.tar.gz",
                },
                {
                    "name": "isa-audit-v0.5.0-x86_64-apple-darwin.tar.gz",
                    "browser_download_url": "https://example.test/mac-x64.tar.gz",
                },
                {
                    "name": "isa-audit-v0.5.0-aarch64-unknown-linux-gnu.tar.gz",
                    "browser_download_url": "https://example.test/lin-arm-gnu.tar.gz",
                },
                {
                    "name": "isa-audit-v0.5.0-x86_64-unknown-linux-musl.tar.gz",
                    "browser_download_url": "https://example.test/lin-x64-musl.tar.gz",
                },
                {
                    "name": "isa-audit-v0.5.0-x86_64-unknown-linux-gnu.tar.gz",
                    "browser_download_url": "https://example.test/lin-x64-gnu.tar.gz",
                },
                {
                    "name": "isa-audit-v0.5.0-x86_64-pc-windows-msvc.zip",
                    "browser_download_url": "https://example.test/win-x64.zip",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "browser_download_url": "https://example.test/SHA256SUMS.txt",
                },
            ],
        }
        matched = check_updates.match_release_platform_assets(rust_release)
        self.assertEqual(
            matched,
            {
                ("macos", "arm64"): "https://example.test/mac-arm.tar.gz",
                ("macos", "x86_64"): "https://example.test/mac-x64.tar.gz",
                ("linux", "arm64"): "https://example.test/lin-arm-gnu.tar.gz",
                ("linux", "x86_64"): "https://example.test/lin-x64-gnu.tar.gz",
            },
        )

        oa_release = {
            "tag_name": "v0.11.0",
            "assets": [
                {
                    "name": "oa-macos-arm64.tar.gz",
                    "browser_download_url": "https://example.test/oa-macos-arm64.tar.gz",
                },
                {
                    "name": "oa-macos-x86_64.tar.gz",
                    "browser_download_url": "https://example.test/oa-macos-x86_64.tar.gz",
                },
                {
                    "name": "oa-linux-aarch64.tar.gz",
                    "browser_download_url": "https://example.test/oa-linux-aarch64.tar.gz",
                },
                {
                    "name": "oa-linux-x86_64.tar.gz",
                    "browser_download_url": "https://example.test/oa-linux-x86_64.tar.gz",
                },
                {
                    "name": "oa-windows-x86_64.zip",
                    "browser_download_url": "https://example.test/oa-windows-x86_64.zip",
                },
            ],
        }
        self.assertEqual(
            check_updates.match_release_platform_assets(oa_release),
            {
                ("macos", "arm64"): "https://example.test/oa-macos-arm64.tar.gz",
                ("macos", "x86_64"): "https://example.test/oa-macos-x86_64.tar.gz",
                ("linux", "arm64"): "https://example.test/oa-linux-aarch64.tar.gz",
                ("linux", "x86_64"): "https://example.test/oa-linux-x86_64.tar.gz",
            },
        )

        musl_only = {
            "assets": [
                {
                    "name": "tool-v1.0.0-x86_64-unknown-linux-musl.tar.gz",
                    "browser_download_url": "https://example.test/lin-x64-musl.tar.gz",
                }
            ]
        }
        self.assertEqual(
            check_updates.match_release_platform_assets(musl_only),
            {("linux", "x86_64"): "https://example.test/lin-x64-musl.tar.gz"},
        )

    def test_parse_formula_platform_branches_for_intel_and_arm_layouts(self) -> None:
        intel_style = make_valid_formula(version="0.2.0")
        branches = check_updates.parse_formula_platform_branches(intel_style)
        self.assertEqual(
            [(b.os_name, b.arch, b.is_source_fallback) for b in branches],
            [
                ("macos", "arm64", False),
                ("macos", "x86_64", True),
                ("linux", "x86_64", False),
                ("linux", "arm64", True),
            ],
        )

        oa_text = (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8")
        oa_branches = check_updates.parse_formula_platform_branches(oa_text)
        self.assertEqual(
            [(b.os_name, b.arch, b.is_source_fallback) for b in oa_branches],
            [
                ("macos", "arm64", False),
                ("macos", "x86_64", False),
                ("linux", "arm64", False),
                ("linux", "x86_64", False),
            ],
        )

    def test_promote_two_to_four_targets_intel_layout_and_simplify_install(self) -> None:
        old_text = make_valid_formula(version="0.2.0")
        self.assertTrue(check_updates.has_source_fallback(old_text))

        platform_assets = {
            ("macos", "arm64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz",
            ("macos", "x86_64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-x86_64-apple-darwin.tar.gz",
            ("linux", "x86_64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz",
            ("linux", "arm64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-aarch64-unknown-linux-gnu.tar.gz",
        }
        planned = check_updates.plan_updated_urls(
            old_text, "0.2.0", "0.3.0", platform_assets=platform_assets
        )
        self.assertEqual(
            planned,
            [
                platform_assets[("macos", "arm64")],
                platform_assets[("macos", "x86_64")],
                platform_assets[("linux", "x86_64")],
                platform_assets[("linux", "arm64")],
            ],
        )

        digests = {
            "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64,
            "demo-tool-v0.3.0-x86_64-apple-darwin.tar.gz": "2" * 64,
            "demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz": "3" * 64,
            "demo-tool-v0.3.0-aarch64-unknown-linux-gnu.tar.gz": "4" * 64,
        }
        updated = check_updates.render_updated_formula(
            old_text,
            old_version="0.2.0",
            new_version="0.3.0",
            sha256_by_asset=digests,
            platform_assets=platform_assets,
        )

        self.assertFalse(check_updates.has_source_fallback(updated))
        self.assertNotIn('depends_on "rust" => :build', updated)
        self.assertNotIn("/archive/refs/tags/", updated)
        self.assertNotIn("Cargo.toml", updated)
        self.assertIn('  def install\n    bin.install "demo-tool"\n  end', updated)
        self.assertIn(platform_assets[("macos", "x86_64")], updated)
        self.assertIn(platform_assets[("linux", "arm64")], updated)
        self.assertIn('assert_match "demo-tool 0.3.0"', updated)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_promote_two_to_four_targets_arm_predicate_layout(self) -> None:
        arm_layout_formula = f'''class ArmTool < Formula
  desc "Formula using Hardware::CPU.arm? on both macOS and Linux"
  homepage "https://github.com/alexander-src/arm-tool"
  version "0.1.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/arm-tool/releases/download/v0.1.0/arm-tool-macos-arm64.tar.gz"
      sha256 "{SHA_A}"
    else
      url "https://github.com/alexander-src/arm-tool/archive/refs/tags/v0.1.0.tar.gz"
      sha256 "{SHA_B}"
      depends_on "rust" => :build
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/arm-tool/archive/refs/tags/v0.1.0.tar.gz"
      sha256 "{SHA_B}"
      depends_on "rust" => :build
    else
      url "https://github.com/alexander-src/arm-tool/releases/download/v0.1.0/arm-tool-linux-x86_64.tar.gz"
      sha256 "{SHA_C}"
    end
  end

  def install
    if File.exist?("Cargo.toml")
      system "cargo", "install", *std_cargo_args
    else
      bin.install "arm-tool"
    end
  end

  test do
    assert_match "arm-tool 0.1.0", shell_output("#{{bin}}/arm-tool --version")
  end
end
'''
        platform_assets = {
            ("macos", "arm64"): "https://github.com/alexander-src/arm-tool/releases/download/v0.2.0/arm-tool-macos-arm64.tar.gz",
            ("macos", "x86_64"): "https://github.com/alexander-src/arm-tool/releases/download/v0.2.0/arm-tool-macos-x86_64.tar.gz",
            ("linux", "arm64"): "https://github.com/alexander-src/arm-tool/releases/download/v0.2.0/arm-tool-linux-aarch64.tar.gz",
            ("linux", "x86_64"): "https://github.com/alexander-src/arm-tool/releases/download/v0.2.0/arm-tool-linux-x86_64.tar.gz",
        }
        digests = {
            "arm-tool-macos-arm64.tar.gz": "1" * 64,
            "arm-tool-macos-x86_64.tar.gz": "2" * 64,
            "arm-tool-linux-aarch64.tar.gz": "3" * 64,
            "arm-tool-linux-x86_64.tar.gz": "4" * 64,
        }
        updated = check_updates.render_updated_formula(
            arm_layout_formula,
            old_version="0.1.0",
            new_version="0.2.0",
            sha256_by_asset=digests,
            platform_assets=platform_assets,
        )
        branches = check_updates.parse_formula_platform_branches(updated)
        self.assertEqual(
            {(b.os_name, b.arch): b.url for b in branches},
            platform_assets,
        )
        self.assertFalse(check_updates.has_source_fallback(updated))
        self.assertNotIn("Cargo.toml", updated)
        self.assertNotIn('depends_on "rust" => :build', updated)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "arm-tool.rb")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_partial_promotion_keeps_remaining_rust_fallback_and_cargo_install(self) -> None:
        old_text = make_valid_formula(version="0.2.0")
        platform_assets = {
            ("macos", "arm64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz",
            ("macos", "x86_64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-x86_64-apple-darwin.tar.gz",
            ("linux", "x86_64"): "https://github.com/alexander-src/demo-tool/releases/download/v0.3.0/demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz",
        }
        src_url = "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz"
        updated = check_updates.render_updated_formula(
            old_text,
            old_version="0.2.0",
            new_version="0.3.0",
            sha256_by_url={src_url: "9" * 64},
            sha256_by_asset={
                "demo-tool-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64,
                "demo-tool-v0.3.0-x86_64-apple-darwin.tar.gz": "2" * 64,
                "demo-tool-v0.3.0-x86_64-unknown-linux-gnu.tar.gz": "3" * 64,
            },
            platform_assets=platform_assets,
        )
        self.assertTrue(check_updates.has_source_fallback(updated))
        self.assertEqual(updated.count('depends_on "rust" => :build'), 1)
        self.assertIn('if File.exist?("Cargo.toml")', updated)
        self.assertIn(platform_assets[("macos", "x86_64")], updated)
        self.assertIn(src_url, updated)

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(updated)
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_render_updated_readme_updates_platforms_column(self) -> None:
        readme = (
            "# homebrew-tap\n\n"
            "## Formulas\n\n"
            "| Formula | Version | Platforms | Description |\n"
            "| --- | --- | --- | --- |\n"
            "| `demo-tool` | `0.2.0` | Prebuilt macOS arm64 + Linux x86_64; Cargo source fallback on Intel macOS + Linux arm64 | Demo tool |\n"
            "| `other` | `1.0.0` | Prebuilt macOS arm64 + Linux x86_64 | Other tool |\n"
        )
        updated = check_updates.render_updated_readme(
            readme,
            "demo-tool",
            "0.3.0",
            platforms=check_updates.ALL_PREBUILT_PLATFORMS_TEXT,
        )
        self.assertIn(
            f"| `demo-tool` | `0.3.0` | {check_updates.ALL_PREBUILT_PLATFORMS_TEXT} | Demo tool |",
            updated,
        )
        self.assertIn("| `other` | `1.0.0` | Prebuilt macOS arm64 + Linux x86_64 | Other tool |", updated)

    def test_resolve_release_digests_api_digest_cross_check_and_mismatch(self) -> None:
        mac_url = "https://example.test/demo-v0.3.0-aarch64-apple-darwin.tar.gz"
        sums_url = "https://example.test/SHA256SUMS.txt"

        # 1. GitHub API asset["digest"] resolves without any downloads when SHA256SUMS absent.
        api_only_release = {
            "assets": [
                {
                    "name": "demo-v0.3.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": mac_url,
                    "digest": f"sha256:{'1' * 64}",
                }
            ]
        }
        downloaded: list[str] = []

        def fail_download(url: str) -> bytes:
            downloaded.append(url)
            raise AssertionError(f"Should not download {url}")

        by_url, by_asset = check_updates.resolve_release_digests(
            [mac_url], api_only_release, downloader=fail_download
        )
        self.assertEqual(by_url, {})
        self.assertEqual(by_asset, {"demo-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64})
        self.assertEqual(downloaded, [])

        # 2. Both API digest and SHA256SUMS.txt agree (including SHA256SUMS.txt's own digest).
        sums_bytes = f"{'1' * 64}  demo-v0.3.0-aarch64-apple-darwin.tar.gz\n".encode()
        sums_sha = hashlib.sha256(sums_bytes).hexdigest()
        matching_release = {
            "assets": [
                {
                    "name": "demo-v0.3.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": mac_url,
                    "digest": f"sha256:{'1' * 64}",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "browser_download_url": sums_url,
                    "digest": f"sha256:{sums_sha}",
                },
            ]
        }
        by_url, by_asset = check_updates.resolve_release_digests(
            [mac_url], matching_release, downloader=lambda u: sums_bytes
        )
        self.assertEqual(by_url, {})
        self.assertEqual(by_asset, {"demo-v0.3.0-aarch64-apple-darwin.tar.gz": "1" * 64})

        # 3. API digest disagrees with SHA256SUMS.txt -> raises ValueError.
        bad_sums_bytes = f"{'2' * 64}  demo-v0.3.0-aarch64-apple-darwin.tar.gz\n".encode()
        mismatch_release = {
            "assets": [
                {
                    "name": "demo-v0.3.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": mac_url,
                    "digest": f"sha256:{'1' * 64}",
                },
                {
                    "name": "SHA256SUMS.txt",
                    "browser_download_url": sums_url,
                    "digest": f"sha256:{hashlib.sha256(bad_sums_bytes).hexdigest()}",
                },
            ]
        }
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            check_updates.resolve_release_digests(
                [mac_url], mismatch_release, downloader=lambda u: bad_sums_bytes
            )

        # 4. Downloaded SHA256SUMS.txt bytes disagree with its own API digest.
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch for 'SHA256SUMS.txt'"):
            check_updates.resolve_release_digests(
                [mac_url], matching_release, downloader=lambda u: b"tampered"
            )

        # 5. Malformed API digest raises ValueError.
        malformed_release = {
            "assets": [
                {
                    "name": "demo-v0.3.0-aarch64-apple-darwin.tar.gz",
                    "browser_download_url": mac_url,
                    "digest": "sha256:short",
                }
            ]
        }
        with self.assertRaisesRegex(ValueError, "Malformed GitHub API digest"):
            check_updates.resolve_release_digests(
                [mac_url], malformed_release, downloader=fail_download
            )

    def test_http_retry_backoff_and_non_retryable_404(self) -> None:
        sleeps: list[float] = []
        attempts = 0
        payload = json.dumps({"tag_name": "v0.3.0", "assets": []}).encode()

        def flaky_urlopen(req, timeout=30):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                hdrs = Message()
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", hdrs, None)
            if attempts == 2:
                hdrs = Message()
                raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", hdrs, None)
            if attempts == 3:
                raise urllib.error.URLError("temporary dns failure")
            return _FakeResponse(payload)

        with mock.patch("urllib.request.urlopen", side_effect=flaky_urlopen):
            res = check_updates.fetch_latest_release(
                "alexander-src/demo-tool",
                max_retries=3,
                backoff_base=0.1,
                sleep_fn=sleeps.append,
            )
        self.assertEqual(res["tag_name"], "v0.3.0")
        self.assertEqual(attempts, 4)
        self.assertEqual(sleeps, [0.1, 0.2, 0.4])

        # download_bytes retries on 502 and succeeds.
        dl_sleeps: list[float] = []
        dl_calls = 0

        def flaky_download(req, timeout=60):
            nonlocal dl_calls
            dl_calls += 1
            if dl_calls == 1:
                raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", Message(), None)
            return _FakeResponse(b"ok-bytes")

        with mock.patch("urllib.request.urlopen", side_effect=flaky_download):
            data = check_updates.download_bytes(
                "https://github.com/alexander-src/demo-tool/archive/refs/tags/v0.3.0.tar.gz",
                max_retries=2,
                backoff_base=0.05,
                sleep_fn=dl_sleeps.append,
            )
        self.assertEqual(data, b"ok-bytes")
        self.assertEqual(dl_calls, 2)
        self.assertEqual(dl_sleeps, [0.05])

        # HTTP 404 is not retried.
        not_found_sleeps: list[float] = []
        not_found_calls = 0

        def always_404(req, timeout=30):
            nonlocal not_found_calls
            not_found_calls += 1
            raise urllib.error.HTTPError(
                req.full_url, 404, "Not Found", Message(), io.BytesIO()
            )

        with (
            mock.patch("urllib.request.urlopen", side_effect=always_404),
            self.assertRaises(urllib.error.HTTPError) as cm,
        ):
            check_updates.fetch_latest_release(
                "alexander-src/missing",
                max_retries=3,
                backoff_base=0.1,
                sleep_fn=not_found_sleeps.append,
            )
        cm.exception.close()
        self.assertEqual(not_found_calls, 1)
        self.assertEqual(not_found_sleeps, [])

    def test_atomic_write_stages_promotes_and_rolls_back_zero_files_on_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            alpha_path = os.path.join(formula_dir, "alpha-cli.rb")
            beta_path = os.path.join(formula_dir, "beta-cli.rb")
            readme_path = os.path.join(tmp, "README.md")

            alpha_orig = make_valid_formula(
                name="alpha-cli", class_name="AlphaCli", version="0.2.0"
            )
            beta_orig = make_valid_formula(
                name="beta-cli", class_name="BetaCli", version="0.1.0"
            )
            readme_orig = make_readme([("alpha-cli", "0.2.0"), ("beta-cli", "0.1.0")])

            pathlib.Path(alpha_path).write_text(alpha_orig, encoding="utf-8")
            pathlib.Path(beta_path).write_text(beta_orig, encoding="utf-8")
            pathlib.Path(readme_path).write_text(readme_orig, encoding="utf-8")

            alpha_mac_url = "https://github.com/alexander-src/alpha-cli/releases/download/v0.3.0/alpha-cli-v0.3.0-aarch64-apple-darwin.tar.gz"
            alpha_mac_tar = make_targz_bytes(
                {"alpha-cli-v0.3.0-aarch64-apple-darwin/alpha-cli": make_macho64_header(0x0100000C)}
            )
            alpha_mac_sha = hashlib.sha256(alpha_mac_tar).hexdigest()

            alpha_release = {
                "tag_name": "v0.3.0",
                "html_url": "https://github.com/alexander-src/alpha-cli/releases/tag/v0.3.0",
                "assets": [
                    {
                        "name": "alpha-cli-v0.3.0-aarch64-apple-darwin.tar.gz",
                        "browser_download_url": alpha_mac_url,
                        "digest": f"sha256:{alpha_mac_sha}",
                    },
                    {
                        "name": "alpha-cli-v0.3.0-x86_64-apple-darwin.tar.gz",
                        "browser_download_url": "https://github.com/alexander-src/alpha-cli/releases/download/v0.3.0/alpha-cli-v0.3.0-x86_64-apple-darwin.tar.gz",
                        "digest": f"sha256:{'2' * 64}",
                    },
                    {
                        "name": "alpha-cli-v0.3.0-x86_64-unknown-linux-gnu.tar.gz",
                        "browser_download_url": "https://github.com/alexander-src/alpha-cli/releases/download/v0.3.0/alpha-cli-v0.3.0-x86_64-unknown-linux-gnu.tar.gz",
                        "digest": f"sha256:{'3' * 64}",
                    },
                    {
                        "name": "alpha-cli-v0.3.0-aarch64-unknown-linux-gnu.tar.gz",
                        "browser_download_url": "https://github.com/alexander-src/alpha-cli/releases/download/v0.3.0/alpha-cli-v0.3.0-aarch64-unknown-linux-gnu.tar.gz",
                        "digest": f"sha256:{'4' * 64}",
                    },
                ],
            }
            beta_bad_sums = f"{'9' * 64}  beta-cli-v0.2.0-aarch64-apple-darwin.tar.gz\n".encode()
            beta_bad_release = {
                "tag_name": "v0.2.0",
                "html_url": "https://github.com/alexander-src/beta-cli/releases/tag/v0.2.0",
                "assets": [
                    {
                        "name": "beta-cli-v0.2.0-aarch64-apple-darwin.tar.gz",
                        "browser_download_url": "https://github.com/alexander-src/beta-cli/releases/download/v0.2.0/beta-cli-v0.2.0-aarch64-apple-darwin.tar.gz",
                        "digest": f"sha256:{'8' * 64}",
                    },
                    {
                        "name": "SHA256SUMS.txt",
                        "browser_download_url": "https://example.test/beta-SHA256SUMS.txt",
                        "digest": f"sha256:{hashlib.sha256(beta_bad_sums).hexdigest()}",
                    },
                ],
            }

            def fake_atomic_download(url: str, token=None, timeout=60) -> bytes:
                if url == alpha_mac_url:
                    return alpha_mac_tar
                if url == "https://example.test/beta-SHA256SUMS.txt":
                    return beta_bad_sums
                raise AssertionError(f"Unexpected download URL: {url}")

            def fetch_with_beta_error(repo: str, token=None, timeout=30):
                if repo == "alexander-src/alpha-cli":
                    return alpha_release
                return beta_bad_release

            # 1. Second formula fails digest cross-check: ZERO files modified on disk.
            err_buf = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", side_effect=fetch_with_beta_error
                ),
                mock.patch.object(
                    check_updates, "download_bytes", side_effect=fake_atomic_download
                ),
                redirect_stdout(io.StringIO()),
                redirect_stderr(err_buf),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--write"]
                )
            self.assertEqual(rc, 2)
            self.assertIn("SHA-256 mismatch", err_buf.getvalue())
            self.assertEqual(pathlib.Path(alpha_path).read_text(encoding="utf-8"), alpha_orig)
            self.assertEqual(pathlib.Path(beta_path).read_text(encoding="utf-8"), beta_orig)
            self.assertEqual(pathlib.Path(readme_path).read_text(encoding="utf-8"), readme_orig)
            self.assertEqual(sorted(os.listdir(formula_dir)), ["alpha-cli.rb", "beta-cli.rb"])

            # 2. Pre-write validation failure (README missing beta-cli): ZERO files modified on disk.
            broken_readme = make_readme([("alpha-cli", "0.2.0")])
            pathlib.Path(readme_path).write_text(broken_readme, encoding="utf-8")

            def fetch_alpha_only_outdated(repo: str, token=None, timeout=30):
                if repo == "alexander-src/alpha-cli":
                    return alpha_release
                return {"tag_name": "v0.1.0", "assets": []}

            err_buf = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", side_effect=fetch_alpha_only_outdated
                ),
                mock.patch.object(
                    check_updates, "download_bytes", side_effect=fake_atomic_download
                ),
                redirect_stdout(io.StringIO()),
                redirect_stderr(err_buf),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--write"]
                )
            self.assertEqual(rc, 2)
            self.assertIn("staged validation failed; no files written", err_buf.getvalue())
            self.assertEqual(pathlib.Path(alpha_path).read_text(encoding="utf-8"), alpha_orig)
            self.assertEqual(pathlib.Path(readme_path).read_text(encoding="utf-8"), broken_readme)

            # 3. Valid README + 4-arch promotion commits atomically and leaves no temp files.
            pathlib.Path(readme_path).write_text(readme_orig, encoding="utf-8")
            out_buf = io.StringIO()
            with (
                mock.patch.object(
                    check_updates, "fetch_latest_release", side_effect=fetch_alpha_only_outdated
                ),
                mock.patch.object(
                    check_updates, "download_bytes", side_effect=fake_atomic_download
                ),
                redirect_stdout(out_buf),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--write"]
                )
            self.assertEqual(rc, 0)
            self.assertEqual(validate_formulas.validate_tap(formula_dir, readme_path), (2, 8))
            alpha_after = pathlib.Path(alpha_path).read_text(encoding="utf-8")
            readme_after = pathlib.Path(readme_path).read_text(encoding="utf-8")
            self.assertFalse(check_updates.has_source_fallback(alpha_after))
            self.assertNotIn("Cargo.toml", alpha_after)
            self.assertIn(
                f"| `alpha-cli` | `0.3.0` | {check_updates.ALL_PREBUILT_PLATFORMS_TEXT} |",
                readme_after,
            )
            self.assertEqual(sorted(os.listdir(formula_dir)), ["alpha-cli.rb", "beta-cli.rb"])
            self.assertEqual(
                sorted(p for p in os.listdir(tmp) if p.endswith(".tmp")),
                [],
            )

    def test_detect_manpage_in_archive_and_install_idempotency(self) -> None:
        # 1. Nested single top-level directory with <name>.1
        tar_root_man = make_targz_bytes(
            {
                "demo-tool-v0.4.0/demo-tool": make_elf64_header(62),
                "demo-tool-v0.4.0/demo-tool.1": b".TH DEMO-TOOL 1\n",
            }
        )
        self.assertEqual(
            check_updates.detect_manpage_in_archive(tar_root_man, "demo-tool"),
            "demo-tool.1",
        )

        # 2. Nested single top-level directory with man/<name>.1
        tar_subdir_man = make_targz_bytes(
            {
                "demo-tool-v0.4.0/demo-tool": make_elf64_header(62),
                "demo-tool-v0.4.0/man/demo-tool.1": b".TH DEMO-TOOL 1\n",
            }
        )
        self.assertEqual(
            check_updates.detect_manpage_in_archive(tar_subdir_man, "demo-tool"),
            "man/demo-tool.1",
        )

        # 3. Flat archive (oa layout) with ./oa.1
        tar_flat_man = make_targz_bytes(
            {
                "./oa": make_elf64_header(62),
                "./oa.1": b".TH OA 1\n",
            }
        )
        self.assertEqual(check_updates.detect_manpage_in_archive(tar_flat_man, "oa"), "oa.1")

        # 4. No manpage or empty manpage returns None
        tar_no_man = make_targz_bytes({"./oa": make_elf64_header(62)})
        self.assertIsNone(check_updates.detect_manpage_in_archive(tar_no_man, "oa"))
        tar_empty_man = make_targz_bytes({"./oa": make_elf64_header(62), "./oa.1": b""})
        self.assertIsNone(check_updates.detect_manpage_in_archive(tar_empty_man, "oa"))

        # 5. ensure_manpage_install adds once, stays idempotent, and updates path if moved.
        oa_text = re.sub(
            r"^[ \t]*man1\.install[^\n]*\n",
            "",
            (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        self.assertNotIn("man1.install", oa_text)
        once = check_updates.ensure_manpage_install(oa_text, "oa.1")
        self.assertIn('  def install\n    bin.install "oa"\n    man1.install "oa.1"\n  end', once)
        twice = check_updates.ensure_manpage_install(once, "oa.1")
        self.assertEqual(once, twice)

        moved = check_updates.ensure_manpage_install(once, "man/oa.1")
        self.assertEqual(moved.count("man1.install"), 1)
        self.assertIn('man1.install "man/oa.1"', moved)

        # 6. detect_release_manpage verifies SHA-256 against expected digest.
        url = "https://example.test/demo-tool-v0.4.0-x86_64-unknown-linux-gnu.tar.gz"
        good_sha = hashlib.sha256(tar_root_man).hexdigest()
        self.assertEqual(
            check_updates.detect_release_manpage(
                [url],
                "demo-tool",
                expected_digests_by_url={url: good_sha},
                downloader=lambda _: tar_root_man,
            ),
            "demo-tool.1",
        )
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            check_updates.detect_release_manpage(
                [url],
                "demo-tool",
                expected_digests_by_url={url: "0" * 64},
                downloader=lambda _: tar_root_man,
            )

    def test_write_mode_automatically_adds_man1_install_when_tarball_has_manpage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            oa_path = os.path.join(formula_dir, "oa.rb")
            readme_path = os.path.join(tmp, "README.md")

            oa_orig = re.sub(
                r"^[ \t]*man1\.install[^\n]*\n",
                "",
                (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8"),
                flags=re.MULTILINE,
            )
            self.assertNotIn("man1.install", oa_orig)
            old_ver = check_updates.extract_formula_metadata(str(REPO_ROOT / "Formula" / "oa.rb"), oa_orig).version
            new_ver = "99.0.0"
            pathlib.Path(oa_path).write_text(oa_orig, encoding="utf-8")
            pathlib.Path(readme_path).write_text(make_readme([("oa", old_ver)]), encoding="utf-8")

            mac_arm_url = f"https://github.com/alexander-src/oa/releases/download/v{new_ver}/oa-macos-arm64.tar.gz"
            mac_arm_tar = make_targz_bytes(
                {"./oa": make_macho64_header(0x0100000C), "./oa.1": b".TH OA 1\n"}
            )
            mac_arm_sha = hashlib.sha256(mac_arm_tar).hexdigest()

            release = {
                "tag_name": f"v{new_ver}",
                "html_url": f"https://github.com/alexander-src/oa/releases/tag/v{new_ver}",
                "assets": [
                    {
                        "name": "oa-macos-arm64.tar.gz",
                        "browser_download_url": mac_arm_url,
                        "digest": f"sha256:{mac_arm_sha}",
                    },
                    {
                        "name": "oa-macos-x86_64.tar.gz",
                        "browser_download_url": f"https://github.com/alexander-src/oa/releases/download/v{new_ver}/oa-macos-x86_64.tar.gz",
                        "digest": f"sha256:{'2' * 64}",
                    },
                    {
                        "name": "oa-linux-aarch64.tar.gz",
                        "browser_download_url": f"https://github.com/alexander-src/oa/releases/download/v{new_ver}/oa-linux-aarch64.tar.gz",
                        "digest": f"sha256:{'3' * 64}",
                    },
                    {
                        "name": "oa-linux-x86_64.tar.gz",
                        "browser_download_url": f"https://github.com/alexander-src/oa/releases/download/v{new_ver}/oa-linux-x86_64.tar.gz",
                        "digest": f"sha256:{'4' * 64}",
                    },
                ],
            }

            with (
                mock.patch.object(check_updates, "fetch_latest_release", return_value=release),
                mock.patch.object(check_updates, "download_bytes", return_value=mac_arm_tar),
                redirect_stdout(io.StringIO()),
            ):
                rc = check_updates.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path, "--write"]
                )
            self.assertEqual(rc, 0)
            updated_text = pathlib.Path(oa_path).read_text(encoding="utf-8")
            self.assertIn('    bin.install "oa"\n    man1.install "oa.1"\n', updated_text)
            self.assertEqual(validate_formulas.validate_tap(formula_dir, readme_path), (1, 4))

    def test_validate_rejects_duplicate_sha256_across_prebuilt_branches(self) -> None:
        oa_text = (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8")
        branches = validate_formulas.parse_platform_branches(oa_text)
        # Copy macOS arm64 sha256 onto macOS x86_64 branch.
        dup_macos = oa_text.replace(branches[1].sha256, branches[0].sha256, 1)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "oa.rb")
            pathlib.Path(path).write_text(dup_macos, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"duplicate sha256 .* shared by \(macos, arm64\) and \(macos, x86_64\)"
            ):
                validate_formulas.validate_formula(path)

        # Copy prebuilt macOS arm64 sha256 onto a source-fallback branch.
        dup_mixed = make_valid_formula(sha_mac_arm=SHA_A, sha_mac_intel=SHA_A, sha_lin_arm=SHA_A)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(dup_mixed, encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, r"duplicate sha256"):
                validate_formulas.validate_formula(path)

    def test_validate_man1_install_static_and_tarball_verification(self) -> None:
        oa_text = re.sub(
            r"^[ \t]*man1\.install[^\n]*\n",
            "",
            (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8"),
            flags=re.MULTILINE,
        )
        self.assertNotIn("man1.install", oa_text)

        # Valid man1.install passes static validation.
        for valid_line in ('    man1.install "oa.1"\n', '    man1.install "man/oa.1"\n'):
            with self.subTest(valid_line=valid_line):
                with_man = oa_text.replace(
                    '    bin.install "oa"\n',
                    f'    bin.install "oa"\n{valid_line}',
                )
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "oa.rb")
                    pathlib.Path(path).write_text(with_man, encoding="utf-8")
                    self.assertEqual(validate_formulas.validate_formula(path), 4)

        # Invalid target name, wrong section, traversal, duplicate, or malformed syntax fails.
        for bad_line, pattern in (
            ('    man1.install "other.1"\n', r"must be 'oa\.1' or 'man/oa\.1'"),
            ('    man1.install "oa.2"\n', r"must be 'oa\.1' or 'man/oa\.1'"),
            ('    man1.install "../oa.1"\n', r"must be 'oa\.1' or 'man/oa\.1'"),
            ('    man1.install "oa.1"\n    man1.install "oa.1"\n', r"duplicate man1\.install"),
            ('    man1.install Dir["*.1"]\n', r"malformed man1\.install"),
        ):
            with self.subTest(bad_line=bad_line):
                broken = oa_text.replace(
                    '    bin.install "oa"\n',
                    f'    bin.install "oa"\n{bad_line}',
                )
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "oa.rb")
                    pathlib.Path(path).write_text(broken, encoding="utf-8")
                    with self.assertRaisesRegex(AssertionError, pattern):
                        validate_formulas.validate_formula(path)

        # During --verify-sha, tarball MUST include the declared manpage.
        branch = validate_formulas.PlatformArtifact(
            os_name="linux",
            arch="x86_64",
            url="https://example.test/oa-linux-x86_64.tar.gz",
            sha256=SHA_A,
            is_source_archive=False,
            has_rust_build_dep=False,
        )
        tar_with_man = make_targz_bytes(
            {"./oa": make_elf64_header(62), "./oa.1": b".TH OA 1\n"}
        )
        validate_formulas.validate_archive_bytes(
            tar_with_man, "oa", branch, "ctx", expected_manpages=["oa.1"]
        )

        tar_missing_man = make_targz_bytes({"./oa": make_elf64_header(62)})
        with self.assertRaisesRegex(AssertionError, "does not contain declared manpage 'oa.1'"):
            validate_formulas.validate_archive_bytes(
                tar_missing_man, "oa", branch, "ctx", expected_manpages=["oa.1"]
            )

        tar_empty_man = make_targz_bytes({"./oa": make_elf64_header(62), "./oa.1": b""})
        with self.assertRaisesRegex(AssertionError, "declared manpage 'oa.1' is empty"):
            validate_formulas.validate_archive_bytes(
                tar_empty_man, "oa", branch, "ctx", expected_manpages=["oa.1"]
            )

    def test_validate_formulas_cli_fails_cleanly_on_readme_version_mismatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            pathlib.Path(os.path.join(formula_dir, "demo-tool.rb")).write_text(
                make_valid_formula(version="0.2.0"), encoding="utf-8"
            )
            readme_path = os.path.join(tmp, "README.md")
            pathlib.Path(readme_path).write_text(
                make_readme([("demo-tool", "0.1.0")]), encoding="utf-8"
            )
            err = io.StringIO()
            with redirect_stderr(err):
                rc = validate_formulas.main(
                    ["--formula-dir", formula_dir, "--readme", readme_path]
                )
            self.assertEqual(rc, 1)
            self.assertIn("version drift detected: demo-tool", err.getvalue())

    def test_rejects_man1_install_without_man1_test_assertion(self) -> None:
        oa_text = (REPO_ROOT / "Formula" / "oa.rb").read_text(encoding="utf-8")
        missing_assertion = re.sub(
            r'^[ \t]*assert_predicate\s+man1/"oa\.1",\s*:exist\?\n',
            "",
            oa_text,
            flags=re.MULTILINE,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "oa.rb")
            pathlib.Path(path).write_text(missing_assertion, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r'test do block must assert man1/"oa\.1" exists'
            ):
                validate_formulas.validate_formula(path)

        commented_assertion = oa_text.replace(
            'assert_predicate man1/"oa.1", :exist?',
            '# assert_predicate man1/"oa.1", :exist?',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "oa.rb")
            pathlib.Path(path).write_text(commented_assertion, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r'test do block must assert man1/"oa\.1" exists'
            ):
                validate_formulas.validate_formula(path)

        for alt_assertion in (
            'assert (man1/"oa.1").exist?',
            'assert File.exist?(man1/"oa.1")',
        ):
            with self.subTest(alt_assertion=alt_assertion):
                alt_text = oa_text.replace(
                    'assert_predicate man1/"oa.1", :exist?',
                    alt_assertion,
                )
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "oa.rb")
                    pathlib.Path(path).write_text(alt_text, encoding="utf-8")
                    self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_rejects_missing_or_mismatched_bin_install(self) -> None:
        base = make_valid_formula()

        for bad_install, pattern in (
            ('bin.install "other-tool"', r"does not match expected formula binary 'demo-tool'"),
            ('bin.install Dir["*"]', r"malformed bin\.install"),
            ("# no binary installed", r"must install expected binary 'demo-tool' via bin\.install"),
        ):
            with self.subTest(bad_install=bad_install):
                broken = base.replace('bin.install "demo-tool"', bad_install)
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "demo-tool.rb")
                    pathlib.Path(path).write_text(broken, encoding="utf-8")
                    with self.assertRaisesRegex(AssertionError, pattern):
                        validate_formulas.validate_formula(path)

        renamed = base.replace(
            'bin.install "demo-tool"',
            'bin.install "target/release/demo-bin" => "demo-tool"',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(renamed, encoding="utf-8")
            self.assertEqual(validate_formulas.validate_formula(path), 4)

    def test_rejects_invalid_homepage_and_empty_license(self) -> None:
        base = make_valid_formula()

        for bad_hp, pattern in (
            ('homepage "http://github.com/alexander-src/demo-tool"', r"valid https:// URL"),
            ('homepage "https://"', r"valid https:// URL"),
            ('# homepage "https://github.com/alexander-src/demo-tool"', r"missing https homepage"),
        ):
            with self.subTest(bad_hp=bad_hp):
                broken = base.replace(
                    'homepage "https://github.com/alexander-src/demo-tool"',
                    bad_hp,
                )
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "demo-tool.rb")
                    pathlib.Path(path).write_text(broken, encoding="utf-8")
                    with self.assertRaisesRegex(AssertionError, pattern):
                        validate_formulas.validate_formula(path)

        for bad_lic, pattern in (
            ('license ""', r"license must be non-empty"),
            ('license "   "', r"license must be non-empty"),
            ('# license "MIT"', r"missing license"),
        ):
            with self.subTest(bad_lic=bad_lic):
                broken = base.replace('license "MIT"', bad_lic)
                with tempfile.TemporaryDirectory() as tmp:
                    path = os.path.join(tmp, "demo-tool.rb")
                    pathlib.Path(path).write_text(broken, encoding="utf-8")
                    with self.assertRaisesRegex(AssertionError, pattern):
                        validate_formulas.validate_formula(path)

    def test_cli_verify_sha_and_smoke_native_combined_runs_both(self) -> None:
        with (
            mock.patch.object(validate_formulas, "validate_tap", return_value=(4, 16)) as m_val,
            mock.patch.object(validate_formulas, "smoke_test_native", return_value=4) as m_smoke,
            redirect_stdout(io.StringIO()),
        ):
            rc = validate_formulas.main(["--verify-sha", "--smoke-native"])
        self.assertEqual(rc, 0)
        m_val.assert_called_once_with(
            formula_dir="Formula",
            readme_path="README.md",
            verify_sha=True,
            verify_manpages=False,
            downloaded_cache={},
        )
        m_smoke.assert_called_once_with(
            formula_dir="Formula",
            verify_manpages=True,
            downloaded_cache={},
        )

        with (
            mock.patch.object(validate_formulas, "validate_tap", return_value=(4, 16)) as m_val2,
            mock.patch.object(validate_formulas, "smoke_test_native", return_value=4) as m_smoke2,
            redirect_stdout(io.StringIO()),
        ):
            rc2 = validate_formulas.main(["--smoke-native"])
        self.assertEqual(rc2, 0)
        m_val2.assert_not_called()
        m_smoke2.assert_called_once_with(
            formula_dir="Formula",
            verify_manpages=True,
            downloaded_cache={},
        )

        with (
            mock.patch.object(validate_formulas, "validate_tap", return_value=(4, 16)) as m_val3,
            mock.patch.object(validate_formulas, "smoke_test_native", return_value=4) as m_smoke3,
            redirect_stdout(io.StringIO()),
        ):
            rc3 = validate_formulas.main(
                ["--check-readme", "--verify-manpages", "--smoke-native"]
            )
        self.assertEqual(rc3, 0)
        m_val3.assert_called_once_with(
            formula_dir="Formula",
            readme_path="README.md",
            verify_sha=False,
            verify_manpages=True,
            downloaded_cache={},
        )
        m_smoke3.assert_called_once_with(
            formula_dir="Formula",
            verify_manpages=True,
            downloaded_cache={},
        )

    def test_strict_desc_audit_rules(self) -> None:
        # Exactly 80 characters, starts uppercase, no trailing period, no article, no formula name.
        desc_80 = "Compact CLI utility for deterministic release checks across four target binaries"
        self.assertEqual(len(desc_80), 80)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(make_valid_formula(desc=desc_80), encoding="utf-8")
            self.assertEqual(validate_formulas.validate_formula(path), 4)

        bad_cases = [
            ("", r"desc must be non-empty"),
            ("   ", r"desc must be non-empty"),
            (" Compact CLI tool", r"leading or trailing whitespace"),
            ("X" * 81, r"desc exceeds 80 chars"),
            ("compact test CLI tool", r"desc must start with an uppercase letter"),
            ("Compact test CLI tool.", r"desc should not end with a period"),
            ("Compact test CLI tool!", r"desc should not end with an exclamation mark"),
            ("A compact test CLI tool", r"desc should not start with an article"),
            ("An automated test CLI tool", r"desc should not start with an article"),
            ("The compact test CLI tool", r"desc should not start with an article"),
            ("Demo-tool runner for CI", r"desc should not repeat formula name 'demo-tool'"),
            ("Compact demo tool runner", r"desc should not repeat formula name 'demo-tool'"),
            ("Runner for DEMO-TOOL releases", r"desc should not repeat formula name 'demo-tool'"),
        ]
        for bad_desc, pattern in bad_cases:
            with self.subTest(bad_desc=bad_desc), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "demo-tool.rb")
                pathlib.Path(path).write_text(
                    make_valid_formula(desc=bad_desc), encoding="utf-8"
                )
                with self.assertRaisesRegex(AssertionError, pattern):
                    validate_formulas.validate_formula(path)

    def test_strict_spdx_license_and_semver_version_rules(self) -> None:
        base = make_valid_formula(version="1.2.3")
        for valid_lic in (
            "MIT",
            "Apache-2.0",
            "MIT OR Apache-2.0",
            "Apache-2.0 WITH LLVM-exception",
            "(MIT OR Apache-2.0) AND BSD-3-Clause",
        ):
            with self.subTest(valid_lic=valid_lic), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "demo-tool.rb")
                pathlib.Path(path).write_text(
                    base.replace('license "MIT"', f'license "{valid_lic}"'),
                    encoding="utf-8",
                )
                self.assertEqual(validate_formulas.validate_formula(path), 4)

        for bad_lic in (
            "mit",
            "Apache 2.0",
            "Not-A-License",
            "MIT or Apache-2.0",
            "MIT WITH Unknown-exception",
            "(MIT",
            "MIT AND",
        ):
            with self.subTest(bad_lic=bad_lic), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "demo-tool.rb")
                pathlib.Path(path).write_text(
                    base.replace('license "MIT"', f'license "{bad_lic}"'),
                    encoding="utf-8",
                )
                with self.assertRaisesRegex(AssertionError, r"invalid SPDX license"):
                    validate_formulas.validate_formula(path)

        for valid_ver in ("0.2.0", "1.2.3-rc.1", "2.0.0+build.1"):
            with self.subTest(valid_ver=valid_ver), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "demo-tool.rb")
                pathlib.Path(path).write_text(
                    make_valid_formula(version=valid_ver), encoding="utf-8"
                )
                self.assertEqual(validate_formulas.validate_formula(path), 4)

        for bad_ver in ("v0.2.0", "0.2", "01.2.3", "not-semver", ""):
            with self.subTest(bad_ver=bad_ver), tempfile.TemporaryDirectory() as tmp:
                path = os.path.join(tmp, "demo-tool.rb")
                broken = base.replace('version "1.2.3"', f'version "{bad_ver}"')
                pathlib.Path(path).write_text(broken, encoding="utf-8")
                with self.assertRaisesRegex(AssertionError, r"version must be valid SemVer"):
                    validate_formulas.validate_formula(path)

    def test_rejects_mismatched_url_tag_and_filename_versions(self) -> None:
        base = make_valid_formula(version="0.2.0")

        # Release tag in URL differs from declared version.
        bad_tag = base.replace(
            "/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
            "/releases/download/v0.1.9/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(bad_tag, encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, r"release tag 'v0\.1\.9' does not match 'v0\.2\.0'"):
                validate_formulas.validate_formula(path)

        # Release tag matches v0.2.0, but asset filename still carries stale v0.1.9.
        bad_filename_ver = base.replace(
            "/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
            "/releases/download/v0.2.0/demo-tool-v0.1.9-aarch64-apple-darwin.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(bad_filename_ver, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"embeds mismatched version 'v0\.1\.9', expected 'v0\.2\.0'"
            ):
                validate_formulas.validate_formula(path)

        # Prerelease tag in URL when formula declares final version.
        bad_prerelease_tag = base.replace(
            "/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
            "/releases/download/v0.2.0-rc.1/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz",
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(bad_prerelease_tag, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"release tag 'v0\.2\.0-rc\.1' does not match 'v0\.2\.0'"
            ):
                validate_formulas.validate_formula(path)

    def test_readme_stale_version_detection_outside_table_and_cross_formula(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            pathlib.Path(os.path.join(formula_dir, "alpha.rb")).write_text(
                make_valid_formula(name="alpha", class_name="Alpha", version="0.5.0"),
                encoding="utf-8",
            )
            pathlib.Path(os.path.join(formula_dir, "beta.rb")).write_text(
                make_valid_formula(name="beta", class_name="Beta", version="0.13.0"),
                encoding="utf-8",
            )
            readme_path = os.path.join(tmp, "README.md")

            # Clean README (including IPv4 literal that is not a SemVer) passes.
            clean_readme = make_readme([("alpha", "0.5.0"), ("beta", "0.13.0")])
            pathlib.Path(readme_path).write_text(
                clean_readme + "\nLocalhost example: 127.0.0.1.\n", encoding="utf-8"
            )
            self.assertEqual(validate_formulas.validate_tap(formula_dir, readme_path), (2, 8))

            # Stale version in prose outside table fails.
            stale_prose = clean_readme + "\nPreviously shipped v0.4.0 for testing.\n"
            pathlib.Path(readme_path).write_text(stale_prose, encoding="utf-8")
            with self.assertRaisesRegex(AssertionError, r"stale version reference.*v0\.4\.0"):
                validate_formulas.validate_tap(formula_dir, readme_path)

            # Stale version referencing another formula's current version fails.
            cross_formula_stale = clean_readme + "\nInstall beta v0.5.0 for legacy hosts.\n"
            pathlib.Path(readme_path).write_text(cross_formula_stale, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"stale version 'v0\.5\.0' for formula 'beta' \(expected '0\.13\.0'\)"
            ):
                validate_formulas.validate_tap(formula_dir, readme_path)

            # Stale version embedded in description cell of table row fails.
            stale_cell = clean_readme.replace("Demo tool", "Demo tool since v0.4.0", 1)
            pathlib.Path(readme_path).write_text(stale_cell, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"stale version 'v0\.4\.0' on 'alpha' row \(expected '0\.5\.0'\)"
            ):
                validate_formulas.validate_tap(formula_dir, readme_path)

    def test_validate_manpage_bytes_structure_placeholders_and_groff(self) -> None:
        valid = make_valid_manpage("demo-tool", "1.2.3")
        status = validate_formulas.validate_manpage_bytes(valid, "demo-tool", "ctx")
        if shutil.which("groff"):
            self.assertEqual(status, "groff-ok")
        else:
            self.assertEqual(status, "groff-unavailable")

        # Graceful fallback when groff is not installed on PATH.
        with mock.patch("shutil.which", return_value=None):
            fallback_status = validate_formulas.validate_manpage_bytes(
                valid, "demo-tool", "ctx"
            )
        self.assertEqual(fallback_status, "groff-unavailable")

        # Quoted .SH headings and leading comments pass cleanly.
        quoted = (
            b'.\\" generated manpage\n'
            b'.TH DEMO\\-TOOL 1 "" "demo\\-tool 1.0.0"\n'
            b'.SH "NAME"\n'
            b"demo\\-tool \\- quoted heading test\n"
            b'.SH "SYNOPSIS"\n'
            b".B demo\\-tool\n"
        )
        validate_formulas.validate_manpage_bytes(quoted, "demo-tool", "ctx", run_groff=False)

        bad_cases: list[tuple[bytes, str]] = [
            (b"", r"manpage is empty"),
            (b"\xff\xfe.TH DEMO 1\n", r"not valid UTF-8"),
            (b".TH DEMO 1\x00\n.SH NAME\nx\n.SH SYNOPSIS\ny\n", r"NUL byte"),
            (b".SH NAME\ndemo \\- missing TH\n.SH SYNOPSIS\ndemo\n", r"must start with a '\.TH"),
            (b".TH OTHER 1\n.SH NAME\nx\n.SH SYNOPSIS\ny\n", r"does not match expected binary"),
            (b".TH DEMO-TOOL 3\n.SH NAME\nx\n.SH SYNOPSIS\ny\n", r"section must be '1'"),
            (b'.TH DEMO-TOOL 1 "unclosed\n.SH NAME\nx\n.SH SYNOPSIS\ny\n', r"unclosed double quote"),
            (b".TH DEMO-TOOL 1\n.SH SYNOPSIS\n.B demo\n", r"missing required '\.SH NAME'"),
            (b".TH DEMO-TOOL 1\n.SH NAME\n.SH SYNOPSIS\n.B demo\n", r"'\.SH NAME' section has no body"),
            (b".TH DEMO-TOOL 1\n.SH NAME\ndemo \\- no synopsis\n", r"missing required '\.SH SYNOPSIS'"),
            (
                valid + b"Version {{VERSION}} placeholder\n",
                r"raw template placeholder '\{\{VERSION\}\}'",
            ),
            (
                valid + b"Built from @@TAG@@\n",
                r"raw template placeholder '@@TAG@@'",
            ),
            (valid + b".\n", r"lone '\.' broken roff macro"),
            (valid + b".SH\n", r"empty \.SH heading"),
        ]
        for payload, pattern in bad_cases:
            with self.subTest(pattern=pattern), self.assertRaisesRegex(AssertionError, pattern):
                validate_formulas.validate_manpage_bytes(
                    payload, "demo-tool", "ctx", run_groff=False
                )

        # Verify groff -Tutf8 -man -ww -z catches undefined macros and bad escapes.
        if shutil.which("groff"):
            bad_macro = valid + b".NO_SUCH_ROFF_MACRO arg\n"
            with self.assertRaisesRegex(AssertionError, r"groff reported roff warning/error"):
                validate_formulas.validate_manpage_bytes(bad_macro, "demo-tool", "ctx")

            bad_escape = valid + b"\\fZbad font escape\n"
            with self.assertRaisesRegex(AssertionError, r"groff reported roff warning/error"):
                validate_formulas.validate_manpage_bytes(bad_escape, "demo-tool", "ctx")

    def test_validate_archive_manpages_targz_and_zip_and_missing(self) -> None:
        valid_man = make_valid_manpage("demo-tool", "0.2.0")

        # Valid .tar.gz with single top-level wrapper dir.
        good_tar = make_targz_bytes(
            {
                "demo-tool-v0.2.0-x86_64-unknown-linux-gnu/demo-tool": make_elf64_header(62),
                "demo-tool-v0.2.0-x86_64-unknown-linux-gnu/demo-tool.1": valid_man,
            }
        )
        statuses_tar = validate_formulas.validate_archive_manpages(
            good_tar, ["demo-tool.1"], "demo-tool", "tar-ctx"
        )
        self.assertEqual(len(statuses_tar), 1)

        # Missing manpage in .tar.gz fails.
        missing_tar = make_targz_bytes(
            {"demo-tool-v0.2.0/demo-tool": make_elf64_header(62)}
        )
        with self.assertRaisesRegex(
            AssertionError, r"does not contain declared manpage 'demo-tool\.1'"
        ):
            validate_formulas.validate_archive_manpages(
                missing_tar, ["demo-tool.1"], "demo-tool", "tar-ctx"
            )

        # Valid .zip with single top-level wrapper dir.
        good_zip = make_zip_bytes(
            {
                "demo-tool-v0.2.0-x86_64-pc-windows-msvc/demo-tool.exe": b"MZ\x00" * 10,
                "demo-tool-v0.2.0-x86_64-pc-windows-msvc/demo-tool.1": valid_man,
            }
        )
        statuses_zip = validate_formulas.validate_archive_manpages(
            good_zip, ["demo-tool.1"], "demo-tool", "zip-ctx", is_zip=True
        )
        self.assertEqual(len(statuses_zip), 1)

        # Missing manpage in .zip fails.
        missing_zip = make_zip_bytes({"demo-tool-v0.2.0/demo-tool.exe": b"MZ\x00"})
        with self.assertRaisesRegex(
            AssertionError, r"zip archive does not contain declared manpage 'demo-tool\.1'"
        ):
            validate_formulas.validate_archive_manpages(
                missing_zip, ["demo-tool.1"], "demo-tool", "zip-ctx", is_zip=True
            )

        # Zip path traversal is rejected.
        evil_zip = make_zip_bytes({"../demo-tool.1": valid_man})
        with self.assertRaisesRegex(AssertionError, r"unsafe zip archive member path"):
            validate_formulas.validate_archive_manpages(
                evil_zip, ["demo-tool.1"], "demo-tool", "zip-ctx", is_zip=True
            )

    def test_verify_manpages_requires_man1_install_and_reuses_download_cache(self) -> None:
        # Formula missing man1.install is rejected under verify_manpages=True.
        no_man = make_valid_formula(version="0.2.0")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(no_man, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"def install must declare man1\.install for 'demo-tool\.1'"
            ):
                validate_formulas.validate_formula(path, verify_manpages=True)

        # test do missing --version execution is rejected even offline.
        no_ver_cmd = make_valid_formula(version="0.2.0").replace(
            'assert_match "demo-tool 0.2.0", shell_output("#{bin}/demo-tool --version")',
            'assert_match "0.2.0", "0.2.0"',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "demo-tool.rb")
            pathlib.Path(path).write_text(no_ver_cmd, encoding="utf-8")
            with self.assertRaisesRegex(
                AssertionError, r"test do block must execute 'demo-tool --version' via bin"
            ):
                validate_formulas.validate_formula(path)

        # Verify shared download_cache avoids double downloads between validate_tap and smoke_test_native.
        valid_man = make_valid_manpage("demo-tool", "0.2.0")
        mac_arm_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-apple-darwin.tar.gz"
        mac_x64_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-apple-darwin.tar.gz"
        lin_x64_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-x86_64-unknown-linux-gnu.tar.gz"
        lin_arm_url = "https://github.com/alexander-src/demo-tool/releases/download/v0.2.0/demo-tool-v0.2.0-aarch64-unknown-linux-gnu.tar.gz"
        blobs = {
            mac_arm_url: make_targz_bytes(
                {
                    "demo-tool-v0.2.0-mac-arm/demo-tool": make_macho64_header(0x0100000C),
                    "demo-tool-v0.2.0-mac-arm/demo-tool.1": valid_man,
                }
            ),
            mac_x64_url: make_targz_bytes(
                {
                    "demo-tool-v0.2.0-mac-x64/demo-tool": make_macho64_header(0x01000007),
                    "demo-tool-v0.2.0-mac-x64/demo-tool.1": valid_man,
                }
            ),
            lin_x64_url: make_targz_bytes(
                {
                    "demo-tool-v0.2.0-lin-x64/demo-tool": make_elf64_header(62),
                    "demo-tool-v0.2.0-lin-x64/demo-tool.1": valid_man,
                }
            ),
            lin_arm_url: make_targz_bytes(
                {
                    "demo-tool-v0.2.0-lin-arm/demo-tool": make_elf64_header(183),
                    "demo-tool-v0.2.0-lin-arm/demo-tool.1": valid_man,
                }
            ),
        }
        digests = {u: hashlib.sha256(b).hexdigest() for u, b in blobs.items()}
        formula_src = f'''class DemoTool < Formula
  desc "Compact synthetic CLI for manpage and cache tests"
  homepage "https://github.com/alexander-src/demo-tool"
  version "0.2.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "{mac_arm_url}"
      sha256 "{digests[mac_arm_url]}"
    else
      url "{mac_x64_url}"
      sha256 "{digests[mac_x64_url]}"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "{lin_x64_url}"
      sha256 "{digests[lin_x64_url]}"
    else
      url "{lin_arm_url}"
      sha256 "{digests[lin_arm_url]}"
    end
  end

  def install
    bin.install "demo-tool"
    man1.install "demo-tool.1"
  end

  test do
    assert_match "demo-tool 0.2.0", shell_output("#{{bin}}/demo-tool --version")
    assert_predicate man1/"demo-tool.1", :exist?
  end
end
'''
        called_urls: list[str] = []

        def fake_download(url: str) -> bytes:
            called_urls.append(url)
            return blobs[url]

        def fake_run(cmd: list[str], **kwargs: object) -> mock.Mock:
            if kwargs.get("text"):
                return mock.Mock(returncode=0, stdout="demo-tool 0.2.0\n", stderr="")
            return mock.Mock(returncode=0, stdout=b"", stderr=b"")

        with tempfile.TemporaryDirectory() as tmp:
            formula_dir = os.path.join(tmp, "Formula")
            os.makedirs(formula_dir)
            pathlib.Path(os.path.join(formula_dir, "demo-tool.rb")).write_text(
                formula_src, encoding="utf-8"
            )
            readme_path = os.path.join(tmp, "README.md")
            pathlib.Path(readme_path).write_text(
                make_readme([("demo-tool", "0.2.0")]), encoding="utf-8"
            )

            with (
                mock.patch.object(validate_formulas, "download_artifact", side_effect=fake_download),
                mock.patch.object(
                    validate_formulas, "detect_host_platform", return_value=("linux", "x86_64")
                ),
                mock.patch.object(subprocess, "run", side_effect=fake_run) as m_run,
                redirect_stdout(io.StringIO()),
            ):
                rc = validate_formulas.main(
                    [
                        "--formula-dir",
                        formula_dir,
                        "--readme",
                        readme_path,
                        "--check-readme",
                        "--verify-sha",
                        "--verify-manpages",
                        "--smoke-native",
                    ]
                )
            self.assertEqual(rc, 0)
            # Only 4 downloads total across validate_tap + smoke_test_native (zero double downloads).
            self.assertEqual(len(called_urls), 4)
            self.assertTrue(m_run.called)


if __name__ == "__main__":
    unittest.main()
