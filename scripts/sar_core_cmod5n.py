"""Experimental CMOD5.N forward calculation on linear Sigma0 VV.

Numerical coefficients: Verhoef et al. (2008), KNMI/ECMWF CMOD5.N.
https://scatterometer.knmi.nl/cmod5/
The caller must supply equivalent neutral wind. Stress-equivalent wind is
only a proxy in comparative experiments. Domain restricted to CMOD7's
lookup grid for common-support comparisons; no operational inversion.
"""
import numpy as np


def forward(speed, relative_angle, incidence):
    c = np.array([0, -.6878, -.7957, .338, -.1728, 0, .004, .1103, .0159,
                  6.7329, 2.7713, -2.2885, .4971, -.725, .045, .0066,
                  .3222, .012, 22.7, 2.0813, 3, 8.3659, -3.3428, 1.3236,
                  6.2437, 2.3893, .3249, 4.159, 1.693])
    v, phi, theta = np.broadcast_arrays(np.asarray(speed, dtype=float),
                                        np.asarray(relative_angle, dtype=float),
                                        np.asarray(incidence, dtype=float))
    valid = (np.isfinite(v) & np.isfinite(phi) & np.isfinite(theta)
             & (v >= .2) & (v <= 50) & (theta >= 16) & (theta <= 66)
             & (phi >= 0) & (phi <= 180))
    x = (theta - 40) / 25
    a0 = c[1] + x * (c[2] + x * (c[3] + x * c[4]))
    a1, a2 = c[5] + c[6] * x, c[7] + c[8] * x
    gamma = c[9] + x * (c[10] + c[11] * x)
    s0 = c[12] + c[13] * x
    s = a2 * v
    with np.errstate(invalid="ignore", divide="ignore", over="ignore"):
        logistic = 1 / (1 + np.exp(-np.maximum(s, s0)))
        logistic = np.where(s < s0, logistic * (s / s0) ** (s0 * (1 - logistic)), logistic)
        b0 = logistic ** gamma * 10 ** (a0 + a1 * v)
        b1 = (c[14] * (1 + x) - c[15] * v * (.5 + x - np.tanh(
              4 * (x + c[16] + c[17] * v)))) / (1 + np.exp(.34 * (v - c[18])))
        y = 1 + v / (c[21] + x * (c[22] + c[23] * x))
        y0, n = c[19], c[20]
        y = np.where(y < y0, y0 - (y0 - 1) / n +
                     (y - 1) ** n / (n * (y0 - 1) ** (n - 1)), y)
        b2 = (-(c[24] + x * (c[25] + c[26] * x)) + (c[27] + c[28] * x) * y) * np.exp(-y)
        cosine = np.cos(np.deg2rad(phi))
        result = b0 * (1 + b1 * cosine + b2 * (2 * cosine * cosine - 1)) ** 1.6
    return np.where(valid & np.isfinite(result) & (result > 0), result, np.nan)
