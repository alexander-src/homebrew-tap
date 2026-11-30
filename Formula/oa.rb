class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.14.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.14.0/oa-macos-arm64.tar.gz"
      sha256 "a2e53b5d46392e82802eea467fa62c965a9963ff65d92631624b30ebcbed6c3d"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.14.0/oa-macos-x86_64.tar.gz"
      sha256 "28bf2d936e215d3438e8b79e8244178691238a55f524f7fe72f2053384845e53"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.14.0/oa-linux-aarch64.tar.gz"
      sha256 "de0a2752017a803bbddd15816cffce148cc37e3f88282edb5362bc80a88426ea"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.14.0/oa-linux-x86_64.tar.gz"
      sha256 "66959ba2229f315c790f768e85a1f0322feccd4038af1f66b03fa001c3204ea0"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.14.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.14.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
