#include <cmath>
#include <cstdio>
#include <random>

#include "imu_quality/imu_noise_monitor.hpp"
#include "imu_quality/innovation_monitor.hpp"

namespace {

using imu_quality::GateConfig;
using imu_quality::ImuNoiseMonitor;
using imu_quality::InnovationMonitor;
using imu_quality::MonitorConfig;

struct GateStats {
	double reject_rate{0.0};
	double r_mean{0.0};
	int resets{0};
};

GateStats run_noise_mismatch(float r_nominal, float true_r, bool adapt, int steps)
{
	GateConfig cfg;
	cfg.alpha = 1e-6F;
	cfg.adapt = adapt;
	InnovationMonitor monitor(r_nominal, cfg);

	std::mt19937 rng(5);
	std::normal_distribution<float> dist(0.0F, std::sqrt(1.0F + true_r));

	GateStats stats{};
	double r_sum = 0.0;
	int rejected = 0;
	for (int i = 0; i < steps; ++i) {
		const auto result = monitor.update(dist(rng), 1.0F);
		rejected += result.accepted ? 0 : 1;
		r_sum += result.r_hat;
	}
	stats.reject_rate = static_cast<double>(rejected) / steps;
	stats.r_mean = r_sum / steps;
	return stats;
}

GateStats run_bias_step(float r_nominal, bool use_reset, int steps)
{
	GateConfig cfg;
	cfg.alpha = 1e-6F;
	cfg.adapt = false;
	cfg.reset_after = use_reset ? 25 : 0;
	InnovationMonitor monitor(r_nominal, cfg);

	std::mt19937 rng(9);
	std::normal_distribution<float> clean(0.0F, std::sqrt(1.0F + r_nominal));

	const int bias_start = 2000;
	const float bias = 8.0F * std::sqrt(1.0F + r_nominal);

	int rejected_after_bias = 0;
	int bias_steps = 0;
	int resets = 0;
	bool recovered = false;

	for (int i = 0; i < steps; ++i) {
		float innovation = clean(rng);
		if (i >= bias_start && !recovered) {
			innovation += bias;
		}

		const auto result = monitor.update(innovation, 1.0F);

		if (i >= bias_start) {
			++bias_steps;
			if (!result.accepted) {
				++rejected_after_bias;
			}
		}

		if (result.reset_requested && use_reset) {
			++resets;
			monitor.reset(r_nominal);
			// сброс состояния фильтра выравнивает оценку с измерением
			recovered = true;
		}
	}

	GateStats stats{};
	stats.reject_rate = static_cast<double>(rejected_after_bias) / bias_steps;
	stats.resets = resets;
	return stats;
}

void demo_imu_monitor()
{
	MonitorConfig cfg;
	cfg.sample_rate_hz = 200.0F;
	cfg.window_s = 2.0F;
	cfg.nominal_gyro_noise = 1.7e-4F;

	ImuNoiseMonitor monitor(cfg);
	std::mt19937 rng(3);
	std::normal_distribution<float> gyro(0.0F, 1.7e-4F * std::sqrt(200.0F));
	std::normal_distribution<float> accel(0.0F, 2.0e-3F * std::sqrt(200.0F));

	const int samples = 40000;
	int injected = 0;
	for (int i = 0; i < samples; ++i) {
		imu_quality::Vec3 g{gyro(rng), gyro(rng), gyro(rng)};
		imu_quality::Vec3 a{accel(rng), accel(rng), accel(rng)};
		if (i % 250 == 0) {
			g.x += 20.0F * 1.7e-4F * std::sqrt(200.0F);
			++injected;
		}
		monitor.update(g, a);
	}

	const auto q = monitor.quality();
	std::printf("=== Монитор шума IMU (60 с, 200 Гц) ===\n");
	std::printf("истинная плотность шума гироскопа : %.3e рад/с/sqrt(Гц)\n", 1.7e-4);
	std::printf("оценка по каналам                : %.3e / %.3e / %.3e\n",
		    q.gyro[0].density, q.gyro[1].density, q.gyro[2].density);
	std::printf("рекомендация для Q               : %.3e\n", q.suggested_gyro_noise);
	std::printf("выбросов найдено / внесено       : %u / %d\n", q.spikes_total, injected);
	std::printf("залипание, насыщение             : %s, %s\n",
		    q.gyro_stuck ? "да" : "нет", q.saturated_total > 0 ? "да" : "нет");
	std::printf("\n");
}

void demo_gate()
{
	const float r_nominal = 1.0F;
	std::printf("=== Гейт инноваций (оценка R по инновациям) ===\n");
	std::printf("%-42s %10s %8s %8s\n", "сценарий", "отбраковка", "R_hat", "сбросы");

	const auto clean = run_noise_mismatch(r_nominal, r_nominal, false, 100000);
	std::printf("%-42s %10.4f %8.3f %8d\n", "чистые данные, alpha = 1e-6", clean.reject_rate, clean.r_mean, 0);

	const auto fixed = run_noise_mismatch(r_nominal, 25.0F * r_nominal, false, 50000);
	std::printf("%-42s %10.4f %8.3f %8d\n", "шум x25, R фиксирована", fixed.reject_rate, fixed.r_mean, 0);

	const auto adapt = run_noise_mismatch(r_nominal, 25.0F * r_nominal, true, 50000);
	std::printf("%-42s %10.4f %8.3f %8d\n", "шум x25, R адаптивная", adapt.reject_rate, adapt.r_mean, 0);

	const auto no_reset = run_bias_step(r_nominal, false, 6000);
	std::printf("%-42s %10.4f %8s %8d\n", "смещение 8 sigma, без сброса", no_reset.reject_rate, "-", 0);

	const auto with_reset = run_bias_step(r_nominal, true, 6000);
	std::printf("%-42s %10.4f %8s %8d\n", "смещение 8 sigma, сброс через 25", with_reset.reject_rate, "-", with_reset.resets);
	std::printf("\n");
}

} // namespace

int main()
{
	demo_imu_monitor();
	demo_gate();
	return 0;
}
