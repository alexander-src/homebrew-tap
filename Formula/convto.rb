class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.12.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.12.0/convto-v0.12.0-aarch64-apple-darwin.tar.gz"
      sha256 "0b9ee0316031c6d0ac200db8bdc42309d93fd28dc0a486d8006cbe37410dafd4"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.12.0/convto-v0.12.0-x86_64-apple-darwin.tar.gz"
      sha256 "d3de4361ccf153f0da265cd9b54adc22d3f9ad455e877d185d14e99e7573ca6a"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.12.0/convto-v0.12.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "5c446ddbb782dc35226426dd98cc7a995547e939262d1f0f00b59471a180524d"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.12.0/convto-v0.12.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "1e0cb66b907cadecf4ddad6e4fe6aa91b79dda21c28387999b0d0b7759f0000b"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.12.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
