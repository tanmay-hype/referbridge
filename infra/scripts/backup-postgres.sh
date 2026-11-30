#!/usr/bin/env bash
set -euo pipefail

: "${AGE_RECIPIENT:?Set AGE_RECIPIENT to a public age recipient}"
command -v age >/dev/null
command -v sha256sum >/dev/null
command -v docker >/dev/null

backup_dir="${BACKUP_DIR:-./backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
backup_path="${backup_dir%/}/referbridge-${timestamp}.dump.age"
temporary_path="${backup_path}.tmp"

mkdir -p "$backup_dir"
chmod 700 "$backup_dir"
if [[ -e "$backup_path" || -e "$temporary_path" || -e "${backup_path}.sha256" ]]; then
  printf 'Backup already exists for this timestamp: %s\n' "$backup_path" >&2
  exit 1
fi
trap 'rm -f "$temporary_path"' EXIT

docker compose exec -T postgres \
  sh -c 'pg_dump --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --format=custom' \
  | age --encrypt --recipient "$AGE_RECIPIENT" --output "$temporary_path"

mv "$temporary_path" "$backup_path"
backup_name="${backup_path##*/}"
(cd "$backup_dir" && sha256sum "$backup_name") > "${backup_path}.sha256"
chmod 600 "$backup_path" "${backup_path}.sha256"
printf 'Encrypted database backup written: %s\n' "$backup_path"
