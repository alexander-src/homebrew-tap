class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.16.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.16.0/oa-macos-arm64.tar.gz"
      sha256 "53eeb43b7d4a4cd7c85cd4766f3eb4f2429d39b440f6e15e0a1ee93105a74696"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.16.0/oa-macos-x86_64.tar.gz"
      sha256 "5f98b9f73492f2f9d8e3d1db50c0ba8ff3bd74008127d1e939fee4f78ade73bd"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.16.0/oa-linux-aarch64.tar.gz"
      sha256 "d0bf2ae1e9912d8efeec04a896470b24e0899f51604714e69aa9f26a07d8cbe5"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.16.0/oa-linux-x86_64.tar.gz"
      sha256 "3c66b5e390c39ba7e14fd32617f2ecd298f3aa095fb0ef2e0839f1aa13e2a4f0"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.16.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.16.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
