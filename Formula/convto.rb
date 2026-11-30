class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.6.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.6.0/convto-v0.6.0-aarch64-apple-darwin.tar.gz"
      sha256 "cb1ba852299593be050ea6fc5f038c85728d1ad34c9b8541521956e86243d7d6"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.6.0/convto-v0.6.0-x86_64-apple-darwin.tar.gz"
      sha256 "945ab3406b690c6714db23ed5319c8e312364fd63331bb402b73dd2ef4375281"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.6.0/convto-v0.6.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "a7a45d2e62f705638c0c991b5097f9fe806ecef1ef8bb7284f2af65b0cef94b4"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.6.0/convto-v0.6.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "eb2aa2d3c80a50a624949882b9ed5fa62fd96584106691a46c33eca7bb5e4733"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.6.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
