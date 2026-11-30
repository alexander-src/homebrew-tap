class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.7.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.7.0/convto-v0.7.0-aarch64-apple-darwin.tar.gz"
      sha256 "c43d0666ec22c5007a08b0d785f96f281c3c3142fcb3a42332c6f350dd3c3850"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.7.0/convto-v0.7.0-x86_64-apple-darwin.tar.gz"
      sha256 "be17c48a83c868807b2a10f46a469dbff23ce7993a1204448dfdd9692d3c0c27"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.7.0/convto-v0.7.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "ea867708f4ba5bdd3a4bfad920d77d852d595f56f6eeb53078776a93d3637453"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.7.0/convto-v0.7.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "15fc2eaea0b244c3f5d96d99e83bad83349817f9ac080306c4bb3335f7bbe2b2"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.7.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
