# homebrew-tap

Homebrew formulas for `alexander-src` CLI tools.

```bash
brew tap alexander-src/tap
brew install alexander-src/tap/oa
```

## Formulas

| Formula | Version | Platforms | Description |
| --- | --- | --- | --- |
| `oa` | `0.12.0` | Prebuilt macOS (arm64, x86_64) and Linux (arm64, x86_64) | Rust guardrail that stops coding agents from faking benchmarks |
| `isa-audit` | `0.7.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Static x86-64/AArch64 ELF64, Mach-O/Fat, and PE32+ ISA auditor and CI gate |
| `bincompat` | `0.4.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Static ELF64 scanner for Linux GLIBC/GLIBCXX floors and hardening |
| `convto` | `0.5.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Zero-dependency Rust CLI file converter and size-optimizing shrinker |

## Verification

Every pull request runs `ruby -c Formula/*.rb`, `python3 scripts/tap_report.py --check-complete --json`, and `python3 scripts/validate_formulas.py --verify-sha` to confirm Ruby syntax, 4-platform prebuilt and manpage coverage, Homebrew class/description constraints, version/URL consistency, and exact SHA-256 digests against live release archives.
