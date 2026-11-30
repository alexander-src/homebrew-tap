class IsaAudit < Formula
  desc "Zero-dependency x86-64 ELF64 binary ISA feature auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.5.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.5.0/isa-audit-v0.5.0-aarch64-apple-darwin.tar.gz"
      sha256 "f68ee3d9ffadf6416ba00bc3e9d40a44ee3741a97da34bfb38c6b6eb021543ad"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.5.0/isa-audit-v0.5.0-x86_64-apple-darwin.tar.gz"
      sha256 "7a9cebb8f23aa2899fe3e062415b23c589195404df2cbc1c4abd7a1d0f429131"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.5.0/isa-audit-v0.5.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "d1d14ba34cc0616a5c202740db8753503bbf7a49bbd5ecc6148431770e205bf8"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.5.0/isa-audit-v0.5.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "2bdb4f6b22aa39f203f2e16199207130d3df7f3f11acf53991e503e3f1b4c088"
    end
  end

  def install
    bin.install "isa-audit"
  end

  test do
    assert_match "isa-audit 0.5.0", shell_output("#{bin}/isa-audit --version")
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
