class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.10.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.10.0/isa-audit-v0.10.0-aarch64-apple-darwin.tar.gz"
      sha256 "5de717f0697b0424eed4f0afb67a03b64dc3aab357a67eddab8a210347f5ca81"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.10.0/isa-audit-v0.10.0-x86_64-apple-darwin.tar.gz"
      sha256 "54bc46a61cfe23b750ffbd6a0bb8321962e320884457b771e6fdd20dcc4d3a95"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.10.0/isa-audit-v0.10.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "e54ce283195cf7be6eda6ea28d82a5e4d1edc20ac7cc477ec42847fee75e1e47"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.10.0/isa-audit-v0.10.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "617f8bda2efcb6deba8b2ba865a9614038903efe3acad38a121ee649bc948523"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.10.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
