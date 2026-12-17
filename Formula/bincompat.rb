class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.13.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.13.0/bincompat-v0.13.0-aarch64-apple-darwin.tar.gz"
      sha256 "ceab3d91480921159b45f198a9542d9d28940613572e55926667111460e12d80"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.13.0/bincompat-v0.13.0-x86_64-apple-darwin.tar.gz"
      sha256 "43c26c2482d0bb8584768572a3030c9720dd84eb2cf94bfa263ffeaa9a56789d"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.13.0/bincompat-v0.13.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "5b92a1a0a79790eec11a77433d69544245a5a84b058bbdb03b718befaf0ba3c5"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.13.0/bincompat-v0.13.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "986dd4525489ecdf9ff6fd71ecc9df77b32ebd355d36aade30762c1ecc3f724a"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.13.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
