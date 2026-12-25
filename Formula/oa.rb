class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.22.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.22.0/oa-macos-arm64.tar.gz"
      sha256 "5bda2372e03cc21ca0041297451c38304fc8173a07aa601e5dc45abbedabe5a8"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.22.0/oa-macos-x86_64.tar.gz"
      sha256 "610359f6c5eb0fb99d361c39932f9dd76500b8e1208a2d27c9b6a823e1669158"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.22.0/oa-linux-aarch64.tar.gz"
      sha256 "6c9892c9cffe2e8ba3fab98b7bb4d22d63eb3aa1541e7e4144a28f9d8a902c74"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.22.0/oa-linux-x86_64.tar.gz"
      sha256 "9426468cd22a32fde6f0f27f912310890b087c610853c9d12574a06fa1670a30"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.22.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.22.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
