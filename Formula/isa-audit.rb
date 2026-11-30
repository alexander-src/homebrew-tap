class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.9.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.9.0/isa-audit-v0.9.0-aarch64-apple-darwin.tar.gz"
      sha256 "847ee78557db814d3526ae36524ae3058d67e67619a52f790f536826de7b8e94"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.9.0/isa-audit-v0.9.0-x86_64-apple-darwin.tar.gz"
      sha256 "1c8922c60b29acfad8f508fbfacc2c017883c3bfa6fe4960c0887e24211b7b3a"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.9.0/isa-audit-v0.9.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "df0d29b9ae1dcb9b582572336ef43cfc13dfd0c8309d8596da5f29e264f82bbd"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.9.0/isa-audit-v0.9.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "82409cbf495b19356c3d9128dd29de8e3c21006fac876f51fbed735eff943b42"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.9.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
