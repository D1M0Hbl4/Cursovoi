#pragma once

/**
 * Монитор качества потока IMU.
 *
 * Считает по каждому каналу среднее, дисперсию, робастную sigma, плотность
 * шума (sigma / sqrt(fs)), число выбросов и насыщений, а также детектор
 * залипания (серия одинаковых отсчётов).
 *
 * Результат — рекомендуемая плотность шума для Q фильтра и флаг здоровья
 * сенсора. Монитор ничего не знает про EKF и не аллоцирует память.
 */

#include <cstdint>

#include "imu_quality/running_stats.hpp"

namespace imu_quality {

struct Vec3 {
	float x{0.0F};
	float y{0.0F};
	float z{0.0F};
};

struct MonitorConfig {
	float sample_rate_hz{200.0F};
	float window_s{2.0F};
	float spike_sigma{6.0F};
	float stuck_eps{1e-6F};
	std::uint32_t stuck_samples{200};
	float gyro_limit{35.0F};
	float accel_limit{160.0F};
	float nominal_gyro_noise{1.7e-4F};
	float nominal_accel_noise{2.0e-3F};
	float noise_min_factor{0.1F};
	float noise_max_factor{10.0F};
	std::uint32_t warmup_samples{20};
};

struct AxisQuality {
	float mean{0.0F};
	float sigma{0.0F};
	float robust_sigma{0.0F};
	float density{0.0F};
	std::uint32_t spikes{0};
	std::uint32_t saturated{0};
	bool stuck{false};
	bool healthy{false};
};

struct ImuQuality {
	AxisQuality gyro[3];
	AxisQuality accel[3];
	float suggested_gyro_noise{0.0F};
	float suggested_accel_noise{0.0F};
	std::uint32_t spikes_total{0};
	std::uint32_t saturated_total{0};
	bool gyro_stuck{false};
	bool accel_stuck{false};
	bool valid{false};
};

class ImuNoiseMonitor {
public:
	explicit ImuNoiseMonitor(const MonitorConfig &config = MonitorConfig{});

	void update(const Vec3 &gyro, const Vec3 &accel);
	void reset();

	ImuQuality quality() const;
	const MonitorConfig &config() const { return _config; }

private:
	struct Channel {
		RunningStats stats{};
		float last{0.0F};
		std::uint32_t stuck_run{0};
		std::uint32_t spikes{0};
		std::uint32_t saturated{0};
		bool stuck{false};
		bool last_saturated{false};
	};

	void updateChannel(Channel &channel, float value, float limit);

	MonitorConfig _config;
	float _alpha{0.0F};
	float _sigma_floor{1e-6F};
	Channel _gyro[3];
	Channel _accel[3];
	std::uint64_t _samples{0};
};

} // namespace imu_quality
