class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.3.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.3.0/bincompat-v0.3.0-aarch64-apple-darwin.tar.gz"
      sha256 "da9f7321b22bdbea54498695ab135d6ab001b5adb5758c99b31d01ce81d79d8e"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.3.0/bincompat-v0.3.0-x86_64-apple-darwin.tar.gz"
      sha256 "f5285f76152ab4da011ab6ede20aa81d57b7a977d78dd3321eea76224719c9e2"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.3.0/bincompat-v0.3.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "061ebad32ebb02e49d0632ae58fdfc949fdd84b56a1650babacaa70762c234a7"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.3.0/bincompat-v0.3.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "c15f06ea9577d99c38c7864b1b1f5058951094585ec84085b11f9f00af4b2b47"
    end
  end

  def install
    bin.install "bincompat"
  end

  test do
    assert_match "bincompat 0.3.0", shell_output("#{bin}/bincompat --version")
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
