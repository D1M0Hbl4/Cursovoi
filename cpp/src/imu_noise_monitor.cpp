#include "imu_quality/imu_noise_monitor.hpp"

#include <algorithm>
#include <cmath>

namespace imu_quality {
namespace {

float median3(float a, float b, float c)
{
	return std::max(std::min(a, b), std::min(std::max(a, b), c));
}

float clampf(float value, float low, float high)
{
	return std::max(low, std::min(value, high));
}

} // namespace

ImuNoiseMonitor::ImuNoiseMonitor(const MonitorConfig &config) : _config(config)
{
	if (_config.sample_rate_hz <= 0.0F) {
		_config.sample_rate_hz = 200.0F;
	}
	const float window_samples = _config.sample_rate_hz * _config.window_s;
	_alpha = window_samples > 1.0F ? 1.0F / window_samples : 1.0F;

	for (auto &channel : _gyro) {
		channel.stats = RunningStats(_alpha);
	}
	for (auto &channel : _accel) {
		channel.stats = RunningStats(_alpha);
	}
}

void ImuNoiseMonitor::reset()
{
	for (auto &channel : _gyro) {
		channel = Channel{};
		channel.stats = RunningStats(_alpha);
	}
	for (auto &channel : _accel) {
		channel = Channel{};
		channel.stats = RunningStats(_alpha);
	}
	_samples = 0;
}

void ImuNoiseMonitor::updateChannel(Channel &channel, float value, float limit)
{
	if (!std::isfinite(value)) {
		++channel.saturated;
		channel.last_saturated = true;
		return;
	}

	channel.last_saturated = std::fabs(value) >= limit;
	if (channel.last_saturated) {
		++channel.saturated;
	}

	if (channel.stats.count() >= _config.warmup_samples) {
		const float sigma = std::max(channel.stats.sigma(), _sigma_floor);
		if (std::fabs(value - channel.stats.mean()) > _config.spike_sigma * sigma) {
			++channel.spikes;
		}
	}

	if (channel.stats.count() > 0 && std::fabs(value - channel.last) <= _config.stuck_eps) {
		++channel.stuck_run;
		if (channel.stuck_run >= _config.stuck_samples) {
			channel.stuck = true;
		}
	} else {
		channel.stuck_run = 0;
		channel.stuck = false;
	}

	channel.last = value;
	channel.stats.add(value);
}

void ImuNoiseMonitor::update(const Vec3 &gyro, const Vec3 &accel)
{
	const float g[3] = {gyro.x, gyro.y, gyro.z};
	const float a[3] = {accel.x, accel.y, accel.z};

	for (int i = 0; i < 3; ++i) {
		updateChannel(_gyro[i], g[i], _config.gyro_limit);
		updateChannel(_accel[i], a[i], _config.accel_limit);
	}
	++_samples;
}

ImuQuality ImuNoiseMonitor::quality() const
{
	ImuQuality out{};
	const float inv_sqrt_fs = 1.0F / std::sqrt(_config.sample_rate_hz);

	float gyro_density[3] = {};
	float accel_density[3] = {};

	for (int i = 0; i < 3; ++i) {
		const Channel &gc = _gyro[i];
		AxisQuality &gq = out.gyro[i];
		gq.mean = gc.stats.mean();
		gq.sigma = gc.stats.sigma();
		gq.robust_sigma = gc.stats.robustSigma();
		gq.density = gq.sigma * inv_sqrt_fs;
		gq.spikes = gc.spikes;
		gq.saturated = gc.saturated;
		gq.stuck = gc.stuck;
		gq.healthy = !gc.stuck && !gc.last_saturated && gc.stats.count() >= _config.warmup_samples;
		gyro_density[i] = gq.density;

		const Channel &ac = _accel[i];
		AxisQuality &aq = out.accel[i];
		aq.mean = ac.stats.mean();
		aq.sigma = ac.stats.sigma();
		aq.robust_sigma = ac.stats.robustSigma();
		aq.density = aq.sigma * inv_sqrt_fs;
		aq.spikes = ac.spikes;
		aq.saturated = ac.saturated;
		aq.stuck = ac.stuck;
		aq.healthy = !ac.stuck && !ac.last_saturated && ac.stats.count() >= _config.warmup_samples;
		accel_density[i] = aq.density;

		out.spikes_total += gq.spikes + aq.spikes;
		out.saturated_total += gq.saturated + aq.saturated;
		out.gyro_stuck = out.gyro_stuck || gq.stuck;
		out.accel_stuck = out.accel_stuck || aq.stuck;
	}

	const float gyro_nominal = _config.nominal_gyro_noise;
	const float accel_nominal = _config.nominal_accel_noise;

	out.suggested_gyro_noise = clampf(median3(gyro_density[0], gyro_density[1], gyro_density[2]),
					  gyro_nominal * _config.noise_min_factor,
					  gyro_nominal * _config.noise_max_factor);

	out.suggested_accel_noise = clampf(median3(accel_density[0], accel_density[1], accel_density[2]),
					   accel_nominal * _config.noise_min_factor,
					   accel_nominal * _config.noise_max_factor);

	out.valid = _samples >= _config.warmup_samples;
	return out;
}

} // namespace imu_quality
