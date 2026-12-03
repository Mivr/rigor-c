# The tools of GitHub's ubuntu-24.04 runner that our workflows use. Built and used by ci/local.
FROM ubuntu@sha256:261d8cb462e9e7dba34577fd5e443220b1d9cc650157958bbab4523a5c5124e2
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      bubblewrap build-essential ca-certificates clang file git jq libclang-rt-18-dev lld llvm openssh-client perl procps \
      libyaml-libyaml-perl shellcheck unzip xxd zip \
    && rm -rf /var/lib/apt/lists/*
COPY plan.jq step-runner /ci/
