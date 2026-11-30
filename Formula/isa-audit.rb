class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.11.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.11.0/isa-audit-v0.11.0-aarch64-apple-darwin.tar.gz"
      sha256 "5aa38598d44824e57468834c77ccd6fa6daf92267cec6628cdc1d9a41a9fe626"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.11.0/isa-audit-v0.11.0-x86_64-apple-darwin.tar.gz"
      sha256 "d4e4fbf91a7c739068acbda09f288f7a449aa9031587f6e141a64bb936312f52"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.11.0/isa-audit-v0.11.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "5ddf86ea249b758808f78794be20766ef4f5dc9680aa1ff898db835add7c2d21"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.11.0/isa-audit-v0.11.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "131e080c1aa72aee6eed9a9e679d132d0e306b31e1384139e026ae649d750856"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.11.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
