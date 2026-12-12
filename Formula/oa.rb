class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.19.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.19.0/oa-macos-arm64.tar.gz"
      sha256 "e916b908971dfa9947dc22ec7c233a831d0b3a9c3acb25f8a3326dbc0e1c4c4e"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.19.0/oa-macos-x86_64.tar.gz"
      sha256 "3d617beddc482ac05239b9486e2b223d65074ac543d91455c48f0c30ec36dc24"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.19.0/oa-linux-aarch64.tar.gz"
      sha256 "05f87b1fb0b38f2f62f95d7a1fc79f5f0a7f54279b2e526062075f94341dfaac"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.19.0/oa-linux-x86_64.tar.gz"
      sha256 "52b497079da10e99e2d13f850867f9479afde865b7bf0fc30f0968617c1bcac2"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.19.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.19.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
