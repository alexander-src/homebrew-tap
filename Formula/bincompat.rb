class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.9.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.9.0/bincompat-v0.9.0-aarch64-apple-darwin.tar.gz"
      sha256 "85a02c66dda83daa09ee28226bd0f8ce45356b269222c17da8cd45fc88924081"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.9.0/bincompat-v0.9.0-x86_64-apple-darwin.tar.gz"
      sha256 "29f1a3295e21eab462a1b4aaa8985dcc9087cfc4c9bf0a0bbb82a32b526ccee9"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.9.0/bincompat-v0.9.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "5f04eb8eeb9b8ca86089483d653db9437e886e5ee461426d66ff379728e54598"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.9.0/bincompat-v0.9.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "51ebec34ed914ad71543bf0a12970adb86c0c83504083658c752eb07dc6ee17e"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.9.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
