class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.7.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.7.0/bincompat-v0.7.0-aarch64-apple-darwin.tar.gz"
      sha256 "750be90d9008c2db2a3c3bfaf16ae3cabfb63d11733f8c09c8a4fac9e59dc290"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.7.0/bincompat-v0.7.0-x86_64-apple-darwin.tar.gz"
      sha256 "bae052463cf840eb4db24f04b2cde7ec3fabc7994214cfcd492263f6639acefd"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.7.0/bincompat-v0.7.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "9cdb9fd67c299c7d9f618b60b68fe149cdaa40cafedb15a67c37cfea34cce128"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.7.0/bincompat-v0.7.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "cb55006d50d562daca72f8eacf62ac729db73ef391f60f22bffdb0667eb509da"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.7.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
