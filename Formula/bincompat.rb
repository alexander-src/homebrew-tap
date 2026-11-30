class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.5.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.5.0/bincompat-v0.5.0-aarch64-apple-darwin.tar.gz"
      sha256 "94c59944b6cf1146c2157054b092d10b1ed0cfb6cbecb63c243de4c3845d92f7"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.5.0/bincompat-v0.5.0-x86_64-apple-darwin.tar.gz"
      sha256 "486041ad067793881317bde2d161633a946dd093957382b52e2f36ae4eaf29f3"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.5.0/bincompat-v0.5.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "211fc8ea6fc830f50c4a5c9a1696c20ad141600094ab3c0afb3e0fa837419a63"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.5.0/bincompat-v0.5.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "fe278110843e91d05088e0b1d6fc841af12eb96143b2f4b50c2f330128a78047"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.5.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
