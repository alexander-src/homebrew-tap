class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.8.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.8.0/bincompat-v0.8.0-aarch64-apple-darwin.tar.gz"
      sha256 "7b8baa8e2bb9229d19b687bb9b4606bbea16f64b6577b0a207f0d4728bf261f6"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.8.0/bincompat-v0.8.0-x86_64-apple-darwin.tar.gz"
      sha256 "cb369389566928249b1082f8d9afe0bd211938831025539d665d422b782e82c2"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.8.0/bincompat-v0.8.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "3fea3329ebc9be61ffb0b6060eece0dc27a4b8851fcbc6c65a22b2194f04a450"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.8.0/bincompat-v0.8.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "7f1e5d5d13412c5d0534fd960a1cbf29771198188672713cc36cfa89d4614789"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.8.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
