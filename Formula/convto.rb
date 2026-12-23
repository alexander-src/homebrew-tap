class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.14.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.14.0/convto-v0.14.0-aarch64-apple-darwin.tar.gz"
      sha256 "2700c9adf46aa7b4be39dc0e3059cb33a4fd5d8df267e2c70afaee7f799fca2b"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.14.0/convto-v0.14.0-x86_64-apple-darwin.tar.gz"
      sha256 "6655046fb30e67cf604809d6ea0576c81b09baae4c1456b995dbba6cdb300221"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.14.0/convto-v0.14.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "d28c9cc997c689cc97b2db9b1ad390572e4fa32f035a50e9d6b9ea9e006e3d6c"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.14.0/convto-v0.14.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "829f940ca7bdd1fc69e7e83a383930543570326b9670402dcbb0f21cad9d9fe1"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.14.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
