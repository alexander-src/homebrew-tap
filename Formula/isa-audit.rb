class IsaAudit < Formula
  desc "Static x86-64/AArch64 ELF64, Mach-O/Fat, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.7.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.7.0/isa-audit-v0.7.0-aarch64-apple-darwin.tar.gz"
      sha256 "21fc87982e02e92873ffbd20dd6dffe46ea27e1dc4978b5c201e3a49ffc34ee3"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.7.0/isa-audit-v0.7.0-x86_64-apple-darwin.tar.gz"
      sha256 "6a672b1f3082737ac6c92840440caa368c12868838da592415870d1b6e05420c"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.7.0/isa-audit-v0.7.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "374ab2ca6e1dab1a61ab54ca713a7d820c186e3660aac06edae1eec1817a8ceb"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.7.0/isa-audit-v0.7.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "f4cbfdbf8a96e83f623c7c3d0a6e87aed518f610b415baed01d03bd0cd9f923a"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.7.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
