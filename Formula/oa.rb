class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.10.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.10.0/oa-macos-arm64.tar.gz"
      sha256 "c8fbf2b554bb8214e16183e725df60de3f0fd8aa95bea41e94addb330d1563a0"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.10.0/oa-macos-x86_64.tar.gz"
      sha256 "3315af68eb924a746ec5fd611c5524d8296cd2c252d1d03e7183df365cd0ec85"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.10.0/oa-linux-aarch64.tar.gz"
      sha256 "2c3df58bf2e2ed3f58eb269f382caf07b35becc02b282de0e64899e6ce903288"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.10.0/oa-linux-x86_64.tar.gz"
      sha256 "94fef0795189851e218372ee85813b9fca2bca8b6a3f87e5edb2edd7477c5569"
    end
  end

  def install
    bin.install "oa"
  end

  test do
    assert_match "oa 0.10.0", shell_output("#{bin}/oa --version")
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.10.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
