#!/usr/bin/env python3
"""Check GitHub Releases for Homebrew formula drift and render safe formula bumps."""
from __future__ import annotations

import argparse
import dataclasses
import difflib
import glob
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SHA256SUM_LINE_RE = re.compile(r"^([0-9a-fA-F]{64})\s+\*?(.+)$")
_VERSION_LINE_RE = re.compile(r'^([ \t]*version\s+")([^"]+)(")', re.MULTILINE)
_HOMEPAGE_LINE_RE = re.compile(r'^[ \t]*homepage\s+"(https://[^"]+)"', re.MULTILINE)
_GITHUB_REPO_RE = re.compile(r"^https://github\.com/([^/]+/[^/\s#?]+)")
_URL_SHA_PAIR_RE = re.compile(
    r'^([ \t]*url\s+")(https://[^"]+)("\s*\n[ \t]*sha256\s+")([0-9a-fA-F]{64})(")',
    re.MULTILINE,
)
_SEMVER_RE = re.compile(
    r"^[vV]?(\d+(?:\.\d+)*)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$"
)


@dataclasses.dataclass(frozen=True)
class FormulaMetadata:
    name: str
    path: str
    version: str
    homepage: str
    repo: str
    artifacts: tuple[tuple[str, str], ...]


@dataclasses.dataclass(frozen=True)
class UpdateCheckResult:
    formula: FormulaMetadata
    latest_tag: str
    latest_version: str
    comparison: int  # -1 = outdated, 0 = up-to-date, 1 = ahead
    release_url: str

    @property
    def status(self) -> str:
        if self.comparison < 0:
            return "outdated"
        if self.comparison > 0:
            return "ahead"
        return "up-to-date"


def normalize_version(version: str) -> str:
    cleaned = version.strip()
    if cleaned.startswith(("v", "V")):
        cleaned = cleaned[1:]
    if not cleaned:
        raise ValueError(f"Invalid empty version: {version!r}")
    return cleaned


def _parse_semver(version: str) -> tuple[tuple[int, ...], tuple[str, ...] | None]:
    m = _SEMVER_RE.match(version.strip())
    if not m:
        raise ValueError(f"Unsupported version format: {version!r}")
    core = tuple(int(part) for part in m.group(1).split("."))
    prerelease = tuple(m.group(2).split(".")) if m.group(2) is not None else None
    return core, prerelease


def _compare_prerelease(left: tuple[str, ...], right: tuple[str, ...]) -> int:
    for a, b in zip(left, right):
        if a == b:
            continue
        a_num = a.isdigit()
        b_num = b.isdigit()
        if a_num and b_num:
            return -1 if int(a) < int(b) else 1
        if a_num != b_num:
            # Per SemVer 2.0.0 section 11.4.3, numeric identifiers have lower precedence.
            return -1 if a_num else 1
        return -1 if a < b else 1
    if len(left) == len(right):
        return 0
    return -1 if len(left) < len(right) else 1


def compare_versions(current: str, latest: str) -> int:
    """Compare two version strings; return -1 if current < latest, 0 if equal, 1 if >."""
    cur_core, cur_pre = _parse_semver(current)
    lat_core, lat_pre = _parse_semver(latest)

    max_len = max(len(cur_core), len(lat_core))
    cur_padded = cur_core + (0,) * (max_len - len(cur_core))
    lat_padded = lat_core + (0,) * (max_len - len(lat_core))
    if cur_padded != lat_padded:
        return -1 if cur_padded < lat_padded else 1

    if cur_pre is None and lat_pre is None:
        return 0
    if cur_pre is None:
        return 1
    if lat_pre is None:
        return -1
    return _compare_prerelease(cur_pre, lat_pre)


def parse_sha256sums(text: str) -> dict[str, str]:
    """Parse a SHA256SUMS.txt file into {asset_basename: lowercase_sha256}."""
    digests: dict[str, str] = {}
    for line_no, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        m = _SHA256SUM_LINE_RE.match(line)
        if not m:
            raise ValueError(f"Malformed SHA256SUMS line {line_no}: {raw_line!r}")
        digest = m.group(1).lower()
        asset_path = m.group(2).strip()
        asset_name = os.path.basename(asset_path)
        if not asset_name:
            raise ValueError(f"Missing filename on SHA256SUMS line {line_no}: {raw_line!r}")
        if asset_name in digests and digests[asset_name] != digest:
            raise ValueError(
                f"Conflicting SHA-256 digests for '{asset_name}' on line {line_no}"
            )
        digests[asset_name] = digest
    return digests


def extract_formula_metadata(path: str, text: str | None = None) -> FormulaMetadata:
    """Extract name, version, homepage, GitHub owner/repo, and (url, sha256) pairs."""
    if text is None:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()

    name = os.path.splitext(os.path.basename(path))[0]

    ver_m = _VERSION_LINE_RE.search(text)
    if not ver_m:
        raise ValueError(f"{path}: missing version declaration")
    version = ver_m.group(2)

    hp_m = _HOMEPAGE_LINE_RE.search(text)
    if not hp_m:
        raise ValueError(f"{path}: missing https homepage declaration")
    homepage = hp_m.group(1)

    repo_m = _GITHUB_REPO_RE.match(homepage)
    if repo_m:
        repo = repo_m.group(1).removesuffix(".git").rstrip("/")
    else:
        repo = f"alexander-src/{name}"

    artifacts = tuple(
        (m.group(2), m.group(4).lower()) for m in _URL_SHA_PAIR_RE.finditer(text)
    )
    if not artifacts:
        raise ValueError(f"{path}: no (url, sha256) entries found")

    return FormulaMetadata(
        name=name,
        path=path,
        version=version,
        homepage=homepage,
        repo=repo,
        artifacts=artifacts,
    )


def _replace_version_in_test_block(text: str, old_ver: str, new_ver: str) -> str:
    lines = text.splitlines(keepends=True)
    open_re = re.compile(
        r"^\s*(?:if|unless|case|while|until|for|def|class|module|begin)\b"
    )
    do_re = re.compile(r"\bdo(?:\s*\|[^|]*\|)?\s*$")
    end_re = re.compile(r"^\s*end\b")

    start_idx: int | None = None
    end_idx: int | None = None
    for idx, line in enumerate(lines):
        if re.match(r"^\s*test\s+do\b", line):
            start_idx = idx
            depth = 1
            for j in range(idx + 1, len(lines)):
                code = lines[j].rstrip("\r\n")
                stripped = code.lstrip()
                if not stripped or stripped.startswith("#"):
                    continue
                if end_re.match(code):
                    depth -= 1
                    if depth == 0:
                        end_idx = j
                        break
                elif open_re.match(code) or do_re.search(code):
                    depth += 1
            break

    if start_idx is None or end_idx is None:
        return text

    old_block = "".join(lines[start_idx : end_idx + 1])
    updated_block = re.sub(
        rf"(?<!\d){re.escape(old_ver)}(?!\d)",
        new_ver,
        old_block,
    )
    return "".join(lines[:start_idx]) + updated_block + "".join(lines[end_idx + 1 :])


def render_updated_formula(
    text: str,
    old_version: str,
    new_version: str,
    sha256_by_url: Mapping[str, str] | None = None,
    sha256_by_asset: Mapping[str, str] | None = None,
) -> str:
    """Return formula source updated from old_version to new_version with verified digests."""
    old_ver = normalize_version(old_version)
    new_ver = normalize_version(new_version)
    by_url = {k: v.lower() for k, v in (sha256_by_url or {}).items()}
    by_asset = {os.path.basename(k): v.lower() for k, v in (sha256_by_asset or {}).items()}

    ver_m = _VERSION_LINE_RE.search(text)
    if not ver_m or ver_m.group(2) != old_ver:
        raise ValueError(f"Formula does not declare expected version {old_ver!r}")

    updated = _VERSION_LINE_RE.sub(
        lambda m: f"{m.group(1)}{new_ver}{m.group(3)}",
        text,
        count=1,
    )

    def _replace_pair(match: re.Match[str]) -> str:
        prefix, old_url, middle, old_sha, suffix = match.groups()
        new_url = old_url.replace(f"v{old_ver}", f"v{new_ver}")
        asset_name = os.path.basename(urllib.parse.urlparse(new_url).path)

        new_sha: str | None = by_url.get(new_url)
        if new_sha is None:
            new_sha = by_asset.get(asset_name)
        if new_sha is None:
            if old_ver == new_ver:
                new_sha = old_sha.lower()
            else:
                raise ValueError(
                    f"Missing SHA-256 digest for updated artifact URL: {new_url}"
                )

        if not _SHA256_RE.fullmatch(new_sha):
            raise ValueError(
                f"Invalid SHA-256 digest {new_sha!r} for artifact URL: {new_url}"
            )
        return f"{prefix}{new_url}{middle}{new_sha}{suffix}"

    updated, pair_count = _URL_SHA_PAIR_RE.subn(_replace_pair, updated)
    if pair_count == 0:
        raise ValueError("Formula contains no (url, sha256) pairs to update")

    updated = _replace_version_in_test_block(updated, old_ver, new_ver)
    return updated


def render_updated_readme(readme_text: str, formula_name: str, new_version: str) -> str:
    """Update a formula's version cell in the README.md Formulas table."""
    new_ver = normalize_version(new_version)
    row_re = re.compile(
        rf"^(\|\s*`?{re.escape(formula_name)}`?\s*\|\s*)(`?)([^|`\s]+)(`?)(\s*\|.*)$",
        re.MULTILINE,
    )
    updated, count = row_re.subn(
        lambda m: f"{m.group(1)}{m.group(2)}{new_ver}{m.group(4)}{m.group(5)}",
        readme_text,
        count=1,
    )
    if count == 0:
        raise ValueError(f"README does not contain a table row for formula {formula_name!r}")
    return updated


def github_headers(token: str | None = None) -> dict[str, str]:
    headers = {
        "User-Agent": "homebrew-tap-update-checker",
        "Accept": "application/vnd.github+json",
    }
    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved_token:
        headers["Authorization"] = f"Bearer {resolved_token}"
    return headers


def fetch_latest_release(
    repo: str,
    token: str | None = None,
    timeout: int = 30,
) -> dict[str, object]:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(url, headers=github_headers(token))
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_bytes(url: str, token: str | None = None, timeout: int = 60) -> bytes:
    headers = {"User-Agent": "homebrew-tap-update-checker"}
    resolved_token = token if token is not None else os.environ.get("GITHUB_TOKEN")
    if resolved_token and urllib.parse.urlparse(url).hostname in {
        "api.github.com",
        "github.com",
        "objects.githubusercontent.com",
    }:
        headers["Authorization"] = f"Bearer {resolved_token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def resolve_release_digests(
    new_urls: Iterable[str],
    release_data: Mapping[str, object],
    downloader: Callable[[str], bytes] | None = None,
    token: str | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Resolve SHA-256 digests from SHA256SUMS assets and direct archive hashing."""
    fetch = downloader or (lambda u: download_bytes(u, token=token))
    sha256_by_asset: dict[str, str] = {}
    sha256_by_url: dict[str, str] = {}

    assets = release_data.get("assets", [])
    if isinstance(assets, list):
        for asset in assets:
            if not isinstance(asset, Mapping):
                continue
            name = str(asset.get("name", ""))
            dl_url = asset.get("browser_download_url")
            if isinstance(dl_url, str) and name.upper() in {
                "SHA256SUMS",
                "SHA256SUMS.TXT",
            }:
                sums_text = fetch(dl_url).decode("utf-8")
                sha256_by_asset.update(parse_sha256sums(sums_text))

    seen: set[str] = set()
    for url in new_urls:
        if url in seen:
            continue
        seen.add(url)
        asset_name = os.path.basename(urllib.parse.urlparse(url).path)
        if asset_name in sha256_by_asset:
            continue
        data = fetch(url)
        sha256_by_url[url] = hashlib.sha256(data).hexdigest()

    return sha256_by_url, sha256_by_asset


def check_formulas(
    formula_paths: Iterable[str],
    release_fetcher: Callable[[str], Mapping[str, object]] | None = None,
    token: str | None = None,
) -> list[tuple[UpdateCheckResult, Mapping[str, object]]]:
    fetcher = release_fetcher or (lambda repo: fetch_latest_release(repo, token=token))
    results: list[tuple[UpdateCheckResult, Mapping[str, object]]] = []
    for path in formula_paths:
        meta = extract_formula_metadata(path)
        release = fetcher(meta.repo)
        tag = str(release.get("tag_name", "")).strip()
        if not tag:
            raise ValueError(f"{meta.repo}: latest release payload missing tag_name")
        latest_ver = normalize_version(tag)
        cmp = compare_versions(meta.version, latest_ver)
        release_url = str(
            release.get("html_url")
            or f"https://github.com/{meta.repo}/releases/tag/{tag}"
        )
        results.append(
            (
                UpdateCheckResult(
                    formula=meta,
                    latest_tag=tag,
                    latest_version=latest_ver,
                    comparison=cmp,
                    release_url=release_url,
                ),
                release,
            )
        )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--formula-dir",
        default="Formula",
        help="Directory containing Homebrew formula *.rb files (default: Formula).",
    )
    parser.add_argument(
        "--readme",
        default="README.md",
        help="Path to README.md to keep in sync when updating (default: README.md).",
    )
    parser.add_argument(
        "--formula",
        action="append",
        dest="formulas",
        help="Filter to specific formula name(s); repeatable.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with code 1 if any formula is behind the latest GitHub release.",
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Resolve digests and print unified diffs for outdated formulas without writing.",
    )
    mode_group.add_argument(
        "--write",
        action="store_true",
        help="Resolve digests and write updated formula files and README.md to disk.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit machine-readable JSON status output.",
    )
    args = parser.parse_args(argv)

    all_paths = sorted(glob.glob(os.path.join(args.formula_dir, "*.rb")))
    if args.formulas:
        wanted = set(args.formulas)
        formula_paths = [
            p
            for p in all_paths
            if os.path.splitext(os.path.basename(p))[0] in wanted
        ]
        found = {os.path.splitext(os.path.basename(p))[0] for p in formula_paths}
        unknown = sorted(wanted - found)
        if unknown:
            print(
                f"ERROR: unknown formula(s): {', '.join(unknown)}",
                file=sys.stderr,
            )
            return 2
    else:
        formula_paths = all_paths

    if not formula_paths:
        print(
            f"ERROR: no formulas found in {os.path.join(args.formula_dir, '*.rb')}",
            file=sys.stderr,
        )
        return 2

    try:
        checked = check_formulas(formula_paths)
    except (urllib.error.URLError, ValueError, KeyError) as exc:
        print(f"ERROR: failed to check releases: {exc}", file=sys.stderr)
        return 2

    outdated = [(res, rel) for res, rel in checked if res.comparison < 0]

    if args.as_json:
        payload = [
            {
                "formula": res.formula.name,
                "repo": res.formula.repo,
                "current_version": res.formula.version,
                "latest_version": res.latest_version,
                "latest_tag": res.latest_tag,
                "status": res.status,
                "release_url": res.release_url,
            }
            for res, _ in checked
        ]
        print(json.dumps(payload, indent=2))
    else:
        for res, _ in checked:
            if res.comparison < 0:
                print(
                    f"OUTDATED   {res.formula.name:12s} "
                    f"{res.formula.version} -> {res.latest_version} "
                    f"({res.release_url})"
                )
            elif res.comparison > 0:
                print(
                    f"AHEAD      {res.formula.name:12s} "
                    f"{res.formula.version} > {res.latest_version}"
                )
            else:
                print(f"UP-TO-DATE {res.formula.name:12s} {res.formula.version}")

    if (args.dry_run or args.write) and outdated:
        readme_text: str | None = None
        if args.readme and os.path.isfile(args.readme):
            with open(args.readme, encoding="utf-8") as fh:
                readme_text = fh.read()
        updated_readme = readme_text

        for res, rel in outdated:
            meta = res.formula
            with open(meta.path, encoding="utf-8") as fh:
                old_text = fh.read()

            new_urls = [
                url.replace(f"v{meta.version}", f"v{res.latest_version}")
                for url, _ in meta.artifacts
            ]
            try:
                by_url, by_asset = resolve_release_digests(new_urls, rel)
                new_text = render_updated_formula(
                    old_text,
                    old_version=meta.version,
                    new_version=res.latest_version,
                    sha256_by_url=by_url,
                    sha256_by_asset=by_asset,
                )
            except (urllib.error.URLError, ValueError) as exc:
                print(
                    f"ERROR: failed to render update for {meta.name}: {exc}",
                    file=sys.stderr,
                )
                return 2

            if updated_readme is not None:
                try:
                    updated_readme = render_updated_readme(
                        updated_readme, meta.name, res.latest_version
                    )
                except ValueError:
                    pass

            if args.dry_run:
                diff = difflib.unified_diff(
                    old_text.splitlines(keepends=True),
                    new_text.splitlines(keepends=True),
                    fromfile=meta.path,
                    tofile=meta.path,
                )
                sys.stdout.writelines(diff)
            elif args.write:
                with open(meta.path, "w", encoding="utf-8") as fh:
                    fh.write(new_text)
                print(f"UPDATED    {meta.path} -> {res.latest_version}")

        if readme_text is not None and updated_readme is not None and updated_readme != readme_text:
            if args.dry_run:
                diff = difflib.unified_diff(
                    readme_text.splitlines(keepends=True),
                    updated_readme.splitlines(keepends=True),
                    fromfile=args.readme,
                    tofile=args.readme,
                )
                sys.stdout.writelines(diff)
            elif args.write:
                with open(args.readme, "w", encoding="utf-8") as fh:
                    fh.write(updated_readme)
                print(f"UPDATED    {args.readme}")

    if args.check and outdated:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
