#!/usr/bin/env bash
# Одна команда для расчётной части: Python-эксперименты + C++ тесты и демо.
#   ./run_all.sh              # без SITL
#   ./run_all.sh --with-sitl  # плюс сборка образа и полёт (долго)
set -euo pipefail

cd "$(dirname "$0")"

echo "== Python: валидация оценщика =="
python3 scripts/01_validate_synthetic.py

echo "== Python: реальный лог EuRoC =="
if [[ -f data/V1_01_easy/mav0/imu0/data.csv ]]; then
	python3 scripts/02_euroc_allan.py
else
	echo "нет data/V1_01_easy — пропуск"
fi

echo "== Python: гейтирование =="
python3 scripts/03_gating_mc.py

echo "== C++: тесты и демо =="
make -C cpp CXX="${CXX:-c++}" test
make -C cpp CXX="${CXX:-c++}" run

if [[ "${1:-}" == "--with-sitl" ]]; then
	echo "== SITL: сборка образа и полёт =="
	docker build -t px4-sitl:1.14.3 -f docker/Dockerfile docker/
	./scripts/px4/sitl_demo.sh --headless
fi

echo "готово: результаты в results/"
