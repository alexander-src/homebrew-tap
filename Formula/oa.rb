class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.18.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.18.0/oa-macos-arm64.tar.gz"
      sha256 "a6fb901c2c59cbc6fd4f1726b6dd0208864808973a536df289b8bdef2abfe6f0"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.18.0/oa-macos-x86_64.tar.gz"
      sha256 "b870c0496d0a66d2874e51922d2a2aa0c5fcdfb28c129d247079b67d10d30217"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.18.0/oa-linux-aarch64.tar.gz"
      sha256 "011db521fc38a83e356b0582a9625a5dec3e27c555dbc3ec030969aac3ce9ce6"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.18.0/oa-linux-x86_64.tar.gz"
      sha256 "ec791711ecbc496cb11f48c90a7f886480e5e5f2fe946e47d4a467e514a78734"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.18.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.18.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
