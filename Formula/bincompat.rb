class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.14.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.14.0/bincompat-v0.14.0-aarch64-apple-darwin.tar.gz"
      sha256 "230d3df9ef46c4a97d5467cad1d7a7cc89bdb0803bb7f7ca366dfb2fe19b26f5"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.14.0/bincompat-v0.14.0-x86_64-apple-darwin.tar.gz"
      sha256 "cce1e73d2e3ca71eae2dd5a05804327aeaf5af0519cb22c6739fb49ac4a294d4"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.14.0/bincompat-v0.14.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "f428e19614c011e80f32a564acc0e6114041b74581fccbc97415bfb95dee744f"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.14.0/bincompat-v0.14.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "0cf221ecddfbcbe0a0ee3c0028a7f61629eaaeb6db829f28d179c198e1f5634c"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.14.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
