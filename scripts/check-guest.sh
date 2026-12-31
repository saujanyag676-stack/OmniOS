#!/usr/bin/env bash
# Run from a Linux machine with Docker, OpenSSH client tools and backend dev dependencies.
set -euo pipefail
cd "$(dirname "$0")/.."
fixture="$(mktemp -d)"
container=""
image="omnios-guest-check:$(basename "$fixture" | tr '[:upper:]' '[:lower:]')"
cleanup() {
  if [[ -n "$container" ]]; then docker rm -f "$container" >/dev/null; fi
  docker image rm "$image" >/dev/null 2>&1 || true
  rm -rf -- "$fixture"
}
trap cleanup EXIT
ssh-keygen -q -t ed25519 -N '' -f "$fixture/runner_key"
mkdir "$fixture/context"
cp "$fixture/runner_key.pub" "$fixture/context/authorized_keys"
cat > "$fixture/context/Dockerfile" <<'DOCKER'
FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server python3-pytest npm ca-certificates && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home --shell /bin/sh runner && passwd -d runner && mkdir -p /run/sshd /home/runner/.ssh && chmod 0700 /home/runner/.ssh
COPY --chown=runner:runner authorized_keys /home/runner/.ssh/authorized_keys
RUN chown runner:runner /home/runner/.ssh && chmod 0600 /home/runner/.ssh/authorized_keys && rm -f /etc/ssh/ssh_host_*
CMD ["sh","-ec","ssh-keygen -A >/dev/null && exec /usr/sbin/sshd -D -e -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no -o PermitRootLogin=no"]
DOCKER
docker build -t "$image" "$fixture/context"
container="$(docker run -d --memory 768m --cpus 1 --pids-limit 192 -p 127.0.0.1::22 "$image")"
export OMNIOS_TEST_GUEST_PORT OMNIOS_TEST_GUEST_USER=runner OMNIOS_TEST_GUEST_KEY="$fixture/runner_key"
OMNIOS_TEST_GUEST_PORT="$(docker port "$container" 22/tcp | cut -d: -f2)"
for attempt in {1..60}; do
  if docker exec "$container" test -f /etc/ssh/ssh_host_ed25519_key.pub &&
     ssh-keyscan -T 1 -t ed25519 -p "$OMNIOS_TEST_GUEST_PORT" 127.0.0.1 >/dev/null 2>&1; then break; fi
  sleep 1
done
# Read the trusted key INSIDE the fixture; the network probe above only checks readiness.
export OMNIOS_TEST_GUEST_FINGERPRINT
OMNIOS_TEST_GUEST_FINGERPRINT="$(docker exec "$container" ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256 | awk '{print $2}')"
PYTHONPATH=backend python -m pytest -q backend/tests/test_guest_live.py
