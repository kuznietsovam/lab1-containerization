# uptimewatch — ЛР №1 «Контейнеризація» (Python + Flask)

REST-сервіс моніторингу доступності HTTP-ресурсів: цілі (targets) і результати перевірок (checks) зберігаються в SQL-базі.

| Рівень | Що демонструє | Команда |
|---|---|---|
| 1 | запуск власного REST-додатка на хості (SQLite) | `bash scripts/uptimewatch.sh local` |
| 2 | Docker-образ (multi-stage, pytest під час збирання), контейнер, обов'язковий volume, взаємодія хост ↔ контейнер | `build`, `container-run`, `persist-test`, `host-interact` |
| 3 | `docker-compose.yml`: API + MariaDB + phpMyAdmin + logshipper, дві мережі, volume для БД і логів | `compose-up`, `compose-test`, `compose-down` |

Усе разом: `bash scripts/uptimewatch.sh all`; прибрати все створене: `bash scripts/uptimewatch.sh clean`.
Потрібні: Docker (+ Compose v2), Python 3.10+, curl, bash. Тести: `bash scripts/uptimewatch.sh test`.

* `uptimewatch/` — Flask-додаток (`api.py`, `db.py`, `checker.py`, `config.py`, `logs.py`, `static/`)
* `uptimectl.py` — клієнт командного рядка та демонстраційна «служба хоста»
* `scripts/` — bash-скрипт, `capture.sh` (збір доказів), `shots.py` (знімки екрана)
* `evidence/` — реальний вивід команд і знімки; `report/` — звіт (PDF + DOCX)

Паролі БД генеруються в `secrets/` (у git не потрапляють).
