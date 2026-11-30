class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.4.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.4.0/convto-v0.4.0-aarch64-apple-darwin.tar.gz"
      sha256 "240b576cbd21d0ceb7c6dac48f953aeb7432247b4a24d802ef98326ad7136f28"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.4.0/convto-v0.4.0-x86_64-apple-darwin.tar.gz"
      sha256 "20fd04f28ad1607072f18d8ee3e44ebcf4a248e02294074fa5cb4cf0cbd1a8e1"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.4.0/convto-v0.4.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "c4b1a2788b874dfe5906db468fb2d63064fc6598526fe7f634a729a5f1d68cd2"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.4.0/convto-v0.4.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "9f7d4f38264f0ec47858086b6f483de3482a1743e015d4c125282e32cf4eaeef"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.4.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
