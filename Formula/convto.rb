class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.8.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.8.0/convto-v0.8.0-aarch64-apple-darwin.tar.gz"
      sha256 "22153efc2852522286e7ec31eed9b786dc7ae6020380e49c5b2fef0612e192bc"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.8.0/convto-v0.8.0-x86_64-apple-darwin.tar.gz"
      sha256 "d1b28ac0358299e6131c89a7caf453ae3cc36053f5ffec955c2724888d563b45"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.8.0/convto-v0.8.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "ab762ba2fc666638a098cc68ffe9b4172b2d79a3c0a4e80b99953417ec91429b"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.8.0/convto-v0.8.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "a24d3f908779a239fa216b3535e8cd1cdfe3b75d2522ba117a408499fee331b1"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.8.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
