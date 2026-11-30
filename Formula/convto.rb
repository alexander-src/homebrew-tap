class Convto < Formula
  desc "Zero-dependency Rust CLI file converter and size-optimizing shrinker"
  homepage "https://github.com/alexander-src/convto"
  version "0.3.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/convto/releases/download/v0.3.0/convto-v0.3.0-aarch64-apple-darwin.tar.gz"
      sha256 "9a92715440663d60d61b601cdaf606a68106ae53ed3c9fe15a1105be1bbdac81"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.3.0/convto-v0.3.0-x86_64-apple-darwin.tar.gz"
      sha256 "be28e94b8ccadd6ac2a8e3ad4f6fe32498133f5abcf29ae5d94702471d07c5a2"
    end
  end

  on_linux do
    if Hardware::CPU.intel?
      url "https://github.com/alexander-src/convto/releases/download/v0.3.0/convto-v0.3.0-x86_64-unknown-linux-gnu.tar.gz"
      sha256 "3de46ef01113f52d33ff74dcc1ba90bbc3943a0533ea0b743752e197b0afb77e"
    else
      url "https://github.com/alexander-src/convto/releases/download/v0.3.0/convto-v0.3.0-aarch64-unknown-linux-gnu.tar.gz"
      sha256 "eff8c49707a0283c8cb3a31488231f63cc79b64726a47acc5ae0b7fbe77565c2"
    end
  end

  def install
    bin.install "convto"
  end

  test do
    assert_match "convto 0.3.0", shell_output("#{bin}/convto --version")
    (testpath/"sample.json").write('{"tool":"convto"}')
    system bin/"convto", "yaml", testpath/"sample.json"
    assert_match "tool: convto", (testpath/"sample.yaml").read
  end
end
