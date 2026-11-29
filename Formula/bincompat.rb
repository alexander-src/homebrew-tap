class Bincompat < Formula
  desc "Static ELF64 scanner in safe Rust for Linux GLIBC/GLIBCXX floors and ABI hardening"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.2.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.2.0/bincompat-v0.2.0-aarch64-apple-darwin.tar.gz"
      sha256 "01b8b7fe19881ef4457b5721bd2c54d38bba382f72f4cb8f2c7bf462a5b3a4d4"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.2.0/bincompat-v0.2.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "90d840c9bf377c54be549cff80ece1e85bbaffa28e1c33c0f88b4245095b0de0"
    end
  end

  def install
    bin.install "bincompat"
  end

  test do
    assert_match "bincompat 0.2.0", shell_output("#{bin}/bincompat --version")
  end
end
