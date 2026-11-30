class Bincompat < Formula
  desc "Zero-dependency safe Rust ELF64 Linux binary portability and hardening CI gate"
  homepage "https://github.com/alexander-src/bincompat"
  version "0.6.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.6.0/bincompat-v0.6.0-aarch64-apple-darwin.tar.gz"
      sha256 "386c9bd512d1d331a3f591a37cdbfca13b8ef3ddf15c88cf84f4fc3ca174c477"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.6.0/bincompat-v0.6.0-x86_64-apple-darwin.tar.gz"
      sha256 "fd0bafd2396164230513d28cb76d955caa8b9fb0910fd30558ffce7fca929f90"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/bincompat/releases/download/v0.6.0/bincompat-v0.6.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "d2782cde5a7773c97c9536220da876140d2b4420bec630339c54de8109b86218"
    else
      url "https://github.com/alexander-src/bincompat/releases/download/v0.6.0/bincompat-v0.6.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "9fb60f149136162a6ca003272c6c4add30ccd36c32f1b5d853e02434b7db0e3d"
    end
  end

  def install
    bin.install "bincompat"
    man1.install "bincompat.1"
  end

  test do
    assert_match "bincompat 0.6.0", shell_output("#{bin}/bincompat --version")
    assert_predicate man1/"bincompat.1", :exist?
    assert_match "rhel-8", shell_output("#{bin}/bincompat targets --format json")
  end
end
