#!/usr/bin/env bash
# Патч PX4 v1.14.3 для темы 1.1:
#   1) адаптация шума GPS-позиции в EKF2 по факту отбраковки инноваций;
#   2) параметр SIM_GPS_NOISE — инъекция шума в имитатор GPS.
#
# Запускать ВНУТРИ контейнера с исходниками PX4 (/px4).
# Проверено на px4io/px4-dev-simulation-jammy + PX4 v1.14.3.

set -euo pipefail

PX4_DIR="${PX4_DIR:-/px4}"

python3 - "$PX4_DIR" <<'PY'
import pathlib
import sys

root = pathlib.Path(sys.argv[1])


def patch(path: pathlib.Path, old: str, new: str) -> None:
    text = path.read_text()
    if new in text:
        print(f"уже пропатчено: {path.name}")
        return
    if old not in text:
        raise SystemExit(f"не найден фрагмент в {path}")
    path.write_text(text.replace(old, new, 1))
    print(f"пропатчено: {path.relative_to(root)}")


# --- 1. параметр SIM_GPS_NOISE -------------------------------------------------
params = root / "src/modules/simulation/sensor_gps_sim/parameters.c"
patch(params,
      "PARAM_DEFINE_INT32(SIM_GPS_USED, 10);",
      """PARAM_DEFINE_INT32(SIM_GPS_USED, 10);

/**
 * Simulated GPS position noise
 *
 * Standard deviation of Gaussian noise added to the simulated GPS position.
 *
 * @unit m
 * @min 0
 * @max 50
 * @decimal 2
 * @group Simulator
 */
PARAM_DEFINE_FLOAT(SIM_GPS_NOISE, 0.0f);""")

# --- 2. член с параметром в модуле --------------------------------------------
hpp = root / "src/modules/simulation/sensor_gps_sim/SensorGpsSim.hpp"
patch(hpp,
      """	DEFINE_PARAMETERS(
		(ParamInt<px4::params::SIM_GPS_USED>) _sim_gps_used
	)""",
      """	DEFINE_PARAMETERS(
		(ParamInt<px4::params::SIM_GPS_USED>) _sim_gps_used,
		(ParamFloat<px4::params::SIM_GPS_NOISE>) _sim_gps_noise
	)""")

# --- 3. инъекция шума перед публикацией ---------------------------------------
cpp = root / "src/modules/simulation/sensor_gps_sim/SensorGpsSim.cpp"
patch(cpp,
      "		sensor_gps.lat = roundf(latitude * 1e7); // Latitude in 1E-7 degrees",
      """		const float gps_noise = _sim_gps_noise.get();

		if (gps_noise > 0.f) {
			// шум задаётся в метрах; переводим в градусы на широте аппарата
			const double dn = static_cast<double>(generate_wgn()) * static_cast<double>(gps_noise);
			const double de = static_cast<double>(generate_wgn()) * static_cast<double>(gps_noise);
			const double dd = static_cast<double>(generate_wgn()) * static_cast<double>(gps_noise);
			const double lat_rad = static_cast<double>(latitude) * M_PI / 180.0;
			latitude += static_cast<decltype(latitude)>(dn / 111320.0);
			longitude += static_cast<decltype(longitude)>(de / (111320.0 * cos(lat_rad)));
			altitude += static_cast<decltype(altitude)>(dd);
		}

		sensor_gps.lat = roundf(latitude * 1e7); // Latitude in 1E-7 degrees""")

# --- 4. состояние адаптации в EKF ---------------------------------------------
base = root / "src/modules/ekf2/EKF/estimator_interface.h"
patch(base,
      "	parameters _params{};",
      """	parameters _params{};

	// адаптация шума GPS-позиции по инновациям (тема 1.1)
	float _gps_pos_noise_scale{1.0f};""")

# --- 5. использование и обновление масштаба -----------------------------------
gps = root / "src/modules/ekf2/EKF/gps_control.cpp"
patch(gps,
      "		float pos_noise = math::max(gps_sample.hacc, _params.gps_pos_noise);",
      "		float pos_noise = math::max(gps_sample.hacc, _params.gps_pos_noise * _gps_pos_noise_scale);")

patch(gps,
      """		_aid_src_gnss_pos.fusion_enabled = (_params.gnss_ctrl & GnssCtrl::HPOS);""",
      """		_aid_src_gnss_pos.fusion_enabled = (_params.gnss_ctrl & GnssCtrl::HPOS);

		// Адаптация R: пока инновации GPS-позиции отбраковываются, шум измерения
		// растёт; при устойчивом приёме медленно возвращается к номиналу.
		if (_aid_src_gnss_pos.fusion_enabled) {
			if (_aid_src_gnss_pos.innovation_rejected) {
				_gps_pos_noise_scale = math::constrain(_gps_pos_noise_scale * 1.05f, 1.f, 100.f);

			} else {
				_gps_pos_noise_scale = math::max(_gps_pos_noise_scale * 0.9999f, 1.f);
			}
		}""")
PY

echo "патч применён"
