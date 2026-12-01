class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.10.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.10.0/convto-v0.10.0-aarch64-apple-darwin.tar.gz"
      sha256 "d7564a7a00333abbf28729a71499fd54146b46f8e939c709bef27e51c5bb6294"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.10.0/convto-v0.10.0-x86_64-apple-darwin.tar.gz"
      sha256 "1e2d8ad0e17b3764800cb9f2d6c81a2d5569b9f5e9aaabdd2b4f3fc6d768744c"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.10.0/convto-v0.10.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "808a6781ca222618d141d82113788af5408b809698a1e2b8c399a740b2a486a5"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.10.0/convto-v0.10.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "380ddee069fe9ea7bc8574c77656c4d00e169fcaa6dbfb08632965efe9b90d2b"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.10.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
