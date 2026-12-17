class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.20.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.20.0/oa-macos-arm64.tar.gz"
      sha256 "92df2633804790b50869f139c4b25651d395066313ef4ce5a49e4900dfdc5fb4"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.20.0/oa-macos-x86_64.tar.gz"
      sha256 "5af7c4832a367bae840205142e1d7bb7f55c9404ca34f02575959fdf5ac009b0"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.20.0/oa-linux-aarch64.tar.gz"
      sha256 "214335c63901ea204a96b727170a2739be5d98282d98201390c4376afe395d63"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.20.0/oa-linux-x86_64.tar.gz"
      sha256 "2205e00e0986a7a4543e805ca67a7fed6a8aaa4e99aca1b015e0365df5887813"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.20.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.20.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
