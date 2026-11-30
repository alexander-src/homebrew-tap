class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.4.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.4.0/bincompat-v0.4.0-aarch64-apple-darwin.tar.gz"
      sha256 "04870aff6696155ff81d3e69f95ce225d67df9ee8fe9800d63409dc515c097c6"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.4.0/bincompat-v0.4.0-x86_64-apple-darwin.tar.gz"
      sha256 "64e048af55a75ab1166f6bd2e5dd3aa52127d5104e05ad4c1a80a4335ad1fd55"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.4.0/bincompat-v0.4.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "445bafeb2ea6886b7020d96a054417915e8ca06b842610aff6b9fcb6f9d23f2a"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.4.0/bincompat-v0.4.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "94c7bcb9fd6df33b6701fb3553c7497a598215ac0aeb1f337bd17d0856bc077c"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.4.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
