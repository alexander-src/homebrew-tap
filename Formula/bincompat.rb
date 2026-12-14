class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.12.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.12.0/bincompat-v0.12.0-aarch64-apple-darwin.tar.gz"
      sha256 "36ce00de812dd297c48c1ec17e70ea7acb146ff2fc5fcf05098eeef1e32d559f"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.12.0/bincompat-v0.12.0-x86_64-apple-darwin.tar.gz"
      sha256 "a4a56514a3ab047ea1aa78a0c017ebf23f5b1efae18dc64ecdd8f00f8d6f19df"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.12.0/bincompat-v0.12.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "fc37b66177d02060c3309b1cf0a11c206b1bc371712cd3b96c938a2a3ba3e3cd"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.12.0/bincompat-v0.12.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "642d4f9dc282c8d5a0efbf18f0bcc53c57fe6f2a814394e692963367e99855d5"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.12.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
