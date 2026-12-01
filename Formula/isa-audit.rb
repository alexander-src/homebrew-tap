class IsaAudit < Formula
  desc "Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate"
  homepage "https://github.com/alexander-src/isa-audit"
  version "0.12.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.12.0/isa-audit-v0.12.0-aarch64-apple-darwin.tar.gz"
      sha256 "67c07d584e5a9db4a6518f713fc67bb3f207470e27bc219478d26b798ee9de1e"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.12.0/isa-audit-v0.12.0-x86_64-apple-darwin.tar.gz"
      sha256 "9f9320efe3f9ab63edb0b607df9ec2814c314f1bdf8c0db86d1157f5959ddc36"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.12.0/isa-audit-v0.12.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "f1a61650abea72b1cb74f9a831e36171bc21903673b22b0f09e5c9ebeb77329a"
    else
      url "https://github.com/alexander-src/isa-audit/releases/download/v0.12.0/isa-audit-v0.12.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "2eec5ab8c5431dcba9e6607ab14e178ceeebeae423eaf1db3c4894277d30c40f"
    end
  end

  def install
    bin.install "isa-audit"
    man1.install "isa-audit.1"
  end

  test do
    assert_match "isa-audit 0.12.0", shell_output("#{bin}/isa-audit --version")
    assert_predicate man1/"isa-audit.1", :exist?
    assert_match "avx-no-fma", shell_output("#{bin}/isa-audit --help")
  end
end
