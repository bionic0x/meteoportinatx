"""H10-RC1.2: observation-conditioned sample initialization, explicit thermal scenarios."""
from datetime import timedelta
import hashlib
import json

from alp_snowpack_observations import build as observation_build, utc
from alp_h10_replay import Patch, replay
from alp_surface_energy import Pack, CI, check_cold_domain
from alp_resource_constraints import Reservoir, Circuit, bounded


def build(raw, observations_raw):
    s=json.loads(raw)
    if s.get("schema")!="alp-h10-observed-replay-input/1" or s.get("basis")!="scenario":
        raise ValueError("explicit observation-conditioned scenario required")
    if not s.get("hours"):
        raise ValueError("missing forcing")
    cutoff=utc(s["as_of"])
    first=utc(s["hours"][0]["valid_at"])
    boundary=first-timedelta(hours=1)
    if cutoff!=boundary:
        raise ValueError("issue cutoff must equal start of first interval")
    patches, provenance=[], []
    for p in s["patches"]:
        if p.get("representativeness")!="sample_footprint_scenario":
            raise ValueError("no whole-piste extrapolation")
        r=observation_build(observations_raw,p["piste_id"],s["as_of"])
        if r["state"] is None or utc(r["observation"]["observed_at"])!=boundary:
            raise ValueError("no aligned instrumental initial state")
        ice, liquid, volume=r["state"]
        if not volume or not ice:
            raise ValueError("bare sample outside replay domain")
        if p.get("thermal_basis")!="hypothesis" or not bounded(p.get("bulk_cold_k"),0,80):
            raise ValueError("explicit thermal hypothesis required")
        cold=ice*CI*p["bulk_cold_k"]
        if liquid>0 and cold>0:
            raise ValueError("liquid inconsistent with cold scenario")
        check_cold_domain(ice,cold)
        patches.append(Patch(p["id"],p["area_m2"],ice/volume,p["target_cm"],
                             p["restart_margin_cm"],Pack(ice,liquid,cold),p["running"]))
        provenance.append({"patch_id":p["id"],"piste_id":p["piste_id"],
                           "observation_id":r["observation"]["observation_id"],
                           "observed_at":r["observation"]["observed_at"],
                           "available_at":r["observation"]["available_at"],
                           "source":r["observation"]["source"],
                           "initial_swe_bounds_mm":r["swe_bounds_mm"],
                           "bulk_cold_k_hypothesis":p["bulk_cold_k"],
                           "whole_piste_representative":False})
    result=replay(patches,Reservoir(**s["reservoir"]),[Circuit(**c) for c in s["circuits"]],s["hours"])
    return {**result,"initialization":"OBSERVATION_CONDITIONED_SAMPLE_SCENARIO",
            "initial_provenance":provenance,"input_sha256":hashlib.sha256(raw).hexdigest(),
            "observations_sha256":hashlib.sha256(observations_raw).hexdigest(),
            "uncertainty_propagated":False,"instrumental_source_authenticated":False}
