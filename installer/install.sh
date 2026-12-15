#!/usr/bin/env bash
# Invoked from an exact, verified Git checkout by MartVi-Setup.
set -Eeuo pipefail
cd "$(dirname "$0")/.."
revision=$(git rev-parse HEAD)
base=/var/lib/martvi-private-demo
network=martvi-private-demo
prefix=martvi-private
install -d -m 700 "$base"
exec 9>"$base/install.lock"
flock -n 9 || { echo 'Một phiên cài đặt khác đang chạy.'; exit 1; }
services=(warehouse bi pos)
paths=(warehouse-web sialite-bi-web retail-pos-web)
ports=(18020 15173 15174)
health=(/api/health/ /api/health/ /api/health)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
prepare() {
  local context=$1
  mkdir -p "$context/.martvi"
  cp installer/start.sh installer/serve.py "$context/.martvi/"
  if [[ -f "$context/version.json" ]]; then cp "$context/version.json" "$context/.martvi/"; fi
  cat >"$context/.dockerignore" <<'IGNORE'
**/.git
**/.env*
**/*.db*
**/*.sqlite*
**/node_modules
**/dist
**/__pycache__
**/.venv
**/android
**/*.apk
**/releases
**/*.exe
IGNORE
}

secret() { openssl rand -hex 24; }
if [[ ! -e $base/keys ]]; then
  (umask 077
   printf 'JWT=%s\nSECRET=%s\nDJANGO=%s\nSYNC=%s\nWH=%s\n' "$(secret)" "$(secret)" "$(secret)" "$(secret)" "$(secret)" > "$work/keys"
   install -m 600 "$work/keys" "$base/keys")
fi
source "$base/keys"
: "${JWT:?}" "${SECRET:?}" "${DJANGO:?}" "${SYNC:?}" "${WH:?}"
umask 077
cat > "$work/warehouse.env" <<EOF
DJANGO_SECRET_KEY=$DJANGO
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,warehouse
DJANGO_DEBUG=0
WAREHOUSE_SYNC_PASSWORD=$WH
EOF
cat > "$work/bi.env" <<EOF
SECRET_KEY=$SECRET
TEAMMATE_WEBHOOK_SECRET=$SYNC
DATABASE_URL=sqlite:////data/bi.db
WAREHOUSE_API_URL=http://warehouse:8000
WAREHOUSE_SYNC_USER=demo-kho
WAREHOUSE_SYNC_PASSWORD=$WH
EOF
cat > "$work/pos.env" <<EOF
JWT_SECRET=$JWT
DATABASE_URL=sqlite:////data/pos.db
SIALITE_SYNC_URL=http://bi:8000/api/admin/sync-store-account/
SIALITE_SYNC_SECRET=$SYNC
WAREHOUSE_API_URL=http://warehouse:8000
WAREHOUSE_SYNC_USER=demo-kho
WAREHOUSE_SYNC_PASSWORD=$WH
EOF
umask 022
for i in 0 1 2; do
  name=$prefix-${services[i]}
  if docker container inspect "$name" >/dev/null 2>&1; then
    [[ $(docker inspect -f '{{index .Config.Labels "martvi.demo"}}' "$name") == "$revision" ]] || {
      echo "Đã có $name khác phiên bản. Dừng để bảo toàn dữ liệu."; exit 1; }
  else
    if ss -H -lnt "sport = :${ports[i]}" | grep -q .; then
      echo "Cổng ${ports[i]} đang được dùng."; exit 1
    fi
  fi
done
if ! docker network inspect "$network" >/dev/null 2>&1; then
  docker network create --label martvi.private=yes "$network" >/dev/null
fi
[[ $(docker network inspect -f '{{index .Labels "martvi.private"}}' "$network") == yes ]]
for i in 0 1 2; do
  service=${services[i]}
  name=$prefix-$service
  if docker container inspect "$name" >/dev/null 2>&1; then
    docker start "$name" >/dev/null
  else
    folder=${paths[i]}
    echo "[$((i+1))/3] Đang dựng $service. Lần đầu có thể mất vài phút."
    git archive HEAD "$folder" ':(exclude)*.db*' ':(exclude)*.sqlite*' ':(exclude)**/.env*' | tar -x -C "$work"
    prepare "$work/$folder"
    front=frontend
    if [[ $service == bi ]]; then front=.; fi
    docker build -f "$PWD/installer/Dockerfile" -t "$name:$revision" --build-arg FRONT="$front" "$work/$folder"
    docker run -d --name "$name" --restart unless-stopped --label "martvi.demo=$revision" \
      --network "$network" --network-alias "$service" -p "127.0.0.1:${ports[i]}:8000" \
      --env-file "$work/$service.env" -e "SERVICE=$service" -v "$base/$service:/data" "$name:$revision" >/dev/null
  fi
  url=http://127.0.0.1:${ports[i]}
  echo "Đang kiểm tra $service ..."
  ok=no
  for _ in {1..120}; do
    if curl -fs --max-time 4 "$url${health[i]}" -o /dev/null && curl -fs --max-time 4 "$url/" -o /dev/null; then ok=yes; break; fi
    sleep 2
  done
  if [[ $ok != yes ]]; then echo "Không thể khởi động $service. Kiểm tra sudo docker logs $name"; exit 1; fi
done
printf '%s\n' "$revision" > "$base/version"
printf 'Kho: demo-kho  |  Mật khẩu riêng: %s\n' "$WH"
owner=$(git show HEAD:retail-pos-web/backend/app/seed.py | sed -n '/username="admin",/,/role="ADMIN",/s/.*email="\([^"]*\)".*/\1/p')
printf 'Bán hàng (Chủ cửa hàng): %s / admin123\n' "$owner"
echo 'Phân tích (Quản trị hệ thống): admin01@sialite-retail.vn / SIALite@2026'
