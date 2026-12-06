#!/usr/bin/env bash
set -euo pipefail

: "${PX4_DIR:=/px4}"
: "${PX4_SIM_MODEL:=gz_x500}"

cd "${PX4_DIR}"

case "${1:-sitl}" in
	sitl)
		shift || true
		exec make px4_sitl "${PX4_SIM_MODEL}" "$@"
		;;
	shell)
		exec bash
		;;
	*)
		exec "$@"
		;;
esac
