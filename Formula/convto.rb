class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.16.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.16.0/convto-v0.16.0-aarch64-apple-darwin.tar.gz"
      sha256 "09fcce75e86e76bb718498af17b0b946b9aa7d98f83500b3d22ada400f216202"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.16.0/convto-v0.16.0-x86_64-apple-darwin.tar.gz"
      sha256 "0887b7a47b5c98d238c1a80db5a94a771859d226687b60ec0eff3347e0a49054"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.16.0/convto-v0.16.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "c8ab32fa098f8801bdc6b3d949352428a22e98cd7447d04cab543333accf8ee0"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.16.0/convto-v0.16.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "edb0fe6339ae1e42d04fa2a5100a2e4acaf98a5c84ad22ab078fcd137b28aafc"
    end
  end

  def install
    bin.install "convto"
    man1.install "convto.1"
  end

  test do
    assert_match "convto 0.16.0", shell_output("#{bin}/convto --version")
    assert_predicate man1/"convto.1", :exist?
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
