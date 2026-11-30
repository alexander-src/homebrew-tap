class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.10.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.10.0/bincompat-v0.10.0-aarch64-apple-darwin.tar.gz"
      sha256 "dd7c026bede0d64b6cf188a9a2f6fe09ca9d3e9293a9592dd8a9c4fd454fe722"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.10.0/bincompat-v0.10.0-x86_64-apple-darwin.tar.gz"
      sha256 "137b9ad173ac9c0d8a45b04c0c9736ea9d606e678d5d3923f63d011de9b75552"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.10.0/bincompat-v0.10.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "57201154ffd67e161c272c9589cfdb27ea4c6480c9c148dd072f4a289451a1a3"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.10.0/bincompat-v0.10.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "b4dbc58d1f5f87202fd1a312e03c529580ca457b4cec77e9654a3cca088944b5"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.10.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
