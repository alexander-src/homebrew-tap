# homebrew-tap

Homebrew formulas for `alexander-src` CLI tools.

```bash
brew tap alexander-src/tap
brew install alexander-src/tap/oa
```

## Formulas

| Formula | Version | Platforms | Description |
| --- | --- | --- | --- |
| `oa` | `0.10.0` | Prebuilt macOS (arm64, x86_64) and Linux (arm64, x86_64) | Rust guardrail that stops coding agents from faking benchmarks |
| `isa-audit` | `0.4.0` | Prebuilt macOS arm64 + Linux x86_64; Cargo source fallback on Intel macOS + Linux arm64 | Static x86-64 ELF64 binary ISA feature auditor and CI gate |
| `bincompat` | `0.2.0` | Prebuilt macOS arm64 + Linux x86_64; Cargo source fallback on Intel macOS + Linux arm64 | Static ELF64 scanner for Linux GLIBC/GLIBCXX floors and hardening |
| `convto` | `0.2.1` | Prebuilt macOS arm64 + Linux x86_64; Cargo source fallback on Intel macOS + Linux arm64 | Zero-dependency Rust CLI file converter and size-optimizing shrinker |

## Verification

Every pull request runs `ruby -c Formula/*.rb` and `python3 scripts/validate_formulas.py --verify-sha` to confirm Ruby syntax, Homebrew class/description constraints, version/URL consistency, and exact SHA-256 digests against live release archives.
