class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.14.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.14.0/isa-audit-v0.14.0-aarch64-apple-darwin.tar.gz"
      sha256 "6357b67736594545b837d0a9dbe69ce3df17b6724da1249471d1b3ef925d55e5"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.14.0/isa-audit-v0.14.0-x86_64-apple-darwin.tar.gz"
      sha256 "c36e92448a686173194a1843db932f7bdf51cf2a1748aa8f315e6c36926e6938"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.14.0/isa-audit-v0.14.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "e0ecabd9c92c54209745aebe7e97be69a9847bbe3518a910ce1f555f93c7038a"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.14.0/isa-audit-v0.14.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "ebe1f1c3fc01d2d38741105e4fbe50862164907acf7aa8a019550ef99c958ff2"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.14.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
