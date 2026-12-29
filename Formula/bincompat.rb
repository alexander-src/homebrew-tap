class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.16.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.16.0/bincompat-v0.16.0-aarch64-apple-darwin.tar.gz"
      sha256 "647e200edafe034b18ce930cd45b17c452dd797a40550b33d59a6ff5a01f978b"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.16.0/bincompat-v0.16.0-x86_64-apple-darwin.tar.gz"
      sha256 "9f6152cc2d799eaf96459ce56f4deda6981f8ca5951746c384aed7e4ccc2a72b"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.16.0/bincompat-v0.16.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "05823be7827eaad835d1f7959d8d294aed3de6bd81d98a682bfd9f7a265fa0f4"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.16.0/bincompat-v0.16.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "d2b1a7ea71468a1b1edf1ba9ac8268faad490c88258593a1b960c3d4b7c57f61"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.16.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
