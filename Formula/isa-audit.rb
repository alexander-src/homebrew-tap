class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.15.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.15.0/isa-audit-v0.15.0-aarch64-apple-darwin.tar.gz"
      sha256 "58bfc645129ada3905d29adffddc6cec39e1284b2d07cc7549599e22b4c2e8d2"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.15.0/isa-audit-v0.15.0-x86_64-apple-darwin.tar.gz"
      sha256 "6ae4a8810d73fe89879451f842ca9e2c4f5b134e54c0244bf9f914b2f12b205d"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.15.0/isa-audit-v0.15.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "3b7c7047969d42cdd41e1aaad9fc61207e03196f531d67549b1be11372082f7d"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.15.0/isa-audit-v0.15.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "387619889ec65e2c5bb9adad088f1f66a5b409d9e2deefa803703559a4071e48"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.15.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
