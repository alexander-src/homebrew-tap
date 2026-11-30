class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.2.1"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.2.1/convto-v0.2.1-aarch64-apple-darwin.tar.gz"
      sha256 "e793c3015f2e411834152f7e79c3a134fa35fe74e2b4633f8c7c304e653aa2fa"
    else
      url "https://github.com/alexander-src/convto/archive/refs/tags/v0.2.1.tar.gz"
      sha256 "b6b0d4bc132bd13facb6397553ce46af7e700d2c62df1a2e7d660420e33b947b"
      depends_on "rust" => :build
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.2.1/convto-v0.2.1-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "7e987be00007c6d7ff94ceaa7de70c92a7d7e239932911e47aadaa22cdbd3db2"
    else
      url "https://github.com/alexander-src/convto/archive/refs/tags/v0.2.1.tar.gz"
      sha256 "b6b0d4bc132bd13facb6397553ce46af7e700d2c62df1a2e7d660420e33b947b"
      depends_on "rust" => :build
    end
  end

  def install
    if File.exist?("Cargo.toml")
      system "cargo", "install", *std_cargo_args
    else
      bin.install "convto"
    end
  end

  test do
    assert_match "convto 0.2.1", shell_output("#{bin}/convto --version")
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
