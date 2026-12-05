class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.11.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.11.0/bincompat-v0.11.0-aarch64-apple-darwin.tar.gz"
      sha256 "e82bd4af330c8df6da3ca953c4f03e6a147d8b033001781d1b46b62777e6309c"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.11.0/bincompat-v0.11.0-x86_64-apple-darwin.tar.gz"
      sha256 "34cf90dc39c6f1a31309a95fbf38a0adac69a5d618f4b770e3b0ea8e0c733bf4"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.11.0/bincompat-v0.11.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "bb914246a0e9f76f82b95643110d92add965347a5e800bcbc8ea7c0e0a1ed557"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.11.0/bincompat-v0.11.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "ec14005bc25c8ec209d68582580ee9bfc6de4e8bb958c5b0907b0350c7f749ca"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.11.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
