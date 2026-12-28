#!/usr/bin/env bash
# Regenerate the Homebrew formula for lgtmaybe.
#
# lgtmaybe's dependency tree (via litellm) includes Rust extension packages
# (tokenizers, hf-xet) whose sdists cannot be built inside Homebrew's sandboxed
# build. So instead of vendoring every dependency as a source `resource` stanza
# — the usual Homebrew-Python approach, which fails to build this tree — the
# formula installs lgtmaybe and its dependencies from upstream PyPI **wheels**
# into an isolated virtualenv. This is not Homebrew-core audit style, but it
# builds reliably for a personal tap and tracks new releases with no
# hand-maintained resource list. It also sidesteps the 24h PyPI cooldown that
# `brew update-python-resources` imposes, so a release can publish immediately.
#
# Requires python3 on PATH (and, to seed/verify locally, macOS with Homebrew).
#
# Usage:
#   scripts/update-homebrew-formula.sh <version> <output-formula-path>
# e.g.
#   scripts/update-homebrew-formula.sh 0.7.2 ../homebrew-tap/Formula/lgtmaybe.rb
set -euo pipefail

VERSION="${1:?usage: update-homebrew-formula.sh <version> <output-formula-path>}"
OUT="${2:?usage: update-homebrew-formula.sh <version> <output-formula-path>}"

# Strip any leading tag noise so callers can pass either "0.7.2" or "lgtmaybe-v0.7.2".
VERSION="${VERSION#lgtmaybe-v}"
VERSION="${VERSION#v}"

# Resolve this version's sdist and wheel (URL + sha256) from PyPI. The formula
# carries the sdist as its `url`/`sha256` (Homebrew requires a checksummed
# source) and pip-installs the wheel. This can run before PyPI lists both files,
# so poll the JSON API until it does.
#
# The formula names the wheel by URL, not as `lgtmaybe==<version>`, because that
# makes pip look the release up in the /simple/ index. PyPI's CDN caches that
# index apart per Accept and Accept-Encoding, and per edge, so pip can read a
# page without the release after a poll here saw it listed. Matching pip's
# request headers was tried twice, and releases still failed.
release_files=""
for attempt in $(seq 1 60); do
  if release_files="$(curl -fsSL "https://pypi.org/pypi/lgtmaybe/${VERSION}/json" 2>/dev/null \
    | python3 -c '
import json, sys
files = {u["packagetype"]: u for u in json.load(sys.stdin)["urls"]}
picked = [files["sdist"], files["bdist_wheel"]]
print(*(value for f in picked for value in (f["url"], f["digests"]["sha256"])))
' 2>/dev/null)"; then
    break
  fi
  release_files=""
  echo "lgtmaybe ${VERSION} sdist and wheel not on PyPI yet (attempt ${attempt}); waiting 10s…" >&2
  sleep 10
done
if [ -z "$release_files" ]; then
  echo "error: PyPI never listed both an sdist and a wheel for lgtmaybe ${VERSION}" >&2
  exit 1
fi

read -r SDIST_URL SDIST_SHA WHEEL_URL WHEEL_SHA <<<"$release_files"

echo "lgtmaybe ${VERSION}: ${SDIST_URL}" >&2

# Write the formula. The `${SDIST_*}`/`${WHEEL_*}` values are expanded by bash
# here; Ruby's `#{...}` is left literal. The install builds an isolated venv and
# installs lgtmaybe (which pulls its dependency wheels from PyPI).
mkdir -p "$(dirname "$OUT")"
cat > "$OUT" <<RUBY
class Lgtmaybe < Formula
  include Language::Python::Virtualenv

  desc "Provider-agnostic pull request reviewer with keyless cloud auth"
  homepage "https://lgtmaybe.coles.codes/"
  url "${SDIST_URL}"
  sha256 "${SDIST_SHA}"
  license "MIT"

  # The dependency wheels ship prebuilt extension dylibs (e.g. jiter) whose
  # install names use @rpath and lack header padding, so Homebrew cannot rewrite
  # them to an absolute path ("Failed to fix install linkage"). Preserve the
  # @rpath ids — they resolve correctly from the venv's fixed location anyway.
  preserve_rpath

  depends_on "ast-grep"
  depends_on "python@3.12"

  def install
    # lgtmaybe's dependency tree includes Rust extensions (tokenizers, hf-xet,
    # and litellm >= 1.92, itself a compiled package — Linux-only wheels at
    # 1.92, cp310-abi3 wheels covering macOS from 1.101.0) whose sdists
    # cannot build inside Homebrew's sandbox (no Cargo), so install lgtmaybe
    # and its dependencies from upstream PyPI wheels into an isolated
    # virtualenv. --prefer-binary makes pip back off to the newest version
    # that has a macOS-compatible wheel instead of grabbing a newer sdist it
    # would then fail to compile. The venv is created plainly so ensurepip
    # provides pip. lgtmaybe itself is named by wheel URL, so a new release
    # installs even while PyPI's index still serves a page without it.
    system "python3.12", "-m", "venv", libexec
    system libexec/"bin/python", "-m", "pip", "install", "--prefer-binary",
           "lgtmaybe[mcp] @ ${WHEEL_URL}#sha256=${WHEEL_SHA}"
    bin.install_symlink libexec/"bin/lgtmaybe"
  end

  test do
    assert_match "Usage", shell_output("#{bin}/lgtmaybe --help")
  end
end
RUBY

echo "Wrote ${OUT} for lgtmaybe ${VERSION}" >&2
