class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.15.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.15.0/convto-v0.15.0-aarch64-apple-darwin.tar.gz"
      sha256 "737bd1cc17f25f8e986a77f7b7e4b68a368ba3233244f58d538aacabac1821ab"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.15.0/convto-v0.15.0-x86_64-apple-darwin.tar.gz"
      sha256 "874769b29a917d8f123fce5026eeb9a2195b513bfdd0657cb37d0f4496a098ca"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.15.0/convto-v0.15.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "12180ae062cd4b786ede2ba436864dab6509ee9335d9b6132c52f466131bd6f4"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.15.0/convto-v0.15.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "cb2f85d37f78967154a0b939d9cc4dd95ba981b2ea1cc87dadfde5debd057ccc"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.15.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
