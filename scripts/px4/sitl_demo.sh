#!/usr/bin/env bash
# Полный сценарий: поднять SITL, записать видео, пролететь маршрут,
# забрать лог и построить графики инноваций.
#
#   ./scripts/px4/sitl_demo.sh --record
#   ./scripts/px4/sitl_demo.sh --headless      # без окна и без видео
#
# Результаты: results/sitl/video.mp4, results/sitl/logs/*.ulg,
#             results/figures/sitl_innovations.png

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
NAME="${NAME:-px4-sitl}"
IMAGE="${IMAGE:-px4-sitl:1.14.3}"
OUT="$ROOT/results/sitl"
RECORD=0
HEADLESS=0
DURATION=50

for arg in "$@"; do
	case "$arg" in
		--record) RECORD=1 ;;
		--headless) HEADLESS=1 ;;
		*) echo "неизвестный аргумент: $arg" >&2; exit 2 ;;
	esac
done

mkdir -p "$OUT/logs"

docker rm -f "$NAME" >/dev/null 2>&1 || true

run_args=(--name "$NAME" --net=host --ipc=host -e "PX4_SIM_MODEL=gz_x500")
if [[ "$HEADLESS" == "1" ]]; then
	run_args+=(-e HEADLESS=1)
else
	run_args+=(
		-e "DISPLAY=${DISPLAY:-:0}"
		-e XAUTHORITY=/root/.Xauthority
		-e LIBGL_ALWAYS_SOFTWARE=1
		-v "${XAUTHORITY:-$HOME/.Xauthority}:/root/.Xauthority:ro"
		-v /tmp/.X11-unix:/tmp/.X11-unix
	)
fi

echo "запускаю контейнер"
docker run -d "${run_args[@]}" "$IMAGE" sitl >/dev/null

cleanup() {
	if [[ "${KEEP:-0}" != "1" ]]; then
		docker rm -f "$NAME" >/dev/null 2>&1 || true
	fi
}
trap cleanup EXIT

LOG="$OUT/px4.log"
echo "жду готовности PX4"
ready=0
for _ in $(seq 1 90); do
	docker logs "$NAME" > "$LOG" 2>&1 || true
	if grep -q "Ready for takeoff" "$LOG"; then
		ready=1
		break
	fi
	sleep 2
done

if [[ "$ready" != "1" ]]; then
	echo "PX4 не поднялся, последние строки лога:" >&2
	tail -20 "$LOG" >&2
	exit 1
fi
echo "PX4 готов"

ffmpeg_pid=""
if [[ "$RECORD" == "1" && "$HEADLESS" == "0" ]]; then
	echo "пишу видео ${DURATION} с"
	ffmpeg -hide_banner -loglevel error -y \
		-f x11grab -framerate 25 -i "${DISPLAY:-:0}" \
		-t "$DURATION" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
		"$OUT/video.mp4" &
	ffmpeg_pid=$!
	sleep 2
fi

echo "полёт"
python3 "$ROOT/scripts/px4/fly_mission.py" --url udpin:0.0.0.0:14550 || true

if [[ -n "$ffmpeg_pid" ]]; then
	wait "$ffmpeg_pid" || true
	echo "видео: $OUT/video.mp4"
fi

docker cp "$NAME:/px4/build/px4_sitl_default/rootfs/log/." "$OUT/logs/" 2>/dev/null || true
find "$OUT/logs" -name "*.ulg" -printf "%TY-%Tm-%Td %TH:%TM  %p\n" 2>/dev/null | sort | tail -3

latest="$(find "$OUT/logs" -name "*.ulg" -printf "%T@ %p\n" 2>/dev/null | sort -n | tail -1 | cut -d" " -f2- || true)"
if [[ -n "$latest" ]]; then
	python3 "$ROOT/scripts/px4/plot_innovations.py" "$latest" --out "$ROOT/results/figures"
else
	echo "лог .ulg не найден" >&2
fi
