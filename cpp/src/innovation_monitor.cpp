#include "imu_quality/innovation_monitor.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace imu_quality {
namespace {

float clampf(float value, float low, float high)
{
	return std::max(low, std::min(value, high));
}

} // namespace

InnovationMonitor::InnovationMonitor(float r_nominal, const GateConfig &config)
	: _config(config), _r_nominal(r_nominal)
{
	if (!(r_nominal > 0.0F)) {
		throw std::invalid_argument("InnovationMonitor: r_nominal must be > 0");
	}
	if (!(config.alpha > 0.0F && config.alpha < 1.0F)) {
		throw std::invalid_argument("InnovationMonitor: alpha must be in (0, 1)");
	}
	_r_min = _r_nominal * _config.r_min_factor;
	_r_max = _r_nominal * _config.r_max_factor;
	_r = _r_nominal;
	_threshold = static_cast<float>(chi2_quantile(1.0 - _config.alpha, _config.dof));
}

void InnovationMonitor::reset(float r_nominal)
{
	if (r_nominal > 0.0F) {
		_r_nominal = r_nominal;
		_r_min = _r_nominal * _config.r_min_factor;
		_r_max = _r_nominal * _config.r_max_factor;
	}
	_r = _r_nominal;
	_consecutive_rejects = 0;
	_reject_rate = 0.0F;
	_rejects = 0;
	_total = 0;
	_reset_requested = false;
}

GateResult InnovationMonitor::update(float innovation, float predicted_variance)
{
	GateResult result{};

	const float s_pred = std::max(predicted_variance, 0.0F);
	const float s = s_pred + _r;
	const float nis = (innovation * innovation) / std::max(s, 1e-12F);

	const bool accepted = nis <= _threshold;
	++_total;

	if (accepted) {
		_consecutive_rejects = 0;
	} else {
		++_consecutive_rejects;
		++_rejects;
	}

	// экспоненциальная оценка доли отбраковок — для диагностики и логов
	_reject_rate = 0.99F * _reject_rate + 0.01F * (accepted ? 0.0F : 1.0F);

	if (_config.adapt) {
		const float sample = clampf(innovation * innovation - s_pred, _r_min, _r_max);
		_r = (1.0F - _config.beta) * _r + _config.beta * sample;
	}

	if (_config.reset_after > 0 && _consecutive_rejects >= _config.reset_after) {
		_reset_requested = true;
	}

	result.accepted = accepted;
	result.reset_requested = _reset_requested;
	result.nis = nis;
	result.r_hat = _r;
	result.consecutive_rejects = _consecutive_rejects;
	return result;
}

} // namespace imu_quality
