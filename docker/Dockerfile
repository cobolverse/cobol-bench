# The benchmark toolchain: every compiler under test, pinned to one image so a
# number measured here can be measured again anywhere.
# Ubuntu 26.10: GnuCOBOL 3.2 (the newest 3.x release) and gcobol 16.2 (GCC 16.2).
FROM ubuntu:26.10

ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      gnucobol3 gcobol-16 gcc g++ make curl \
      python3 git ca-certificates time nodejs \
 && rm -rf /var/lib/apt/lists/* \
 && ln -sf "$(command -v gcobol-16)" /usr/local/bin/gcobol

# ourobol is bootstrapped with gcobol and needs make and cc, both above.
# cobol2rust emits Rust; ferrobol is written in Rust. One pinned rustc for both.
ARG RUST_VERSION=1.97.0
# INSTALL_RUST=0 skips this, for a host that mounts its own toolchain at /opt.
ARG INSTALL_RUST=1
ENV RUSTUP_HOME=/opt/rustup CARGO_HOME=/opt/cargo PATH=/opt/cargo/bin:$PATH
# An optional build secret "ca" adds a CA bundle for builds behind a TLS proxy.
RUN --mount=type=secret,id=ca,required=false \
    if [ "$INSTALL_RUST" = 0 ]; then exit 0; fi \
 && if [ -s /run/secrets/ca ]; then export CURL_CA_BUNDLE=/run/secrets/ca RUSTUP_USE_CURL=1; fi \
 && set -e \
 && curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal \
      --default-toolchain "$RUST_VERSION" --no-modify-path \
 && rustc --version

WORKDIR /bench
