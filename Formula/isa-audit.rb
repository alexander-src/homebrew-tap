class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.13.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.13.0/isa-audit-v0.13.0-aarch64-apple-darwin.tar.gz"
      sha256 "5417123a712ad7e3fc9c216f1ffcb9d6362d0ed68169464dc8b03f2b9864e602"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.13.0/isa-audit-v0.13.0-x86_64-apple-darwin.tar.gz"
      sha256 "f272c15fbdde88fd355cfb2c25c1368f501d023f817522f9b2b5f009bd89ac43"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.13.0/isa-audit-v0.13.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "7fee2228f712276ad50f96bc28a3d50b6e93b06a000cf9d7d335731f827c0ca9"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.13.0/isa-audit-v0.13.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "450411e73e08c1c205eda930adcfd0e99caa1a96d1ad8ec604ed7366d114c960"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.13.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
