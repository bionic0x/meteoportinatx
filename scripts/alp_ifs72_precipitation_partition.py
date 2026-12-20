"""Conditional feasible precipitation bounds, without clipping inconsistent increments."""
import argparse
import json
from pathlib import Path
import zipfile

from alp_ifs72_native_precipitation import decode, validate, verify_index, LEADS, CELL, SOURCE_SHA, sha
from alp_surface_energy import finite

ARTIFACT = 17316176022
PIN = (50503205570, 18903670, "35d3ecb83a403bf0e31bf0ace549b56412e38c06e4b8a04c71bc0ef0c83d1162")
ANCHOR = "f9ab43628034cee2c091ce66e9e1eb67e1a843bd1ed96f41079e8d5a4ce02863"


def load(archive, *, decoder=decode):
    raw = archive.read_bytes()
    if len(raw) != PIN[1] or sha(raw) != PIN[2]:
        raise ValueError("precipitation archive identity mismatch")
    with zipfile.ZipFile(archive) as z:
        if len(set(z.namelist())) != len(z.namelist()) or z.testzip() is not None:
            raise ValueError("invalid ZIP")
        r = json.loads(z.read("receipt.json"))
        if (r["schema"] != "alp-ifs72-native-precipitation/1"
                or r["cycle_utc"] != "2026-12-18T06:00:00Z"
                or r["source_atmosphere_sha256"] != SOURCE_SHA
                or r["native_cell"] != CELL or r["operational"] is not False
                or r["anchor"]["status"] != "VERIFIED"
                or sha(z.read("ecmwf-anchor.grib2")) != ANCHOR
                or set(r["leads"]) != {str(h) for h in LEADS}):
            raise ValueError("invalid capture identity")
        verify_index(z.read("ecmwf-anchor.index"), 9)
        rows = []
        for h in LEADS:
            e = r["leads"][str(h)]
            idx = z.read(f"step{h}.index")
            verify_index(idx, h)
            if sha(idx) != e["index_sha256"] or set(e["fields"]) != {"tp", "sf"}:
                raise ValueError("index or inventory mismatch")
            values = {}
            for p in ("tp", "sf"):
                item = e["fields"][p]
                name = f"step{h}-{p}.grib2"
                data = z.read(name)
                if (item["status"] != "DECODED" or item["file"] != name
                        or len(data) != item["bytes"] or sha(data) != item["sha256"]
                        or data[:4] != b"GRIB" or len(data) < 20 or data[7] != 2
                        or int.from_bytes(data[8:16], "big") != len(data) or data[-4:] != b"7777"):
                    raise ValueError("raw precipitation field mismatch")
                d = decoder(data, p, h)
                if d != item["decoded"]:
                    raise ValueError("fresh decode differs")
                m = d["metadata"]
                validate(m, p, h)
                if (m["startStep"] != 0 or m["units"] != {"tp":"m","sf":"m of water equivalent"}[p]
                        or d["native_cell"] != CELL or d["packing"]["packingType"] != "grid_ccsds"):
                    raise ValueError("unsupported accumulation, units, cell or packing")
                values[p] = [1000*d["value"], 1000*d["packing"]["packingError"]]
            rows.append(values)
    return rows


def bounds(rows):
    # Optional scientific dependency; contract workflow installs pinned SciPy.
    from scipy.optimize import linprog
    n = len(rows)-1
    if n < 1:
        raise ValueError("at least one interval required")
    matrix, rhs = [], []
    for j,row in enumerate(rows):
        if set(row) != {"tp","sf"}:
            raise ValueError("incomplete cumulative fields")
        for p,(v,e) in row.items():
            if not all(finite(x) and x >= 0 for x in (v,e)):
                raise ValueError("invalid cumulative value or error")
            if j == 0 and v != 0:
                raise ValueError("nonzero initial accumulation")
            c = [float(i < j) for i in range(n)] + [float(p=="tp" and i<j) for i in range(n)]
            matrix.extend([c,[-x for x in c]])
            rhs.extend([v+e,-max(0.,v-e)])
    def solve(c, a=matrix, b=rhs):
        r = linprog(c,A_ub=a,b_ub=b,bounds=(0,None),method="highs")
        if not r.success:
            raise ValueError("no feasible joint nonnegative partition")
        return r

    def optimize(c):
        return float(solve(c).fun)
    optimize([0.]*(2*n))
    def extrema(indices):
        c = [float(i in indices) for i in range(2*n)]
        lo = max(0.,optimize(c))
        hi = max(0.,-optimize([-x for x in c]))
        if lo > hi + 1e-8:
            raise ArithmeticError("inverted marginal range")
        return [lo,max(lo,hi)]
    intervals=[]
    for i in range(n):
        t = rows[i+1]["tp"][0]-rows[i]["tp"][0]
        s = rows[i+1]["sf"][0]-rows[i]["sf"][0]
        intervals.append({"start_h":i*3,"end_h":(i+1)*3,"raw_tp_mm":t,"raw_sf_mm":s,
                          "raw_residual_mm":t-s,"snow_bounds_mm":extrema({i}),
                          "non_snow_bounds_mm":extrema({n+i}),
                          "total_bounds_mm":extrema({i,n+i})})
    def witness(name, solution, objective, units):
        # Recompute feasibility from physical cumulative quantities, not A_ub @ x.
        from math import fsum
        x = [float(v) for v in solution.x[:2*n]]
        if len(x) != 2*n or not all(finite(v) and v >= 0 for v in x):
            raise ArithmeticError("invalid joint witness increments")
        snow, non_snow = x[:n], x[n:]
        total = [s+r for s,r in zip(snow,non_snow)]
        violation = 0.
        for j,row in enumerate(rows):
            for p,acc in (("sf",fsum(snow[:j])),("tp",fsum(total[:j]))):
                v,e = row[p]
                violation = max(violation, abs(acc-v)-e)
        closure = abs(fsum(total)-fsum(snow)-fsum(non_snow))
        if max(violation,closure) > 1e-8:
            raise ArithmeticError("joint witness violates cumulative or mass closure")
        return {"name":name, "objective":objective,
                "objective_units":units, "objective_value":float(solution.fun),
                "max_cumulative_violation_mm":violation,
                "mass_closure_error_mm":closure,
                "totals_mm":{"snow":fsum(snow),"non_snow":fsum(non_snow),"total":fsum(total)},
                "intervals":[{"start_h":i*3,"end_h":(i+1)*3,
                              "snow_mm":snow[i],"non_snow_mm":non_snow[i],
                              "total_mm":total[i]} for i in range(n)]}

    witnesses = []
    for label,indices in (("snow",set(range(n))),("non_snow",set(range(n,2*n))),
                          ("total",set(range(2*n)))):
        for direction,sign in (("min",1.),("max",-1.)):
            c = [sign*float(i in indices) for i in range(2*n)]
            witnesses.append(witness(direction+"_"+label,solve(c),
                                      "minimize "+str(int(sign))+" * cumulative "+label,"mm"))
    # Weighted L1 reference is a feasible sensitivity witness, not a likelihood.
    # One nonnegative absolute-deviation slack per decoded cumulative field.
    m = 2*len(rows)
    a = [c+[0.]*m for c in matrix]
    b = list(rhs)
    weights = []
    for j,row in enumerate(rows):
        for p,(v,e) in row.items():
            k = len(weights)
            weights.append(1./max(e,1e-6))
            c = [float(i<j) for i in range(n)] + [float(p=="tp" and i<j) for i in range(n)]
            slack = [-float(i==k) for i in range(m)]
            a.extend([c+slack,[-v for v in c]+slack])
            b.extend([v,-v])
    witnesses.append(witness("reference_l1",solve([0.]*(2*n)+weights,a,b),
                             "minimize sum(abs(cumulative-decoded)/max(packingError_mm,1e-6))",
                             "dimensionless"))
    # Temporal sensitivity witnesses: shift feasible non-snow mass early/late.
    # This is a first temporal moment, not a fixed-total timing perturbation.
    for direction,sign in (("min",1.),("max",-1.)):
        c = [0.]*n+[sign*3.*(i+0.5) for i in range(n)]
        witnesses.append(witness(direction+"_non_snow_time_moment",solve(c),
                                  "minimize "+str(int(sign))+" * non-snow first time moment","mm h"))
    return {"intervals":intervals,
            "negative_raw_residual_count":sum(x["raw_residual_mm"] < -1e-10 for x in intervals),
            "total_bounds_mm":{"snow":extrema(set(range(n))),
                               "non_snow":extrema(set(range(n,2*n))),
                               "total":extrema(set(range(2*n)))},
            "scalar_partition":None, "joint_witnesses":witnesses}


def run(archive,out):
    result = bounds(load(archive))
    result.update(schema="alp-ifs72-precipitation-conditional-bounds/2",
                  operational=False, archive_sha256=PIN[2], fresh_decoded_fields=50,
                  cycle_utc="2026-12-18T06:00:00Z", native_cell=CELL,
                  limitations=["Conditional on the reported packingError enclosing the native value; not certified or probabilistic uncertainty.",
                               "Marginal extrema are not jointly attainable in general.",
                               "Joint witnesses are conditional sensitivity trajectories, not probabilities or calibrated ensemble members.",
                               "Non-snow residual is not proven liquid rain. No clipping, no scalar partition, no snowpack forcing."])
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:result[k] for k in ("negative_raw_residual_count","total_bounds_mm","fresh_decoded_fields")}))
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    run(a.archive,a.out)
