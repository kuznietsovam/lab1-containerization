#!/usr/bin/env bash
# uptimewatch.sh - one script for every level of Lab 1.
#   doctor | test | local | build | container-run | persist-test | host-interact | compose-up | compose-test | compose-down | clean | all
# Works in Linux / macOS / WSL / Git Bash on Windows (Docker required for everything except `local`/`test`; Python 3.10+ for the host side).
set -Eeuo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"
RUN="$ROOT/.run"; mkdir -p "$RUN"
VENV="$RUN/venv"
winpath() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }  # native Windows tools need C:/... paths
IMAGE=uptimewatch:local
SOLO=uw-solo; SOLO_PORT=18090; LOCAL_PORT=18089
API_COMPOSE=http://127.0.0.1:18091; PMA=http://127.0.0.1:18092; DEMO_PORT=9100

step() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
ok()   { printf '\033[1;32m[ OK ]\033[0m %s\n' "$*"; }
die()  { printf '\033[1;31m[FAIL]\033[0m %s\n' "$*" >&2; exit 1; }
run()  { printf '\033[2m$ %s\033[0m\n' "$*"; "$@"; }
need() { command -v "$1" >/dev/null 2>&1 || die "'$1' not found in PATH"; }
wait_http() { local url=$1 t=${2:-60} i=0; until curl -fsS "$url" >/dev/null 2>&1; do i=$((i+1)); [ $i -ge $t ] && die "timeout waiting for $url"; sleep 1; done; }
# uptimectl: host-side client (uptimectl.py, run with the venv python)
ctl() { UPTIME_API="${API:-http://127.0.0.1:$SOLO_PORT}" "$VENV_PY" uptimectl.py "$@"; }
ensure_venv() { # host-side Python environment (Flask app, tests, uptimectl client)
  if [ ! -f "$VENV/Scripts/python.exe" ] && [ ! -f "$VENV/bin/python" ]; then
    local base; base="$(command -v python3 || command -v python)" || die "python3 not found in PATH"
    run "$base" -m venv "$(winpath "$VENV")"
  fi
  if [ -f "$VENV/Scripts/python.exe" ]; then VENV_PY="$VENV/Scripts/python.exe"; else VENV_PY="$VENV/bin/python"; fi
  "$VENV_PY" -c "import flask, pymysql, requests, pytest" 2>/dev/null || run "$VENV_PY" -m pip install -q --disable-pip-version-check -r requirements-dev.txt
}
bg_demo() { # demo service on the HOST (port $DEMO_PORT)
  if ! curl -fsS "http://127.0.0.1:$DEMO_PORT/healthz" >/dev/null 2>&1; then
    "$VENV_PY" uptimectl.py demo-target "$DEMO_PORT" >"$RUN/demo-target.log" 2>&1 & echo $! >"$RUN/demo-target.pid"
    wait_http "http://127.0.0.1:$DEMO_PORT/healthz" 10
  fi
}
stop_demo() { # stop only the demo process started by this script (pid file); on Windows the venv python is a launcher + child
  if [ -f "$RUN/demo-target.pid" ]; then kill "$(cat "$RUN/demo-target.pid")" 2>/dev/null || true; rm -f "$RUN/demo-target.pid"; fi
  if command -v powershell.exe >/dev/null 2>&1; then
    powershell.exe -NoProfile -Command "Get-CimInstance Win32_Process | Where-Object { \$_.CommandLine -like '*uptimectl.py demo-target*' -and \$_.CommandLine -like '*$(winpath "$ROOT" | tr / '\\')*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" >/dev/null 2>&1 || true
  fi
}
vol() { printf '%s' "$1"; }

cmd_doctor() {
  step "Environment check"
  for c in docker curl; do need $c; done; command -v python3 >/dev/null || command -v python >/dev/null || die "python not found"
  run docker version --format 'docker client {{.Client.Version}} / server {{.Server.Version}}'
  run docker compose version
  run "$(command -v python3 || command -v python)" --version
  ok "tools present"
}

cmd_test() {
  step "Unit tests (host, pytest)"; ensure_venv
  run "$VENV_PY" -m pytest -q
  ok "tests passed"
}

# ---- Level 1: own REST application running locally (no Docker) ----
cmd_local() {
  step "LEVEL 1 - run the Flask REST API locally on the host (SQLite file in .run/data)"
  ensure_venv; stop_demo; mkdir -p "$RUN/data" "$RUN/logs"; rm -f "$RUN"/data/local.db*
  SQLITE_PATH="$(winpath "$RUN")/data/local.db" LOG_FILE="$(winpath "$RUN")/logs/local.log" PORT="$LOCAL_PORT" "$VENV_PY" -m uptimewatch >"$RUN/local.out" 2>&1 &
  local pid=$!; trap 'kill $pid 2>/dev/null || true' RETURN
  wait_http "http://127.0.0.1:$LOCAL_PORT/healthz" 20
  export API="http://127.0.0.1:$LOCAL_PORT"
  run ctl health
  run ctl add "local-demo" "http://127.0.0.1:$LOCAL_PORT/healthz" 2
  sleep 3
  run ctl summary
  run curl -sS "$API/api/targets/1/checks?limit=2"; echo
  ok "level 1: API works on the host"; unset API
  kill $pid 2>/dev/null || true; wait $pid 2>/dev/null || true; trap - RETURN
}

# ---- Level 2: container + volume ----
cmd_build() {
  step "Build the image (multi-stage: pytest in the build stage -> slim runtime)"
  run docker build --progress=plain ${BUILD_ARGS:-} --build-arg VERSION=1.0.0 -t "$IMAGE" .
  run docker image ls "$IMAGE"
  run docker run --rm --entrypoint id "$IMAGE"
}
solo_start() { # $1 = with | without volumes
  docker rm -fv "$SOLO" >/dev/null 2>&1 || true
  local v=(); [ "$1" = with ] && v=(-v uw_data:/data -v uw_logs:/var/log/uptime)
  run docker run -d --name "$SOLO" -p "$SOLO_PORT:8080" "${v[@]}" --add-host host.docker.internal:host-gateway "$IMAGE" >/dev/null
  wait_http "http://127.0.0.1:$SOLO_PORT/healthz" 30
}
cmd_container_run() {
  step "LEVEL 2a - run the container (named volumes uw_data, uw_logs)"
  ensure_venv; docker volume create uw_data >/dev/null; docker volume create uw_logs >/dev/null
  solo_start with
  run docker ps --filter "name=$SOLO" --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}'
  run ctl health
  ok "container is up and healthy"
}
cmd_persist_test() {
  step "LEVEL 2b - data must survive removal and re-creation of the container"
  ensure_venv; docker volume rm -f uw_data uw_logs >/dev/null 2>&1 || true
  docker volume create uw_data >/dev/null; docker volume create uw_logs >/dev/null
  solo_start with
  echo "--- write data through the API from the HOST (uptimectl -> container)"
  run ctl add "persist-probe" "http://127.0.0.1:8080/healthz" 5
  run ctl list
  echo "--- destroy the container completely"
  run docker rm -fv "$SOLO"
  run docker ps -a --filter "name=$SOLO" --format '{{.Names}}'
  echo "--- create a NEW container on the same volume"
  solo_start with
  run ctl list
  out=$(ctl list); grep -q persist-probe <<<"$out" || die "data was lost"
  ok "target 'persist-probe' survived container re-creation (volume uw_data)"
  echo "--- CONTROL EXPERIMENT: same thing WITHOUT a volume (the image declares VOLUME, so use an anonymous one that we delete)"
  docker rm -fv "$SOLO" >/dev/null; solo_start without
  run ctl add "no-volume-probe" "http://127.0.0.1:8080/healthz" 5
  run docker rm -fv "$SOLO"
  solo_start without
  run ctl list
  out=$(ctl list); if grep -q no-volume-probe <<<"$out"; then die "control failed: data should be gone"; else ok "without a (named) volume the data is gone - the volume is what makes it persistent"; fi
  echo "--- inspect the volume on the host side"
  run docker volume inspect uw_data --format '{{.Name}}  driver={{.Driver}}  mountpoint={{.Mountpoint}}'
  run docker run --rm -v uw_data:/d alpine:3.21 ls -la /d
}
cmd_host_interact() {
  step "LEVEL 2c - host application <-> containerised application"
  ensure_venv; stop_demo; docker rm -fv "$SOLO" >/dev/null 2>&1 || true
  docker volume rm uw_data uw_logs >/dev/null 2>&1 || true   # start from a clean state
  docker volume create uw_data >/dev/null; docker volume create uw_logs >/dev/null
  solo_start with; bg_demo
  echo "--- host -> container: the host client talks to the API inside the container ($SOLO_PORT)"
  run ctl add "host-demo-healthz" "http://host.docker.internal:$DEMO_PORT/healthz" 2
  run ctl add "host-demo-flaky" "http://host.docker.internal:$DEMO_PORT/flaky" 2
  echo "--- container -> host: the container probes a service that runs on the HOST (host.docker.internal:$DEMO_PORT)"
  sleep 9
  run ctl summary
  echo "--- the application log written inside the container lands in volume uw_logs; read it from the host side"
  run docker run --rm -v uw_logs:/l:ro alpine:3.21 sh -c 'tail -n 6 /l/uptimewatch.log'
  echo "--- demo-target (host process) request log"
  run tail -n 4 "$RUN/demo-target.log" || true
  ok "bidirectional host <-> container interaction works, state stored in volumes"
}

# ---- Level 3: docker compose ----
gen_secrets() {
  mkdir -p secrets host-logs
  [ -f secrets/db_password.txt ] || { head -c 18 /dev/urandom | base64 | tr -d '/+=\n' > secrets/db_password.txt; }
  [ -f secrets/db_root_password.txt ] || { head -c 18 /dev/urandom | base64 | tr -d '/+=\n' > secrets/db_root_password.txt; }
  chmod 644 secrets/*.txt 2>/dev/null || true
}
cmd_compose_up() {
  step "LEVEL 3 - docker compose up (api + MariaDB + phpMyAdmin + log-shipper)"
  docker rm -fv "$SOLO" >/dev/null 2>&1 || true   # free the memory/ports of level 2
  gen_secrets
  run docker compose config --quiet
  run docker compose up -d --build --wait
  run docker compose ps
  wait_http "$API_COMPOSE/healthz" 60
  curl -fsS "$API_COMPOSE/healthz"; echo
  ok "stack is up: API $API_COMPOSE , phpMyAdmin $PMA"
}
cmd_compose_test() {
  step "LEVEL 3 - verification of the multi-container deployment"
  ensure_venv; export API="$API_COMPOSE"
  echo "--- 1. API talks to MariaDB over the 'data' network (healthz reports db)"
  run curl -sS "$API/healthz"; echo
  echo "--- 2. networks and membership"
  run docker network ls --filter "name=uptimewatch" --format 'table {{.Name}}\t{{.Driver}}\t{{.Internal}}'
  for c in api db phpmyadmin logshipper; do
    printf '%-11s -> ' "$c"; docker inspect "uptimewatch-$c-1" --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'
  done
  echo "--- 3. the database port is NOT published on the host"
  run docker compose port db 3306 || true
  echo "--- 4. write data through the API, read it directly from MariaDB"
  echo "    (inside the api container 127.0.0.1:8080 is the API itself; 'phpmyadmin' is resolved by the compose DNS on the edge network)"
  run ctl add "compose-probe" "http://127.0.0.1:8080/healthz" 2
  run ctl add "phpmyadmin-via-dns" "http://phpmyadmin/" 3
  sleep 5
  run docker compose exec -T db sh -c 'mariadb -uuptime -p"$(cat /run/secrets/db_password)" uptimewatch -e "SELECT id,name,url,interval_sec FROM targets; SELECT COUNT(*) AS checks FROM checks;"'
  echo "--- 5. phpMyAdmin answers"
  printf 'phpMyAdmin HTTP %s\n' "$(curl -sS -o "$(winpath "$RUN")/pma.html" -w '%{http_code}' "$PMA/")"
  echo "--- 6. log sidecar: application log shipped to the host directory ./host-logs"
  sleep 2; run ls -la host-logs; run tail -n 3 host-logs/uptimewatch-shipped.log
  echo "--- 7. PERSISTENCE: docker compose down (volumes kept) -> up -> data is still there"
  run docker compose down
  run docker volume ls --filter "name=uptimewatch" --format '{{.Name}}'
  run docker compose up -d --wait
  wait_http "$API/healthz" 60
  run ctl list
  out=$(ctl list); grep -q compose-probe <<<"$out" || die "data lost after down/up"
  ok "all compose checks passed"
}
cmd_compose_down() { step "docker compose down"; run docker compose down; }
cmd_clean() {
  step "Remove everything created by this lab (containers, volumes, images, generated files)"
  stop_demo; docker rm -fv "$SOLO" >/dev/null 2>&1 || true
  docker compose down -v --remove-orphans 2>/dev/null || true
  docker volume rm -f uw_data uw_logs >/dev/null 2>&1 || true
  docker image rm -f "$IMAGE" >/dev/null 2>&1 || true
  rm -rf "$RUN" host-logs secrets
  ok "clean"
}
cmd_all() { cmd_doctor; cmd_test; cmd_local; cmd_build; cmd_container_run; cmd_persist_test; cmd_host_interact; cmd_compose_up; cmd_compose_test; ok "ALL LEVELS PASSED"; }

case "${1:-}" in
  doctor|test|local|build|container-run|persist-test|host-interact|compose-up|compose-test|compose-down|clean|all) f="${1//-/_}"; "cmd_$f" ;;
  *) sed -n '2,4p' "$0"; exit 1 ;;
esac
