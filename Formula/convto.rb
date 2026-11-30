class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.9.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.9.0/convto-v0.9.0-aarch64-apple-darwin.tar.gz"
      sha256 "969e3ba9ce9b4293b0cb37f5ebaa0a5973c030512d89bc94cbba4fcbf3aeb935"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.9.0/convto-v0.9.0-x86_64-apple-darwin.tar.gz"
      sha256 "77a51d5fce1ac16a924537d2abff3e5356e7b419a0a8f849ec99ca86a24a55f3"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.9.0/convto-v0.9.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "1d3f8bd4f7c44054ee33cc056f9a295db741a64a92f92d4e13dd793a9c9dc525"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.9.0/convto-v0.9.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "946dee2ec3c496e1415f04b5815eca69e50362976be9f2af7c7510f4027d480e"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.9.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
