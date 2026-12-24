class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.15.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.15.0/bincompat-v0.15.0-aarch64-apple-darwin.tar.gz"
      sha256 "74b6a1d00ce50230bdad36f3eb996d2d4925d54a693b68b906bae5293211f2bd"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.15.0/bincompat-v0.15.0-x86_64-apple-darwin.tar.gz"
      sha256 "dedd54ef71ef39e673643462acf181b29337425765326676932077a80eb6dddd"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.15.0/bincompat-v0.15.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "2118c460c69591e6defeaeb1c1906960465d11c3b3f3e9005f52f33554821327"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.15.0/bincompat-v0.15.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "1e9f898c663603738c54e96c535d4a0d89593392a06cbd3787873ab0c43e71e3"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.15.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
