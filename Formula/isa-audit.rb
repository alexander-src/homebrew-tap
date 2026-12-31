class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.17.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.17.0/isa-audit-v0.17.0-aarch64-apple-darwin.tar.gz"
      sha256 "a70780ee086ce7a5f10b8032bd37654bc111db7dd091501ba1d1821a7fdf4125"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.17.0/isa-audit-v0.17.0-x86_64-apple-darwin.tar.gz"
      sha256 "0e1255600aa5fc6d6649fe3c360b8d7abd526fc0338bedb2264198e6fd999deb"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.17.0/isa-audit-v0.17.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "011983ff6b724244fbca025738c1c714fb54052b5f357587670e357b7f51f476"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.17.0/isa-audit-v0.17.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "5822a380613d66620a45937f65a544f859a8b784e8b9d3bd833b58bcb59dd705"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.17.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
