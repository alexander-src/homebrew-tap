class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.11.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.11.0/convto-v0.11.0-aarch64-apple-darwin.tar.gz"
      sha256 "a8863a22d6c39d4002a14d332fb5e0f6f68b2d24b4f58f61e073fd15da7eb210"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.11.0/convto-v0.11.0-x86_64-apple-darwin.tar.gz"
      sha256 "68f6c72fef118910b28c4ab666d38762df991adada0cf40e18258953f08722aa"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.11.0/convto-v0.11.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "42406bba8c72427406781cbb946e329d1c41dadc90387e92495f8761a00d3f37"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.11.0/convto-v0.11.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "dc2ea688feaffd60399538391a57bf40b1c03415c2091588ccf741494675989c"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.11.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
