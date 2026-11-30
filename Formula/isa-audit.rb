class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.8.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.8.0/isa-audit-v0.8.0-aarch64-apple-darwin.tar.gz"
      sha256 "706d9c593cb6479b5e0f06d5cdf265c979ca4164999a09b772aed62c37149493"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.8.0/isa-audit-v0.8.0-x86_64-apple-darwin.tar.gz"
      sha256 "7897d768c3ce583f9980ea203f1823655eecdba488cdae534c57c341b1739e0e"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.8.0/isa-audit-v0.8.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "1c8b06105fc2a41a4d5969384d0a58bb741e6d10ff098dca2ef5c136f5deb6b9"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.8.0/isa-audit-v0.8.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "1d985ffe5860982c7290cb1b0cd31f724ad6675d489c3b2783528327e9d87144"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.8.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
