class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.5.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.5.0/convto-v0.5.0-aarch64-apple-darwin.tar.gz"
      sha256 "df7ad361e1e3350d8d4e271df2be612ee654c52ffa2e1d445e830a9fca843303"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.5.0/convto-v0.5.0-x86_64-apple-darwin.tar.gz"
      sha256 "bdf284a63e31a93bf95da5c932c283735c394098c7d7c7b84f989cae0996f332"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.5.0/convto-v0.5.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "0f841708030b0fc5f022d083663635655ff90d1a56642e0151e157b1d2c67929"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.5.0/convto-v0.5.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "bb69064dc064a3e2aa0f9f5a95dd43e65cdee43cdc6ed705c068314aa763efc1"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.5.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
