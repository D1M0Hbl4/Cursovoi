# SITL: сборка, полёт, запись

## Что собрано

- образ `px4-sitl:1.14.3` (7.9 ГБ) на базе `px4io/px4-dev-simulation-jammy`:
  gcc 11, cmake, ninja, Gazebo Garden 7.7;
- внутри PX4 `v1.14.3`, собран `make px4_sitl`, бинарник
  `/px4/build/px4_sitl_default/bin/px4`;
- сборка занимает ~20 минут, запуск — секунды.

Особенность сборки: shallow-клон PX4 не содержит тегов NuttX, а генератор
версии берёт последний тег и падает на пустом списке. Для SITL исходники
NuttX не нужны, поэтому в Dockerfile удалён `.git` этого подмодуля.

## Команды

```bash
# сборка образа (один раз)
docker build -t px4-sitl:1.14.3 -f docker/Dockerfile docker/

# запуск с окном Gazebo
./docker/run_sitl.sh

# без графики (для скриптов)
./docker/run_sitl.sh --headless

# полный сценарий: запуск, запись видео, полёт, разбор лога
./scripts/px4/sitl_demo.sh --record
```

Полёт задаётся `scripts/px4/fly_mission.py`: OFFBOARD, взлёт на 2.5 м,
квадрат 3×3 м, посадка, около 40 с. Параметры можно менять на месте:

```bash
python3 scripts/px4/fly_mission.py \
    --param EKF2_GPS_P_GATE=1.0 \
    --inject SIM_BARO_OFF_P=2.0@12
```

`--param` применяется до полёта, `--inject` — через указанное число секунд.

## Что получено

| файл | что это |
|---|---|
| `results/sitl/video.mp4` | полёт в Gazebo, 1200×1000, 25 fps, 55 с |
| `results/sitl/video_gate1.mp4` | тот же маршрут с `EKF2_GPS_P_GATE=1.0` |
| `results/sitl/video_noise.mp4` | с занижённым `EKF2_GPS_P_NOISE` |
| `results/sitl/video_fault.mp4` | со ступенькой барометра на 12-й секунде |
| `results/sitl/video_fixed_R.mp4` | шум GPS 5 м, фиксированная R |
| `results/sitl/video_adaptive_R.mp4` | тот же сценарий, адаптивная R |
| `results/sitl/video_comparison.mp4` | side-by-side с подписями, 40 с |
| `results/sitl/logs/2026-12-05/*.ulg` | логи PX4 всех прогонов |
| `results/figures/*_innovations.png` | отношения инноваций к порогу |

## Что показали прогоны

1. **Идеальный SITL не нагружает гейт.** Отношение инновации к порогу для GPS
   составляет 0.02–0.03 при штатном пороге 5σ. Даже при `EKF2_GPS_P_GATE=1.0`
   максимум поднимается до ~0.5 — отбраковок нет.
2. **Причина — модель шума, а не настройка.** В `gps_control.cpp` шум
   измерения берётся как `max(hacc, EKF2_GPS_P_NOISE)`, а в SITL GPS
   синтезируется из ground truth с большим `hacc`. Поэтому занижение
   `EKF2_GPS_P_NOISE` до 0.01 ничего не меняет: доминирует `hacc`.
3. **Баро не гейтируется этим механизмом.** Ступенька `SIM_BARO_OFF_P=2` гПа
   (≈17 м) не даёт ненулевого `baro_vpos` test ratio: в v1.14 для баро
   работает оценка смещения, а не χ²-гейт.

Вывод: SITL закрывает требование «видеозапись полёта и лог EKF2», но не даёт
сценария отказа для гейта. Количественная проверка гейта остаётся за
Python/C++ частью (Монте-Карло и юнит-тесты), где отказ вводится напрямую.
Чтобы увидеть гейт в SITL, нужен инжектор в `sensor_gps_sim` (патч модуля)
или HITL с реальным приёмником.

## Интеграция в EKF2

Патч `docker/patch_ekf2_adapt.sh` вносит в прошивку две вещи:

- `SIM_GPS_NOISE` — гауссов шум GPS-позиции в метрах (только для симулятора);
- адаптацию шума GPS в EKF2: пока инновации позиции отбраковываются, масштаб
  `_gps_pos_noise_scale` растёт на 5% за такт, при устойчивом приёме медленно
  (0.01% за такт) возвращается к единице; предел 1..100.

Собраны два образа: `px4-sitl:fault` (только инъекция) и `px4-sitl:adapt2`
(инъекция + адаптация). Для чистого baseline служит `px4-sitl:1.14.3`.

**Сценарий.** Одинаковый полёт по квадрату; на 12-й секунде включается
`SIM_GPS_NOISE=5` (шум 5 м при заявленном `hacc` порядка метра).

| прогон | отбраковано GPS | RMSE гориз. | RMSE верт. |
|---|---|---|---|
| фиксированная R | 25.9% | 2.52 м | 2.09 м |
| адаптивная R | 4.6% | 0.67 м | 1.09 м |

Ошибка считается относительно `vehicle_local_position_groundtruth`,
график — `results/figures/sitl_gt_compare.png`, скрипт —
`scripts/px4/compare_gt.py`.

Воспроизведение:

```bash
docker run -d --name px4 --net=host -e HEADLESS=1 px4-sitl:fault
sleep 45
python3 scripts/px4/fly_mission.py --param SIM_GPS_NOISE=0 --inject SIM_GPS_NOISE=5.0@12
docker cp px4:/px4/build/px4_sitl_default/rootfs/log/. results/sitl/logs/
docker rm -f px4
```

## Ограничения

- GUI требует X11 и `XAUTHORITY`; Wayland не проверялся.
- Без `/dev/dri` Gazebo рендерит программно: медленно, но работает.
- Образ большой (7.9 ГБ) и содержит исходники PX4 целиком.
