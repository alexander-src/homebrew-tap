class IsaAudit < Formula
  desc "Zero-dependency x86-64 ELF64 binary ISA feature auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.6.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.6.0/isa-audit-v0.6.0-aarch64-apple-darwin.tar.gz"
      sha256 "36fa08990fcf7c9c87584879aa970cfccc5dbbddc25b77fb27190dd479d89305"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.6.0/isa-audit-v0.6.0-x86_64-apple-darwin.tar.gz"
      sha256 "b0fd5ec2ebac0f7e037620e8e8c769359cae2da6776c0be9b1c1bf55943d6915"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.6.0/isa-audit-v0.6.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "013f89b0b7e082c9e86f9fc9ec6c3b015fee3974f6730c936cb0b8c8c093944b"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.6.0/isa-audit-v0.6.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "305e04bd704f2c882e9f57a6071ca02745dc543b6884dbfdd56b321a505d9645"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.6.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
