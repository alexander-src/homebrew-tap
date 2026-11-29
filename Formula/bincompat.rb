class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.2.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.2.0/bincompat-v0.2.0-aarch64-apple-darwin.tar.gz"
      sha256 "01b8b7fe19881ef4457b5721bd2c54d38bba382f72f4cb8f2c7bf462a5b3a4d4"
    else
      url "https://github.com/alexander-src/bincompat/archive/refs/tags/v0.2.0.tar.gz"
      sha256 "e03d5f88d0b371835bf030470a66f39b5edaeacdcce68f222c4dac95ae95e517"
      depends_on "rust" => :build
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.2.0/bincompat-v0.2.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "90d840c9bf377c54be549cff80ece1e85bbaffa28e1c33c0f88b4245095b0de0"
    else
      url "https://github.com/alexander-src/bincompat/archive/refs/tags/v0.2.0.tar.gz"
      sha256 "e03d5f88d0b371835bf030470a66f39b5edaeacdcce68f222c4dac95ae95e517"
      depends_on "rust" => :build
    end
  end

  def install
    if File.exist?("Cargo.toml")
      system "cargo", "install", *std_cargo_args
    else
      bin.install "bincompat"
    end
  end

  test do
    assert_match "bincompat 0.2.0", shell_output("#{bin}/bincompat --version")
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
