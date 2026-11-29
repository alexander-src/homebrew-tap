class IsaAudit < Formula
  desc "Zero-dependency x86-64 ELF64 binary ISA feature auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.4.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.4.0/isa-audit-v0.4.0-aarch64-apple-darwin.tar.gz"
      sha256 "732bf40eebbef3f86583db46e307033af0dec09cbc14faad9fdb9b1fee429064"
    else
      url "https://github.com/alexander-src/isa-audit/archive/refs/tags/v0.4.0.tar.gz"
      sha256 "9a560220859cc59ba3ba514216dc077f1dabaf49362b8941dec686e674b23e3f"
      depends_on "rust" => :build
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.4.0/isa-audit-v0.4.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "d7edc841d2904c127ef14995898baae396c16caf7cca32ce921045a38cc52e1f"
    else
      url "https://github.com/alexander-src/isa-audit/archive/refs/tags/v0.4.0.tar.gz"
      sha256 "9a560220859cc59ba3ba514216dc077f1dabaf49362b8941dec686e674b23e3f"
      depends_on "rust" => :build
    end
  end

  def install
    if File.exist?("Cargo.toml")
      system "cargo", "install", *std_cargo_args
    else
      bin.install "isa-audit"
    end
  end

  test do
    assert_match "isa-audit 0.4.0", shell_output("#{bin}/isa-audit --version")
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
