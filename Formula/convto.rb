class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.13.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.13.0/convto-v0.13.0-aarch64-apple-darwin.tar.gz"
      sha256 "4292ebd2a4dae0ed79d03ef276d85935050fa180c7110e43f1c1cccd2ce3e2d1"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.13.0/convto-v0.13.0-x86_64-apple-darwin.tar.gz"
      sha256 "7308a6ca62f0aacc17e6f20bd39040f7413848c4993bbc4e2daa2939620f111a"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.13.0/convto-v0.13.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "ced8dd3b6ab4b94b0f602754e008dd21f07e15b2ad01ca2756889867a1ba5dde"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.13.0/convto-v0.13.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "f18c014dab310bdaa8ec18d460ecb8aac902c238d6ad6cf714a9865b122f2cac"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.13.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
