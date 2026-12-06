#pragma once

/**
 * Гейт инноваций с адаптацией матрицы R.
 *
 * На вход — инновация и предсказанная дисперсия S без учёта R
 * (то есть H P- H^T). Монитор:
 *   - считает NIS = nu^2 / (S_pred + R);
 *   - принимает измерение, если NIS <= chi2(dof, 1 - alpha);
 *   - при alpha порядка 1e-6 это эквивалент порога 5 sigma на компоненту;
 *   - подстраивает R по согласованию ковариации инноваций:
 *     R <- (1 - beta) R + beta * clip(nu^2 - S_pred);
 *   - считает серию отказов и просит сброс после reset_after подряд.
 *
 * Сброс нужен потому, что после принятого выброса оценка уходит, гейт
 * запирается и фильтр теряет наблюдения навсегда: ковариация растёт
 * слишком медленно, чтобы открыть порог самой.
 */

#include <cstdint>

#include "imu_quality/chi2.hpp"

namespace imu_quality {

struct GateConfig {
	int dof{1};
	float alpha{1e-6F};
	float beta{0.02F};
	float r_min_factor{0.05F};
	float r_max_factor{500.0F};
	std::uint32_t reset_after{25};
	bool adapt{true};
};

struct GateResult {
	bool accepted{false};
	bool reset_requested{false};
	float nis{0.0F};
	float r_hat{0.0F};
	std::uint32_t consecutive_rejects{0};
};

class InnovationMonitor {
public:
	InnovationMonitor(float r_nominal, const GateConfig &config = GateConfig{});

	GateResult update(float innovation, float predicted_variance);

	void reset(float r_nominal);
	void clearReset() { _reset_requested = false; }

	float r() const { return _r; }
	float threshold() const { return _threshold; }
	float rejectRate() const { return _reject_rate; }
	std::uint32_t rejects() const { return _rejects; }
	std::uint32_t total() const { return _total; }

private:
	GateConfig _config;
	float _r{0.0F};
	float _r_nominal{0.0F};
	float _r_min{0.0F};
	float _r_max{0.0F};
	float _threshold{0.0F};
	float _reject_rate{0.0F};
	std::uint32_t _consecutive_rejects{0};
	std::uint32_t _rejects{0};
	std::uint32_t _total{0};
	bool _reset_requested{false};
};

} // namespace imu_quality
