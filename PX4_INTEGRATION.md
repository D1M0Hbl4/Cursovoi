# Интеграция модуля в PX4

> Реализованный и проверенный в SITL патч для v1.14.3 —
> `docker/patch_ekf2_adapt.sh`. В этой версии пути отличаются от main:
> `src/modules/ekf2/EKF/gps_control.cpp` (без `aid_sources/`), параметры
> описаны в `EKF/module.yaml` и `src/modules/ekf2/parameters.c`, а не в
> `params_*.yaml`. Ниже — схема для актуального main.

Модуль не зависит от PX4: чистый C++17, без Eigen, без динамической памяти.
Это сделано намеренно — так его можно прогнать юнит-тестами на хосте и
перенести в прошивку без переделки.

## 1. Куда положить

```
src/lib/imu_quality/
├── chi2.hpp
├── running_stats.hpp
├── imu_noise_monitor.hpp
├── imu_noise_monitor.cpp
├── innovation_monitor.hpp
└── innovation_monitor.cpp
```

В `src/lib/CMakeLists.txt` (или в `src/lib/imu_quality/CMakeLists.txt`) добавить
`imu_noise_monitor.cpp` и `innovation_monitor.cpp` в сборку библиотеки,
подключить `PRIVATE imu_quality` там, где модуль используется.

## 2. Монитор шума IMU → процессный шум Q

Важно не перепутать: гироскоп и акселерометр в EKF2 не являются измерением,
они задают **процессный** шум (`EKF2_GYR_NOISE`, `EKF2_ACC_NOISE`), а не
матрицу R. Поэтому выход монитора — рекомендуемая плотность шума для Q.

Точка вызова — приём IMU в фильтре:

- `src/modules/ekf2/EKF/estimator_interface.cpp`, метод
  `EstimatorInterface::setIMUData(const imuSample &imu_sample)`.

Внутри приходят уже интегрированные `delta_ang` и `delta_vel`, поэтому
угловая скорость восстанавливается как `delta_ang / delta_ang_dt`. Если нужен
сырой поток без интегрирования, монитор лучше поставить в модуле `sensors`
на публикации `vehicle_imu`.

```cpp
// член класса EstimatorInterface
imu_quality::ImuNoiseMonitor _imu_noise_monitor;

// в setIMUData, после проверки dt
const imu_quality::Vec3 rate{imu_sample.delta_ang(0) / imu_sample.delta_ang_dt,
                             imu_sample.delta_ang(1) / imu_sample.delta_ang_dt,
                             imu_sample.delta_ang(2) / imu_sample.delta_ang_dt};
const imu_quality::Vec3 accel{imu_sample.delta_vel(0) / imu_sample.delta_vel_dt,
                              imu_sample.delta_vel(1) / imu_sample.delta_vel_dt,
                              imu_sample.delta_vel(2) / imu_sample.delta_vel_dt};
_imu_noise_monitor.update(rate, accel);

if (_imu_noise_monitor.quality().valid) {
    // раз в N секунд, не каждый отсчёт
    _params.ekf2_gyr_noise.set(_imu_noise_monitor.quality().suggested_gyro_noise);
}
```

Частоту обновления параметра задавать отдельным счётчиком (например, раз в
2 с): дёргать `param_set` на 200 Гц нельзя.

## 3. Гейт и адаптация R → шум измерений

Точки, где EKF2 уже применяет порог и шум измерения:

- `src/modules/ekf2/EKF/aid_sources/gnss/gps_control.cpp` —
  `_params.ekf2_gps_p_noise`, `_params.ekf2_gps_p_gate`,
  `_params.ekf2_gps_v_noise`, `_params.ekf2_gps_v_gate`
  (описания — `src/modules/ekf2/params_gnss.yaml`);
- `src/modules/ekf2/EKF/aid_sources/magnetometer/mag_control.cpp` —
  `_params.ekf2_mag_gate` (`params_magnetometer.yaml`);
- остальные источники — те же параметры с соответствующим префиксом,
  файлы `params_*.yaml` в `src/modules/ekf2/`.

Схема замены: вместо прямого использования `_params.*_noise` держать на
каждый источник `InnovationMonitor`, а решение о фьюжене принимать по его
результату.

```cpp
imu_quality::GateConfig gate_cfg;
gate_cfg.dof = 1;            // одна компонента измерения
gate_cfg.alpha = 1e-6F;      // эквивалент 5 sigma
gate_cfg.reset_after = 25;   // 2.5 с при 10 Гц

imu_quality::InnovationMonitor _gps_pos_monitor{sq(pos_noise), gate_cfg};

const auto result = _gps_pos_monitor.update(innovation, HPHt);
if (!result.accepted) {
    // штатный отказ от фьюза этого измерения
    return;
}
if (result.reset_requested) {
    // вызвать штатный reset-метод источника (семейство reset* в EKF);
    // конкретное имя сверить в текущей версии прошивки
    _gps_pos_monitor.clearReset();
}
const float r_used = result.r_hat;
```

`HPHt` — предсказанная дисперсия без R: в EKF2 это диагональный элемент
`P * H^T * H` для соответствующей компоненты инновации.

## 4. Параметры

Предлагаемые имена (по стилю PX4):

| параметр | тип | смысл |
|---|---|---|
| `EKF2_NOISE_ADAPT` | int32 (bool) | включить адаптацию R по инновациям |
| `EKF2_NOISE_TAU` | float, с | постоянная времени адаптации, `beta = dt / tau` |
| `EKF2_GATE_RESET_N` | int32 | число подряд отказов до запроса сброса |
| `EKF2_IMU_NOISE_ADAPT` | int32 (bool) | подстраивать `EKF2_GYR_NOISE` по монитору |

Значения по умолчанию должны повторять текущее поведение: адаптация выключена,
`EKF2_GATE_RESET_N = 0`.

## 5. Логирование и проверка

- В `EstimatorInnovations` уже есть `innovation_test_ratios` — по ним видно,
  как работает гейт; менять формат не нужно.
- Для `R_hat` добавить поле в существующий debug-топик или отдельный
  `ekf2_noise_status` (частота 1 Гц), иначе эксперимент нечем защищать.
- SITL-проверка: подать в GPS-инъекцию ступеньку смещения (или проиграть лог
  с `EKF2 replay`), сравнить число отбраковок и RMSE с baseline.

## 6. Порядок PR

1. `src/lib/imu_quality/` + юнит-тесты (этот комплект).
2. Подключение монитора IMU и параметр `EKF2_IMU_NOISE_ADAPT` (поведение по
   умолчанию не меняется).
3. Гейт с адаптацией R для одного источника (GPS) + параметры.
4. Логирование, SITL-отчёт, расширение на остальные источники.
