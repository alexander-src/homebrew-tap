class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.17.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.17.0/bincompat-v0.17.0-aarch64-apple-darwin.tar.gz"
      sha256 "c691a380e9247ea5501d48d72a646fce23f1454338ac7eae6a9570f712ed2f37"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.17.0/bincompat-v0.17.0-x86_64-apple-darwin.tar.gz"
      sha256 "1d4deb02e861ebfd592d9a137583620f1c6ecd326b0e965fc1edaf3982dc96a5"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.17.0/bincompat-v0.17.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "6eeff30e28ec8d910a7a0125fdaaefa5744c90893c8d54f6c4923ece4da1e716"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.17.0/bincompat-v0.17.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "9d79105f857a31fc9cc57d7c3f22eb218e60491a6308505f82ef94606271bca3"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.17.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
