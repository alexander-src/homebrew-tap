# homebrew-tap

Homebrew formulas for `alexander-src` CLI tools.

```bash
brew tap alexander-src/tap
brew install alexander-src/tap/oa
```

## Formulas

| Formula | Version | Platforms | Description |
| --- | --- | --- | --- |
| `oa` | `0.17.0` | Prebuilt macOS (arm64, x86_64) and Linux (arm64, x86_64) | Rust guardrail that stops coding agents from faking benchmarks |
| `isa-audit` | `0.12.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Static x86-64/AArch64/RISC-V ELF64, Mach-O, and PE32+ ISA auditor and CI gate |
| `bincompat` | `0.10.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Static ELF64 scanner for Linux GLIBC/GLIBCXX floors and hardening |
| `convto` | `0.10.0` | macOS (arm64/x86_64), Linux (x86_64/arm64) | Zero-dependency Rust CLI file converter and size-optimizing shrinker |

## Verification

Every pull request runs `ruby -c Formula/*.rb`, `python3 scripts/tap_report.py --check-complete --check-readme --json`, and `python3 scripts/validate_formulas.py --check-readme --verify-sha --verify-manpages` to confirm Ruby syntax, Homebrew strict DSL rules (`desc`, HTTPS `homepage`, SPDX `license`, SemVer `version`), 4-platform distinct URL/SHA-256 and manpage coverage, exact `README.md` version sync, live release archive SHA-256 digests, and bundled `man(1)` roff validation via `groff`.
