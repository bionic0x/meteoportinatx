"""WFJ March 30 split-grid diagnostic. No calibration or restart."""
import json
import math
import sys
from datetime import datetime
from pathlib import Path
from alp_h11_layer_enthalpy import diagnose
from geo_obs_wfj_mesh import refine

CASES = {"BASE": (1, 1), **{f"{name}_{17*n}": pair for n in (2, 3)
         for name, pair in [("THERM", (n, 1)), ("HYD", (1, n)), ("FULL", (n, n))]}}
KEYS = ("depth_m", "mass_kg_m2", "enthalpy_j_m2")


class Exchange:
    def __init__(self, thermal, hydraulic):
        self.factors = thermal, hydraulic
        self.phase_abs = 0.
        self.max_error = dict.fromkeys(KEYS, 0.)

    def project(self, col, src, dst):
        if len(col) != 17*src:
            raise ValueError("unexpected stratigraphy")
        if src == dst:
            return col
        if src == 1:
            out = refine(col, dst)
        else:
            out = []
            for i in range(0, len(col), src):
                block = col[i:i+src]
                merged = dict(block[0])
                for key in KEYS:
                    merged[key] = math.fsum(x[key] for x in block)
                k = "conductivity_w_m_k"
                merged[k] = merged["depth_m"]/math.fsum(x["depth_m"]/x[k] for x in block)
                liquid = math.fsum(diagnose(x)["liquid_kg_m2"] for x in block)
                self.phase_abs += abs(diagnose(merged)["liquid_kg_m2"] - liquid)
                out.append(merged)
        for key, tol in zip(KEYS, (1e-10, 1e-9, 1e-6)):
            delta = abs(math.fsum(x[key] for x in col)-math.fsum(x[key] for x in out))
            if not delta <= tol:
                raise ArithmeticError(key)
            self.max_error[key] = max(self.max_error[key], delta)
        return out

    def __call__(self, columns, forward):
        pair = self.factors if forward else self.factors[::-1]
        return [self.project(col, *pair) for col in columns]


def run(case):
    import geo_obs_wfj_continuous_memory as m
    t, h = CASES[case]
    profiles = m.p.frozen()
    state = next(x for x in profiles["profiles"] if x["date"] == "20170330")["states"][0]
    start = datetime.fromisoformat(state["fixed_utc_plus_one_label"])
    _, _, rows = m.s.observations(m.s.source())
    seq, _ = m.forcing(rows, start, start+m.timedelta(days=1))
    if any(v["PSUM"] != 0 for _, v in seq):
        raise ValueError("precipitation")
    ex = Exchange(t, h)
    params = (.1, *m.d.CASES["PREFERENTIAL_ISOLATED"][1:])
    result = m.e.replay(seq, start, m.sp.refine(state["layers"], t), params, case,
        hydraulic_step=m.p.router(True, None, 1., []), diagnostic_fn=m.p.endpoint,
        duration_seconds=86400, checkpoint_context="split-v1-"+case,
        thermal_dt=15., hydraulic_cfl=.2, hydraulic_budget=m.BUDGET, mesh_exchange=ex)
    receipt = {k: result[k] for k in ("status", "elapsed_seconds", "runoff_mm_by_domain",
        "mass_residual", "energy_residual", "external_energy_j_m2", "lateral_net_matrix_to_preferential_mm")}
    receipt.update(case=case, profile=state["sha256"], max_projection_errors=ex.max_error,
        unweighted_abs_phase_kg_m2=ex.phase_abs, promotion=False,
        limitation="Mixed grids homogenize sublayers every macrostep. Operator sensitivity only.")
    receipt["eligible"] = (result["status"] == "COMPLETE" and abs(result["elapsed_seconds"]-86400)<1e-6
        and ex.phase_abs <= 1e-8 and abs(result["mass_residual"]) <= 1e-8
        and abs(result["energy_residual"]) <= 1e-5)
    receipt["sha256_receipt"] = m.sha(m.canonical(receipt))
    print(receipt)
    with Path(case+".json").open("x") as f:
        json.dump(receipt, f, allow_nan=False)


if __name__ == "__main__":
    run(sys.argv[1])
