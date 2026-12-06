#pragma once

/**
 * Онлайн-статистика одного канала: среднее, дисперсия, робастная оценка sigma.
 *
 * Два режима:
 *  - Welford (alpha = 0): накопление по всей записи, несмещённая дисперсия;
 *  - EWMA (alpha > 0): экспоненциальное забывание, окно ~ 1/alpha отсчётов.
 *
 * Робастная sigma считается по среднему модулю отклонения от среднего:
 * для нормального распределения E|X - mu| = sigma * sqrt(2/pi), поэтому
 * sigma_robust = 1.2533 * E|X - mu|. Оценка не разваливается от одиночных
 * выбросов, в отличие от обычной дисперсии.
 */

#include <cmath>
#include <cstdint>

namespace imu_quality {

class RunningStats {
public:
	explicit RunningStats(float alpha = 0.0F) : _alpha(alpha) {}

	void reset()
	{
		_count = 0;
		_mean = 0.0F;
		_var = 0.0F;
		_abs_dev = 0.0F;
	}

	void add(float x)
	{
		if (_count == 0) {
			_mean = x;
			_var = 0.0F;
			_abs_dev = 0.0F;
			_count = 1;
			return;
		}

		const float deviation = std::fabs(x - _mean);

		if (_alpha <= 0.0F) {
			// Welford
			const float delta = x - _mean;
			_mean += delta / static_cast<float>(_count + 1);
			_var += delta * (x - _mean);
			_abs_dev += (deviation - _abs_dev) / static_cast<float>(_count + 1);

		} else {
			// West: несмещённое обновление дисперсии при экспоненциальном забывании
			const float delta = x - _mean;
			_mean += _alpha * delta;
			_var = (1.0F - _alpha) * (_var + _alpha * delta * delta);
			_abs_dev = (1.0F - _alpha) * _abs_dev + _alpha * deviation;
		}

		++_count;
	}

	std::uint64_t count() const { return _count; }
	float mean() const { return _mean; }

	float variance() const
	{
		if (_count < 2) {
			return 0.0F;
		}
		if (_alpha > 0.0F) {
			return _var;
		}
		return _var / static_cast<float>(_count - 1);
	}

	float sigma() const { return std::sqrt(variance()); }

	float robustSigma() const { return 1.2533141F * _abs_dev; }

private:
	float _alpha{0.0F};
	std::uint64_t _count{0};
	float _mean{0.0F};
	float _var{0.0F};
	float _abs_dev{0.0F};
};

} // namespace imu_quality
