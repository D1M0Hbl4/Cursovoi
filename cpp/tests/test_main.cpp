#include <cmath>
#include <cstdio>
#include <random>
#include <vector>

#include "imu_quality/chi2.hpp"
#include "imu_quality/imu_noise_monitor.hpp"
#include "imu_quality/innovation_monitor.hpp"
#include "imu_quality/running_stats.hpp"

namespace {

int g_failures = 0;
int g_checks = 0;

void report(bool ok, const char *name)
{
	++g_checks;
	if (!ok) {
		++g_failures;
		std::printf("FAIL  %s\n", name);
	} else {
		std::printf("ok    %s\n", name);
	}
}

bool near(double a, double b, double tol)
{
	return std::fabs(a - b) <= tol;
}

void test_chi2()
{
	report(near(imu_quality::normal_quantile(0.975), 1.959964, 1e-5), "normal_quantile 0.975");
	report(near(imu_quality::normal_quantile(0.999), 3.090232, 1e-5), "normal_quantile 0.999");
	report(near(imu_quality::normal_quantile(0.5), 0.0, 1e-9), "normal_quantile 0.5");

	report(near(imu_quality::chi2_quantile(0.95, 1), 3.841459, 1e-4), "chi2(1, 0.95)");
	report(near(imu_quality::chi2_quantile(0.95, 2), 5.991465, 1e-4), "chi2(2, 0.95)");
	report(near(imu_quality::chi2_quantile(0.95, 3), 7.814728, 0.05), "chi2(3, 0.95)");
	report(near(imu_quality::chi2_quantile(0.99, 3), 11.344867, 0.08), "chi2(3, 0.99)");
	report(near(imu_quality::chi2_quantile(0.999, 1), 10.827566, 1e-3), "chi2(1, 0.999)");
}

void test_running_stats()
{
	std::mt19937 rng(42);
	std::normal_distribution<float> dist(2.0F, 3.0F);

	imu_quality::RunningStats stats;
	std::vector<float> values;
	values.reserve(100000);
	for (int i = 0; i < 100000; ++i) {
		const float v = dist(rng);
		values.push_back(v);
		stats.add(v);
	}

	double naive_mean = 0.0;
	for (float v : values) {
		naive_mean += v;
	}
	naive_mean /= static_cast<double>(values.size());

	double naive_var = 0.0;
	for (float v : values) {
		naive_var += (v - naive_mean) * (v - naive_mean);
	}
	naive_var /= static_cast<double>(values.size() - 1);

	report(near(stats.mean(), naive_mean, 1e-3), "RunningStats mean == naive");
	report(near(stats.variance(), naive_var, 1e-2), "RunningStats variance == naive");
	report(near(stats.sigma(), std::sqrt(naive_var), 1e-2), "RunningStats sigma");
	report(stats.robustSigma() > 2.6F && stats.robustSigma() < 3.4F, "RunningStats robust sigma");
}

void test_ewma()
{
	imu_quality::RunningStats stats(0.01F);
	for (int i = 0; i < 1000; ++i) {
		stats.add(5.0F);
	}
	report(near(stats.mean(), 5.0, 1e-3), "EWMA mean constant input");
	report(stats.sigma() < 1e-3F, "EWMA sigma of constant input");

	for (int i = 0; i < 2000; ++i) {
		stats.add(7.0F);
	}
	report(near(stats.mean(), 7.0, 1e-2), "EWMA tracks step");
}

void test_imu_monitor()
{
	imu_quality::MonitorConfig cfg;
	cfg.sample_rate_hz = 200.0F;
	cfg.window_s = 2.0F;
	cfg.nominal_gyro_noise = 1.7e-4F;
	cfg.nominal_accel_noise = 2.0e-3F;

	imu_quality::ImuNoiseMonitor monitor(cfg);

	std::mt19937 rng(7);
	std::normal_distribution<float> gyro_noise(0.0F, 1.7e-4F * std::sqrt(200.0F));
	std::normal_distribution<float> accel_noise(0.0F, 2.0e-3F * std::sqrt(200.0F));

	const int samples = 40000;
	int spikes = 0;
	for (int i = 0; i < samples; ++i) {
		imu_quality::Vec3 g{gyro_noise(rng), gyro_noise(rng), gyro_noise(rng)};
		imu_quality::Vec3 a{accel_noise(rng), accel_noise(rng), accel_noise(rng)};
		if (i % 400 == 0) {
			g.z += 20.0F * 1.7e-4F * std::sqrt(200.0F);
			++spikes;
		}
		monitor.update(g, a);
	}

	const imu_quality::ImuQuality q = monitor.quality();
	report(q.valid, "monitor valid after warmup");
	report(near(q.suggested_gyro_noise, 1.7e-4, 1.7e-4 * 0.05), "monitor recovers gyro noise density");
	report(near(q.suggested_accel_noise, 2.0e-3, 2.0e-3 * 0.05), "monitor recovers accel noise density");
	std::printf("      spikes injected=%d, counted total=%u, z-axis=%u\n", spikes,
		    q.spikes_total, q.gyro[2].spikes);
	report(q.spikes_total >= static_cast<std::uint32_t>(spikes), "monitor counts spikes");
	report(!q.gyro_stuck, "monitor not stuck on noisy data");
}

void test_stuck()
{
	imu_quality::MonitorConfig cfg;
	cfg.sample_rate_hz = 200.0F;
	cfg.window_s = 1.0F;
	cfg.stuck_samples = 100;
	imu_quality::ImuNoiseMonitor monitor(cfg);

	for (int i = 0; i < 50; ++i) {
		monitor.update(imu_quality::Vec3{0.0F, 0.0F, 0.0F}, imu_quality::Vec3{0.0F, 0.0F, 9.81F});
	}
	report(!monitor.quality().gyro_stuck, "stuck not raised before threshold");

	for (int i = 0; i < 200; ++i) {
		monitor.update(imu_quality::Vec3{0.0F, 0.0F, 0.0F}, imu_quality::Vec3{0.0F, 0.0F, 9.81F});
	}
	const imu_quality::ImuQuality q = monitor.quality();
	report(q.gyro_stuck, "stuck raised after threshold");
	report(!q.gyro[0].healthy, "stuck channel marked unhealthy");
}

void test_gate_false_alarm()
{
	const double alpha = 0.05;
	imu_quality::GateConfig cfg;
	cfg.alpha = static_cast<float>(alpha);
	cfg.dof = 1;
	cfg.adapt = false;

	imu_quality::InnovationMonitor monitor(1.0F, cfg);
	std::mt19937 rng(11);
	std::normal_distribution<float> dist(0.0F, 1.0F);

	const int n = 200000;
	int rejected = 0;
	for (int i = 0; i < n; ++i) {
		const auto r = monitor.update(dist(rng), 0.0F);
		if (!r.accepted) {
			++rejected;
		}
	}
	const double rate = static_cast<double>(rejected) / n;
	report(near(rate, alpha, 0.005), "gate false alarm rate matches alpha");
}

void test_gate_strict()
{
	imu_quality::GateConfig cfg;
	cfg.alpha = 1e-6F;
	cfg.dof = 3;
	cfg.adapt = false;

	imu_quality::InnovationMonitor monitor(1.0F, cfg);
	std::mt19937 rng(13);
	std::normal_distribution<float> dist(0.0F, 1.0F);

	int rejected = 0;
	for (int i = 0; i < 100000; ++i) {
		if (!monitor.update(dist(rng), 0.0F).accepted) {
			++rejected;
		}
	}
	report(rejected == 0, "5 sigma gate rejects nothing on clean data");
}

void test_gate_detects_outlier()
{
	imu_quality::GateConfig cfg;
	cfg.alpha = 1e-6F;
	cfg.dof = 1;
	cfg.adapt = false;
	imu_quality::InnovationMonitor monitor(1.0F, cfg);

	report(monitor.update(10.0F, 0.0F).accepted == false, "gate rejects 10 sigma");
	report(monitor.update(1.0F, 0.0F).accepted, "gate accepts nominal innovation");
}

void test_adaptation()
{
	imu_quality::GateConfig cfg;
	cfg.alpha = 1e-6F;
	cfg.beta = 0.02F;
	cfg.r_min_factor = 0.05F;
	cfg.r_max_factor = 500.0F;

	imu_quality::InnovationMonitor monitor(1.0F, cfg);
	std::mt19937 rng(17);
	std::normal_distribution<float> dist(0.0F, std::sqrt(10.0F + 1.0F));

	double r_sum = 0.0;
	int r_count = 0;
	for (int i = 0; i < 50000; ++i) {
		monitor.update(dist(rng), 1.0F);
		if (i >= 30000) {
			r_sum += monitor.r();
			++r_count;
		}
	}
	const double r_mean = r_sum / r_count;
	std::printf("      r_hat mean over tail = %.3f (true 10.0)\n", r_mean);
	report(near(r_mean, 10.0, 0.5), "adaptive R converges to true noise");
}

void test_reset_request()
{
	imu_quality::GateConfig cfg;
	cfg.alpha = 1e-9F;
	cfg.dof = 1;
	cfg.adapt = false;
	cfg.reset_after = 25;

	imu_quality::InnovationMonitor monitor(1.0F, cfg);
	bool requested = false;
	for (int i = 0; i < 24; ++i) {
		requested = monitor.update(10.0F, 0.0F).reset_requested;
	}
	report(!requested, "no reset before threshold");
	requested = monitor.update(10.0F, 0.0F).reset_requested;
	report(requested, "reset requested after threshold");
}

} // namespace

int main()
{
	test_chi2();
	test_running_stats();
	test_ewma();
	test_imu_monitor();
	test_stuck();
	test_gate_false_alarm();
	test_gate_strict();
	test_gate_detects_outlier();
	test_adaptation();
	test_reset_request();

	std::printf("\n%d checks, %d failures\n", g_checks, g_failures);
	return g_failures == 0 ? 0 : 1;
}
