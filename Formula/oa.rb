class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.23.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.23.0/oa-macos-arm64.tar.gz"
      sha256 "30ff39ac9c04ba1395e17b622783750bdf198b3452710ec28f1cc8a7cf9452a7"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.23.0/oa-macos-x86_64.tar.gz"
      sha256 "7ace0581c449af7994a433c5b3a5b1dfad1038196fa77bfbc64aace56863ea39"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.23.0/oa-linux-aarch64.tar.gz"
      sha256 "b1bca4b66cd7f3bc798f3f70cbbd3dc8bec3206d855ef1334d244b02cdf91082"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.23.0/oa-linux-x86_64.tar.gz"
      sha256 "26fc6e7dd35a131a47da5f0a1f7a705d1ddbd78452c757cd22e1075b4eaaa729"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.23.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.23.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
