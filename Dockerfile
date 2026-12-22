# Container action image, published to GHCR and pulled by action.yml.
# Builds a lean runtime: deps resolved from the lockfile, the venv put on PATH,
# and the CLI invoked directly — no uv at runtime, so cold starts stay fast.
# Pinned by digest as well as tag: tags are mutable, so a digest pin makes the
# base image and the uv binary reproducible and tamper-evident (dependabot keeps
# the digests fresh alongside the tag).
FROM python:3.12-slim@sha256:090ba77e2958f6af52a5341f788b50b032dd4ca28377d2893dcf1ecbdfdfe203

COPY --from=ghcr.io/astral-sh/uv:0.10.6@sha256:2f2ccd27bbf953ec7a9e3153a4563705e41c852a5e1912b438fc44d88d6cb52c /uv /uvx /bin/

# git is needed at runtime to shallow-clone the PR's base branch for ast-grep
# cross-file symbol resolution (read-only — the base tree, never the PR head).
# ast-grep itself ships as a wheel via the ast-grep-cli dependency (uv sync below).
# curl additionally fetches the pinned gitleaks release below.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# gitleaks is a Go binary with no PyPI wheel, so it cannot ride in the
# static-analysis extra like the rest. Pinned by version AND sha256 per arch:
# an unpinned fetch would make the image non-reproducible, and a wrong-arch
# binary is worse than a missing one — it passes the PATH lookup, fails at
# exec, and the runner's "a tool that fails is skipped" rule turns a broken
# secret scan into a silently clean one. Verifying the digest fails the build
# instead. Bump both digests together; there is no fallback by design.
ARG TARGETARCH=amd64
ARG GITLEAKS_VERSION=8.28.0
RUN set -eux; \
    case "${TARGETARCH}" in \
      amd64) arch=x64;  sha=a65b5253807a68ac0cafa4414031fd740aeb55f54fb7e55f386acb52e6a840eb ;; \
      arm64) arch=arm64; sha=eff65261156100e5d94a6b3dec313d532fddfe19ae1590bf7a2b4f2699128356 ;; \
      *) echo "no pinned gitleaks build for ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    url="https://github.com/gitleaks/gitleaks/releases/download/v${GITLEAKS_VERSION}/gitleaks_${GITLEAKS_VERSION}_linux_${arch}.tar.gz"; \
    curl -fsSL "${url}" -o /tmp/gitleaks.tgz; \
    echo "${sha}  /tmp/gitleaks.tgz" | sha256sum -c -; \
    tar -xzf /tmp/gitleaks.tgz -C /usr/local/bin gitleaks; \
    rm /tmp/gitleaks.tgz; \
    gitleaks version

# osv-scanner, likewise a Go binary with no wheel, pinned the same way.
ARG OSV_SCANNER_VERSION=2.0.2
RUN set -eux; \
    case "${TARGETARCH}" in \
      amd64) sha=3abcfd7126c453a00421487e721b296e0cb68085bd431d6cef60872774170fc8 ;; \
      arm64) sha=5da413cb77ddb99bd115961e25ddf02490f6e1415abea1e15c9557057a457c08 ;; \
      *) echo "no pinned osv-scanner build for ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    url="https://github.com/google/osv-scanner/releases/download/v${OSV_SCANNER_VERSION}/osv-scanner_linux_${TARGETARCH}"; \
    curl -fsSL "${url}" -o /usr/local/bin/osv-scanner; \
    echo "${sha}  /usr/local/bin/osv-scanner" | sha256sum -c -; \
    chmod +x /usr/local/bin/osv-scanner; \
    osv-scanner --version

# Contract diff checkers (engine/contract_diff.py): oasdiff compares OpenAPI
# specs and buf compares protobuf schemas, each against the base text rebuilt
# from the PR's own patch. Go binaries with no wheel, pinned the same way.
ARG OASDIFF_VERSION=1.46.0
RUN set -eux; \
    case "${TARGETARCH}" in \
      amd64) sha=f426537c8798109d096d2b72e63b02bfcc1de03f3b732c215032b872f76b39c9 ;; \
      arm64) sha=10b4eaab5e1f43021a9963b9087710b0603c430cb14b24c5897568cffce275a9 ;; \
      *) echo "no pinned oasdiff build for ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    url="https://github.com/oasdiff/oasdiff/releases/download/v${OASDIFF_VERSION}/oasdiff_${OASDIFF_VERSION}_linux_${TARGETARCH}.tar.gz"; \
    curl -fsSL "${url}" -o /tmp/oasdiff.tgz; \
    echo "${sha}  /tmp/oasdiff.tgz" | sha256sum -c -; \
    tar -xzf /tmp/oasdiff.tgz -C /usr/local/bin oasdiff; \
    rm /tmp/oasdiff.tgz; \
    oasdiff --version

ARG BUF_VERSION=1.76.0
RUN set -eux; \
    case "${TARGETARCH}" in \
      amd64) arch=x86_64;  sha=a5207dc47826c273d84ce310b803e802c44d5de7d00e999ab3f240905696a0b8 ;; \
      arm64) arch=aarch64; sha=fdb1d5ab6aedbc5b87974e6266ac45c34335fc68675682809871185d0df8ed49 ;; \
      *) echo "no pinned buf build for ${TARGETARCH}" >&2; exit 1 ;; \
    esac; \
    url="https://github.com/bufbuild/buf/releases/download/v${BUF_VERSION}/buf-Linux-${arch}"; \
    curl -fsSL "${url}" -o /usr/local/bin/buf; \
    echo "${sha}  /usr/local/bin/buf" | sha256sum -c -; \
    chmod +x /usr/local/bin/buf; \
    buf --version

# Bake the OSV vulnerability database in at build time. The scanner runs inside
# the network-less sandbox, so it cannot fetch one itself. Fetching it here keeps
# the sandbox rule intact and bounds staleness to the release cadence.
#
# osv-scanner downloads one archive per ecosystem, and only for the packages it
# is given, so the seed names a real package in every ecosystem it can read from
# the PR's manifests and lockfiles. A new ecosystem needs a seed file and a name
# in the check below. The build fails if the scan fails or an archive is missing.
# Packagist is left out because osv-scanner 2.0.2 panics on its current database.
# A PR that changes composer.lock therefore gets the failed-scan notice and no
# advisories at all: with a database missing, osv-scanner pins advisories on the
# wrong packages, so the whole scan is discarded.
# Exit status 1 is a scan that found advisories in the seed packages.
ENV OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv-db
RUN set -eux; \
    mkdir -p /tmp/osv-seed /opt/osv-db; \
    cd /tmp/osv-seed; \
    printf 'jinja2==3.1.0\n' > requirements.txt; \
    printf '{"lockfileVersion":3,"packages":{"node_modules/lodash":{"version":"4.17.20"}}}\n' > package-lock.json; \
    printf 'module seed\nrequire golang.org/x/text v0.3.0\n' > go.mod; \
    printf '[[package]]\nname = "time"\nversion = "0.1.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n' > Cargo.lock; \
    printf 'GEM\n  specs:\n    rack (2.0.1)\n' > Gemfile.lock; \
    printf 'org.apache.logging.log4j:log4j-core:2.14.1=runtimeClasspath\n' > gradle.lockfile; \
    printf '{"version":1,"dependencies":{"net6.0":{"Newtonsoft.Json":{"type":"Direct","resolved":"12.0.1"}}}}\n' > packages.lock.json; \
    printf 'packages:\n  http:\n    description:\n      name: http\n      url: "https://pub.dev"\n    source: hosted\n    version: "0.13.0"\n' > pubspec.lock; \
    printf '%%{\n  "plug": {:hex, :plug, "1.0.0", "seed", [:mix], [], "hexpm", "seed"},\n}\n' > mix.lock; \
    status=0; \
    osv-scanner scan source --offline-vulnerabilities --download-offline-databases \
        --no-resolve . > /dev/null || status=$?; \
    if [ "$status" -gt 1 ]; then echo "OSV database seed failed: exit $status" >&2; exit 1; fi; \
    for ecosystem in PyPI npm Go crates.io RubyGems Maven NuGet Pub Hex; do \
        test -s "/opt/osv-db/osv-scanner/$ecosystem/all.zip" \
            || { echo "no OSV database for $ecosystem" >&2; exit 1; }; \
    done; \
    cd /; \
    rm -rf /tmp/osv-seed; \
    du -sh /opt/osv-db

WORKDIR /app
COPY pyproject.toml README.md uv.lock ./

# Bundle every keyless-cloud extra so Bedrock (boto3), Vertex (google-auth) and
# Azure (azure-identity via OIDC) all work out of the box — litellm doesn't pull
# these itself, so without them a cloud review dies with a ModuleNotFoundError.
#
# static-analysis carries the deterministic tool binaries. Without it nothing is
# on PATH, every tool is "skipped silently", and the `static_analysis` input is a
# no-op on the Action — the feature was container-invisible until this extra was
# added here.
RUN uv sync --no-dev --frozen --extra azure --extra bedrock --extra vertex \
    --extra static-analysis --no-install-project

COPY src ./src
RUN uv sync --no-dev --frozen --extra azure --extra bedrock --extra vertex \
    --extra static-analysis

ENV PATH="/app/.venv/bin:$PATH"

# Bake the tokenizer vocab in, for air-gapped runners (#871). Token budgeting
# (engine/compress.py) loads cl100k_base, which tiktoken otherwise downloads
# from openaipublic.blob.core.windows.net on first use, every run, because the
# container starts with an empty cache. litellm bundles the same file but no
# longer sets TIKTOKEN_CACHE_DIR at import, so it cannot be relied on here.
# Warmed through lgtmaybe's own loader so the encoding name lives only in
# compress.py; it raises (no character-estimate fallback) if the fetch fails.
ENV TIKTOKEN_CACHE_DIR=/usr/share/tiktoken_cache
RUN python -c "from lgtmaybe.engine.compress import load_tiktoken_counter; load_tiktoken_counter()"

ENTRYPOINT ["python", "-m", "lgtmaybe"]
