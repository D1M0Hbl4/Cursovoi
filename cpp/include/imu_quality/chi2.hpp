#pragma once

/**
 * Квантили нормального и хи-квадрат распределений без внешних зависимостей.
 *
 * Нужны для порога гейта: при согласованной модели NIS ~ chi2(dof), поэтому
 * порог задаётся квантилем уровня 1 - alpha, а не подбирается вручную.
 */

#include <cmath>
#include <stdexcept>

namespace imu_quality {

inline double normal_quantile(double p)
{
	if (!(p > 0.0 && p < 1.0)) {
		throw std::domain_error("normal_quantile: p must be in (0, 1)");
	}

	static const double a[] = {-3.969683028665376e+01, 2.209460984245205e+02,
				   -2.759285104469687e+02, 1.383577518672690e+02,
				   -3.066479806614716e+01, 2.506628277459239e+00};
	static const double b[] = {-5.447609879822406e+01, 1.615858368580409e+02,
				   -1.556989798598866e+02, 6.680131188771972e+01,
				   -1.328068155288572e+01};
	static const double c[] = {-7.784894002430293e-03, -3.223964580411365e-01,
				   -2.400758277161838e+00, -2.549732539343734e+00,
				   4.374664141464968e+00,  2.938163982698783e+00};
	static const double d[] = {7.784695709041462e-03, 3.224671290700398e-01,
				   2.445134137142996e+00, 3.754408661907416e+00};

	const double p_low = 0.02425;
	const double p_high = 1.0 - p_low;
	double x = 0.0;

	if (p < p_low) {
		const double q = std::sqrt(-2.0 * std::log(p));
		x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
		    / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0);

	} else if (p <= p_high) {
		const double q = p - 0.5;
		const double r = q * q;
		x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
		    / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1.0);

	} else {
		const double q = std::sqrt(-2.0 * std::log(1.0 - p));
		x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
		    / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1.0);
	}

	// одно уточнение Хэлли: ошибка аппроксимации падает ниже 1e-12
	const double e = 0.5 * std::erfc(-x / std::sqrt(2.0)) - p;
	const double u = e * std::sqrt(2.0 * M_PI) * std::exp(x * x / 2.0);
	x = x - u / (1.0 + x * u / 2.0);
	return x;
}

/**
 * Квантиль chi2(dof) уровня p.
 *
 * dof = 1 и dof = 2 считаются точно, для больших — приближение
 * Уилсона–Хилферти: chi2 ~ k * (1 - 2/(9k) + z * sqrt(2/(9k)))^3.
 */
inline double chi2_quantile(double p, int dof)
{
	if (dof < 1) {
		throw std::domain_error("chi2_quantile: dof must be >= 1");
	}
	if (!(p > 0.0 && p < 1.0)) {
		throw std::domain_error("chi2_quantile: p must be in (0, 1)");
	}

	if (dof == 1) {
		const double z = normal_quantile(0.5 + 0.5 * p);
		return z * z;
	}
	if (dof == 2) {
		return -2.0 * std::log(1.0 - p);
	}

	const double z = normal_quantile(p);
	const double k = static_cast<double>(dof);
	const double t = 1.0 - 2.0 / (9.0 * k) + z * std::sqrt(2.0 / (9.0 * k));
	return k * t * t * t;
}

} // namespace imu_quality
