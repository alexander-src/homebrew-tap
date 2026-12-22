class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.21.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.21.0/oa-macos-arm64.tar.gz"
      sha256 "515525077fc7a2a16289d9505ce45b9e0a4ae82dd2c93ecf429a6fd6fd496bae"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.21.0/oa-macos-x86_64.tar.gz"
      sha256 "90721b2968839637e556423bc06c845080221566e4b1664a2acd6f45fd61f7b5"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.21.0/oa-linux-aarch64.tar.gz"
      sha256 "a483b0416e8b4e5d5cc90d3b140656bbf373aaef11b11699a1b5c71b3300f307"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.21.0/oa-linux-x86_64.tar.gz"
      sha256 "1af52f8d2a30411caeec1e7841dcb5e1e4bf58ce054a80ba1cf26a6433c67e8e"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.21.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.21.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
