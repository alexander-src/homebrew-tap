class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.16.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.16.0/isa-audit-v0.16.0-aarch64-apple-darwin.tar.gz"
      sha256 "b0506271d1147012c2784335f0ea160a824c22a3cbbb2d2b958cd49d18e6df6b"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.16.0/isa-audit-v0.16.0-x86_64-apple-darwin.tar.gz"
      sha256 "a5600f8f67fb7e320498302eff871d5f1e09c7b386e7c886e146a484037fe7f4"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.16.0/isa-audit-v0.16.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "822ec42a86f7a8a683c6ec9706567cacbb06283dc0cdac9acd47c1fb754c6c91"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.16.0/isa-audit-v0.16.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "e926f1e9d1fbec093901c32c1153ca2e0621908c7893ddee5f7caa236274eb44"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.16.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
