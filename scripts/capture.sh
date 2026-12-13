#!/usr/bin/env bash
# Re-runs every level from a clean state and stores the real console output into evidence/*.txt
set -Eeuo pipefail
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"; cd "$ROOT"; mkdir -p evidence
S="bash scripts/uptimewatch.sh"
clean_txt() { sed -E 's/\x1b\[[0-9;]*m//g; s/\r$//' | sed -E 's/Ihor/student/g; s#/c/Users/student/Miroslava#~/Miroslava#g; s#C:/Users/student/Miroslava#~/Miroslava#g' | grep -v -E '^#[0-9]+ sha256:|^ *#[0-9]+ [0-9.]+ *$'; }
cap() { local name=$1; shift; echo ">>> $name"; "$@" 2>&1 | clean_txt > "evidence/$name.txt"; }
$S clean >/dev/null 2>&1 || true
cap 00-doctor            $S doctor
cap 01-unit-tests        $S test
cap 02-level1-local      $S local
cap 03-docker-build      env BUILD_ARGS='--no-cache-filter build' $S build
sed -i -E '/━|Collecting|Downloading|Using cached|Requirement already|Obtaining|Preparing metadata|Getting requirements|Installing build|Building wheel|Created wheel|Stored in|^#[0-9]+ [0-9.]+ *$/d' evidence/03-docker-build.txt
cap 04-level2-container  $S container-run
cap 05-level2-persist    $S persist-test
cap 06-level2-host       $S host-interact
cap 07-level3-up         $S compose-up
cap 08-level3-test       $S compose-test
{ echo '$ docker compose ps'; docker compose ps; echo; echo '$ docker images (lab)'; docker image ls uptimewatch:local; docker image ls mariadb:11; docker image ls phpmyadmin:5-apache; echo; echo '$ docker volume ls'; docker volume ls --filter name=uptimewatch --filter name=uw_; echo; echo '$ docker stats --no-stream'; docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}' | grep -E 'NAME|uptimewatch'; } 2>&1 | clean_txt > evidence/09-overview.txt
echo "done"
