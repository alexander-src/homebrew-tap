class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.24.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.24.0/oa-macos-arm64.tar.gz"
      sha256 "fdc27453371bd67add6fccbc8fbf7d14fc782f034de2cd443622935957ea2dad"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.24.0/oa-macos-x86_64.tar.gz"
      sha256 "e4fbc03142f569b7fe5fb41a0613d6fe5391d4d34e0fd9c71c1b43c93f9fb188"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.24.0/oa-linux-aarch64.tar.gz"
      sha256 "61bd4d8bb9aa25f550317ed0134a4b91c4ec377fb77cd8ae4b94e10f28a20e71"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.24.0/oa-linux-x86_64.tar.gz"
      sha256 "72d9892c85c1e0a1f3dbd0980e9eb8c2d15bffd8cf4f703fe4f5d1b057ef677e"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.24.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.24.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
