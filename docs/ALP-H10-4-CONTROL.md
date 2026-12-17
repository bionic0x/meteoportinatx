# H10.4 — Snowmaking control / Control de innivación

Experimental one-interval controller stacked on H10.3. Each sector has a non-overlapping area, current depth, target, added snow density, externally supplied cumulative loss, restart margin, previous running state and weather-limited request. Converts the target deficit plus forecast loss to water demand, caps by machine flow and passes requests to H10.3. No target overshoot, no operation below minimum flow. Hysteresis prevents restarting inside the margin, but never overrides resource or weather limits.

El resultado separa espesor después de deposición y espesor proyectado tras pérdidas. La pérdida futura es una entrada exógena, no calculada por H10.2. No hay integración automática de observaciones H10.1 ni acoplamiento temporal completo. El coste es únicamente electricidad, no coste total. La prioridad es fija; no optimización. Se supone densidad de nieve añadida constante y huellas sin solapamiento. No controla equipos reales ni se publica en producción. Pending: multi-hour replay, loss provenance and horizon, thermal feedback, operational validation.

Run: `python -m unittest discover -s tests -p test_alp_snowmaking_control.py`.
