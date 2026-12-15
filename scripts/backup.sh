# Backups: database + attachments (filestore)
#   (no arguments)     daily scheduled backup
#   now                one backup right away
#   restore <file>     restore a .tar.gz or .tar.gz.gpg backup (stop the odoo service first)
set -u

load() {
    until [ -f /shared/backup.env ]; do sleep 10; done
    . /shared/backup.env
}

gpg_run() {
    printf '%s' "$BACKUP_PASSPHRASE" | gpg --batch --yes --quiet --no-symkey-cache \
        --pinentry-mode loopback --passphrase-fd 0 "$@"
}

prune() {
    find "$1" -maxdepth 1 -name "${DB_NAME}_*.tar.gz*" -mtime +"$KEEP_DAYS" -delete
}

copy_backup() {
    [ -n "${BACKUP_COPY_DIR:-}" ] || return 0
    name=$(basename "$1")
    if [ -n "${BACKUP_PASSPHRASE:-}" ]; then
        target="/backups-copy/$name.gpg"
        gpg_run --symmetric --cipher-algo AES256 -o "$target.part" "$1" || return 1
    else
        echo "WARNING: BACKUP_PASSPHRASE is empty, the copy is NOT encrypted" >&2
        target="/backups-copy/$name"
        cp "$1" "$target.part" || return 1
    fi
    mv "$target.part" "$target" || return 1
    echo "Copy created: $BACKUP_COPY_DIR/$(basename "$target")"
    prune /backups-copy
}

do_backup() {
    stamp=$(date -u +%Y%m%d_%H%M%S)
    tmp=$(mktemp -d)
    out="/backups/${DB_NAME}_${stamp}.tar.gz"
    mkdir -p "$tmp/filestore"
    if pg_dump -Fc -f "$tmp/db.dump" "$DB_NAME"; then
        [ -d "/var/lib/odoo/filestore/$DB_NAME" ] && cp -a "/var/lib/odoo/filestore/$DB_NAME/." "$tmp/filestore/"
        if tar -czf "$out.part" -C "$tmp" db.dump filestore; then
            mv "$out.part" "$out"
            # on Linux, give the file to the owner of the backups folder instead of root
            chown --reference=/backups "$out" 2>/dev/null
            echo "Backup created: $out"
            prune /backups
            rm -rf "$tmp"
            copy_backup "$out" || { echo "ERROR: the second copy failed" >&2; return 1; }
            return 0
        fi
    fi
    echo "ERROR: the backup failed" >&2
    rm -rf "$tmp" "$out.part"
    return 1
}

do_restore() {
    file="$1"
    [ -f "$file" ] || { echo "File not found: $file" >&2; exit 1; }
    tmp=$(mktemp -d)
    case "$file" in
        *.gpg)
            [ -n "${BACKUP_PASSPHRASE:-}" ] || { echo "Set BACKUP_PASSPHRASE to decrypt" >&2; exit 1; }
            gpg_run -o "$tmp/backup.tar.gz" --decrypt "$file" || exit 1
            file="$tmp/backup.tar.gz"
            ;;
    esac
    # validate the archive before touching the current database
    tar -xzf "$file" -C "$tmp" && [ -f "$tmp/db.dump" ] || { echo "Invalid backup file" >&2; exit 1; }
    dropdb --if-exists --force "$DB_NAME" && createdb "$DB_NAME" || exit 1
    pg_restore --no-owner -d "$DB_NAME" "$tmp/db.dump" || exit 1
    rm -rf "/var/lib/odoo/filestore/$DB_NAME"
    mkdir -p "/var/lib/odoo/filestore/$DB_NAME"
    cp -a "$tmp/filestore/." "/var/lib/odoo/filestore/$DB_NAME/"
    chown -R --reference=/var/lib/odoo /var/lib/odoo/filestore
    rm -rf "$tmp"
    echo "Restore finished."
}

load
case "${1:-loop}" in
    now) do_backup ;;
    restore) do_restore "${2:?missing file name}" ;;
    *)
        last=""
        while true; do
            . /shared/backup.env
            today=$(date -u +%Y%m%d)
            hour=$(date -u +%H)
            if [ "$ENABLED" = "1" ] && [ "${hour#0}" -eq "$HOUR_UTC" ] && [ "$last" != "$today" ]; then
                do_backup && last=$today
            fi
            sleep 600
        done
        ;;
esac
