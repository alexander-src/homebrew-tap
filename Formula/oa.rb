class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.12.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.12.0/oa-macos-arm64.tar.gz"
      sha256 "181957a20ca3d6aac096904d613b3be48cf0261cd130fc8fd3b0aff6c07d0981"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.12.0/oa-macos-x86_64.tar.gz"
      sha256 "1f19728cf0d9be6cc0f1dbd0ad19fb0bca39253e2f25ed9424e51a0a875b84fc"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.12.0/oa-linux-aarch64.tar.gz"
      sha256 "7968e351ede87a48145850f5dbbaad06b2314c121e146f38ce8845ac6b79ba6f"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.12.0/oa-linux-x86_64.tar.gz"
      sha256 "4dea8c33d7a6e02921f8937ea8c3a30b0f4e17460c13ebea9cc2bb2311522b36"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.12.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.12.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
