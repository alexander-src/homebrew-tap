class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.15.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.15.0/oa-macos-arm64.tar.gz"
      sha256 "33948c41aef17ec68c6a6148febf02d241ec65ab5ba07e9ded26d8c2ff7c66b0"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.15.0/oa-macos-x86_64.tar.gz"
      sha256 "b9b32b346e8ed1d2e3249bbf775aac50dfc2674c56a9df022e3125d1b621f189"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.15.0/oa-linux-aarch64.tar.gz"
      sha256 "ce30010de1e04b9e8eef74a6bfe800e997acaf7f4b7c3324af65abae2a73ca44"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.15.0/oa-linux-x86_64.tar.gz"
      sha256 "875e0a01c3014ec237928511d31a61a2abeac2b13be8adf5447282522a638ece"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.15.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.15.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
