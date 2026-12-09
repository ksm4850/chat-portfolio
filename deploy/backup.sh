#!/bin/sh
# DB 덤프와 포트폴리오 이미지·동영상을 백업하고 14일 지난 것은 지운다. 저장소 루트에서 실행한다(cron 은 docs/deploy.md).
set -eu

DEST="${BACKUP_DIR:-/var/backups/portfolio}"
KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
STAMP="$(date +%Y%m%d-%H%M)"
COMPOSE="docker compose -f deploy/docker-compose.yml --env-file deploy/.env"

mkdir -p "$DEST"
$COMPOSE exec -T postgres pg_dump -U app -d app --format=custom > "$DEST/db-$STAMP.dump"
# md·카탈로그는 DB 덤프에 있다. 이미지·동영상은 서버 디스크에만 있다.
tar -czf "$DEST/content-$STAMP.tar.gz" content/portfolio/medias

find "$DEST" -type f -mtime +"$KEEP_DAYS" -delete
echo "백업 완료: $DEST (db-$STAMP.dump, content-$STAMP.tar.gz)"
