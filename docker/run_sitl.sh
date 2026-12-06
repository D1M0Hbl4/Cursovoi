#!/usr/bin/env bash
# Запуск PX4 SITL + Gazebo в контейнере.
#
#   ./docker/run_sitl.sh              # с окном Gazebo
#   ./docker/run_sitl.sh --headless   # без графики, для скриптов
#   ./docker/run_sitl.sh --gpu        # пробросить /dev/dri (быстрее рендер)
#
# Остановить: docker rm -f px4-sitl

set -euo pipefail

IMAGE="${IMAGE:-px4-sitl:1.14.3}"
NAME="${NAME:-px4-sitl}"
XAUTH="${XAUTHORITY:-$HOME/.Xauthority}"

HEADLESS=0
GPU=0
for arg in "$@"; do
	case "$arg" in
		--headless) HEADLESS=1 ;;
		--gpu) GPU=1 ;;
		*) echo "неизвестный аргумент: $arg" >&2; exit 2 ;;
	esac
done

docker rm -f "$NAME" >/dev/null 2>&1 || true

args=(
	--name "$NAME"
	--net=host --ipc=host
	-e "PX4_SIM_MODEL=${PX4_SIM_MODEL:-gz_x500}"
	-e "HEADLESS=${HEADLESS}"
)

if [[ "$HEADLESS" == "0" ]]; then
	args+=(
		-e "DISPLAY=${DISPLAY:-:0}"
		-e "XAUTHORITY=/root/.Xauthority"
		-e "LIBGL_ALWAYS_SOFTWARE=$([[ "$GPU" == "1" ]] && echo 0 || echo 1)"
		-v "$XAUTH:/root/.Xauthority:ro"
		-v /tmp/.X11-unix:/tmp/.X11-unix
	)
fi

if [[ "$GPU" == "1" ]]; then
	args+=(--device /dev/dri)
fi

docker run -d "${args[@]}" "$IMAGE" sitl >/dev/null
echo "контейнер $NAME запущен, лог: docker logs -f $NAME"
