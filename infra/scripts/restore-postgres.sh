#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 ]]; then
  printf 'Usage: %s BACKUP.dump.age\n' "$0" >&2
  exit 2
fi

: "${AGE_IDENTITY_FILE:?Set AGE_IDENTITY_FILE to the private age identity file}"
command -v age >/dev/null
command -v sha256sum >/dev/null
command -v docker >/dev/null

backup_path="$1"
backup_dir="$(dirname -- "$backup_path")"
backup_name="$(basename -- "$backup_path")"
if [[ ! -f "$backup_path" || ! -f "${backup_path}.sha256" ]]; then
  printf 'Backup or checksum file not found.\n' >&2
  exit 1
fi
(cd "$backup_dir" && sha256sum --check "${backup_name}.sha256")

read -r -p "New isolated database name (must start referbridge_restore_): " target
if [[ ! "$target" =~ ^referbridge_restore_[a-zA-Z0-9_]+$ ]]; then
  printf 'Refusing restore: target must be a new referbridge_restore_* database.\n' >&2
  exit 2
fi

docker compose exec -T postgres sh -c \
  'createdb --username "$POSTGRES_USER" "$1"' sh "$target"
age --decrypt --identity "$AGE_IDENTITY_FILE" "$backup_path" \
  | docker compose exec -T postgres sh -c \
    'pg_restore --exit-on-error --no-owner --no-acl --username "$POSTGRES_USER" --dbname "$1"' \
    sh "$target"

printf 'Restore completed in isolated database: %s\n' "$target"
