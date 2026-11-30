class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.13.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.13.0/oa-macos-arm64.tar.gz"
      sha256 "1f016fcced7d363bec5584a26e2d2cddad0a38147d241504a730ad7b038c4182"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.13.0/oa-macos-x86_64.tar.gz"
      sha256 "3a95ea1b50571201228368b2781892537f6c8d150b8e7abefb6ae79a0cf0874e"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.13.0/oa-linux-aarch64.tar.gz"
      sha256 "c2bf70b7e8a084c831b35a1cce8d7b8da7993ae0b7fb2504d472b308de0812eb"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.13.0/oa-linux-x86_64.tar.gz"
      sha256 "f152aec71dd25fe67be47908df70882c79d0b76e69f918f834be60b35d9fad1b"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.13.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.13.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
