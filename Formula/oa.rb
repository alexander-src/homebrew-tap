class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.11.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.11.0/oa-macos-arm64.tar.gz"
      sha256 "e1ed7627f5e98990e6d482dabf8148d256d8d4bad4df8fdd2156d1ee91cde111"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.11.0/oa-macos-x86_64.tar.gz"
      sha256 "a58ed1495152248a652404e4acc53e48990af9eb3e30ea613d7fcbe0d2ee456f"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.11.0/oa-linux-aarch64.tar.gz"
      sha256 "074b36d265203873396192d6c3cf883dfe23d5a6a33bd581248e0e175b07c5e8"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.11.0/oa-linux-x86_64.tar.gz"
      sha256 "1567e2320c4ce414c7d7d0bbfeaafe0d17b9dac97ad7b8da052f4361118bc38f"
    end
  end

  def install
    bin.install "oa"
  end

  test do
    assert_match "oa 0.11.0", shell_output("#{bin}/oa --version")
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.11.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
