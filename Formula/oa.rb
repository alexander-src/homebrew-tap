class Oa < Formula
  desc "Rust guardrail that stops coding agents from faking benchmarks"
  homepage "https://github.com/alexander-src/oa"
  version "0.17.0"
  license "MIT"

  on_macos do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.17.0/oa-macos-arm64.tar.gz"
      sha256 "082e635053480481852cb0bd0516f9c372b628ede8ef6fc8bd07346088f7b94a"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.17.0/oa-macos-x86_64.tar.gz"
      sha256 "ade20c12a557a7071553c28f3568f89c212c8fbf1f9adca6846b0e4883f49fca"
    end
  end

  on_linux do
    if Hardware::CPU.arm?
      url "https://github.com/alexander-src/oa/releases/download/v0.17.0/oa-linux-aarch64.tar.gz"
      sha256 "23bc205fafd5fc3f7bd6554407d15faf2efcfd4f03bc66d7160d793d2175e519"
    else
      url "https://github.com/alexander-src/oa/releases/download/v0.17.0/oa-linux-x86_64.tar.gz"
      sha256 "4d6ff2383aa95db9aa3ecad3ac7bc0ea2ab1f8aff986ac879c5f995e8f34d4d8"
    end
  end

  def install
    bin.install "oa"
    man1.install "oa.1"
  end

  test do
    assert_match "oa 0.17.0", shell_output("#{bin}/oa --version")
    assert_predicate man1/"oa.1", :exist?
    doctor_out = shell_output("#{bin}/oa doctor --json")
    assert_match '"version": "0.17.0"', doctor_out
    assert_match '"checks":', doctor_out
  end
end
