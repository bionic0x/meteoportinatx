"""Experimental GRIB2 dimensional diagnostics, not an operational correction.

Templates 5.0 and 5.42 share scaled integer representation. The step is
not proof of source rounding accuracy; reference-value rounding, upstream
processing and constant-field error are not bounded by the step alone.
"""
from dataclasses import dataclass
import math


def number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("finite numeric value required")
    return float(value)


def integer(value, name):
    if type(value) is not int:
        raise ValueError(f"{name}: integer required")
    return value


@dataclass(frozen=True)
class Packing:
    packing_type: str
    template: int
    bits: int
    binary_scale: int
    decimal_scale: int
    reference: float
    units: str

    def __post_init__(self):
        if (self.packing_type, self.template) not in (
            ("grid_simple", 0), ("grid_ccsds", 42)
        ):
            raise ValueError("unsupported packing/template pair")
        integer(self.template, "template")
        if not 0 <= integer(self.bits, "bits") <= 255:
            raise ValueError("invalid bitsPerValue")
        for value in (self.binary_scale, self.decimal_scale):
            if not -32767 <= integer(value, "scale") <= 32767:
                raise ValueError("invalid GRIB scale")
        number(self.reference)
        if not isinstance(self.units, str) or not self.units.strip():
            raise ValueError("units required")

    def step(self):
        """Spacing of represented nonmissing values, zero for constant coding."""
        if self.bits == 0:
            return 0.0
        # Compute jointly to avoid avoidable intermediate over/underflow.
        try:
            q = math.exp2(self.binary_scale - self.decimal_scale * math.log2(10)) if hasattr(math, "exp2") else 2.0 ** (self.binary_scale - self.decimal_scale * math.log2(10))
        except OverflowError as exc:
            raise ValueError("unrepresentable quantization step") from exc
        if not math.isfinite(q) or q <= 0:
            raise ValueError("unrepresentable quantization step")
        return q

    def constant_value(self):
        if self.bits != 0:
            return None
        try:
            v = self.reference * 10.0 ** (-self.decimal_scale)
        except OverflowError as exc:
            raise ValueError("unrepresentable constant") from exc
        if not math.isfinite(v) or (v == 0 and self.reference != 0):
            raise ValueError("unrepresentable constant")
        return v

    def metadata(self):
        return {
            "packingType": self.packing_type,
            "dataRepresentationTemplateNumber": self.template,
            "bitsPerValue": self.bits,
            "binaryScaleFactor": self.binary_scale,
            "decimalScaleFactor": self.decimal_scale,
            "referenceValue": self.reference,
            "units": self.units,
            "quantization_step_native": self.step(),
            "constant_coded": self.bits == 0,
            "constant_value_native": self.constant_value(),
        }


def from_grib(gid, eccodes):
    """Read actual header keys; missing/unsupported keys fail closed."""
    def get(key):
        if eccodes.codes_is_missing(gid, key):
            raise ValueError(f"missing GRIB key: {key}")
        return eccodes.codes_get(gid, key)
    if get("edition") != 2:
        raise ValueError("GRIB2 required")
    return Packing(get("packingType"), get("dataRepresentationTemplateNumber"),
                   get("bitsPerValue"), get("binaryScaleFactor"),
                   get("decimalScaleFactor"), get("referenceValue"), get("units"))


def cloud_fraction(value, unit):
    v = number(value)
    if unit == "%":
        v /= 100
    elif unit not in ("1", "(0 - 1)", "fraction"):
        raise ValueError("unrecognized cloud unit")
    if not 0 <= v <= 1:
        raise ValueError("cloud fraction out of range")
    return v


def water_mass(value, unit):
    """Liquid-water-equivalent depth only; NOT physical snow depth."""
    v = number(value)
    if unit == "m":
        v *= 1000
    elif unit not in ("kg m**-2", "kg m-2", "kg/m2", "mm"):
        raise ValueError("unrecognized water-equivalent unit")
    return number(v)


@dataclass(frozen=True)
class Accumulation:
    """Caller must supply verified canonical identities and seconds from cycle.

    identity = (source/product, cycle UTC, parameter+level, member, grid+cell,
                statistical process). All identifiers must be nonempty strings.
    """
    identity: tuple
    start_s: int
    end_s: int
    step_type: str
    value: float
    packing: Packing

    def __post_init__(self):
        if (type(self.identity) is not tuple or len(self.identity) != 6
                or not all(isinstance(x, str) and x.strip() for x in self.identity)):
            raise ValueError("complete accumulation identity required")
        if self.step_type != "accum":
            raise ValueError("accumulated field required")
        if not 0 <= integer(self.start_s, "start_s") <= integer(self.end_s, "end_s"):
            raise ValueError("invalid accumulation window")
        if not isinstance(self.packing, Packing):
            raise ValueError("verified packing required")
        if water_mass(self.value, self.packing.units) < 0:
            raise ValueError("negative cumulative precipitation")


def accumulation_difference(previous, current):
    """Diagnose only; never clamp, infer a reset, or return corrected rain."""
    if previous.identity != current.identity:
        raise ValueError("different source/cycle/parameter/member/grid/process")
    if previous.start_s != current.start_s or current.end_s <= previous.end_s:
        raise ValueError("non-comparable accumulation windows")
    a = water_mass(previous.value, previous.packing.units)
    b = water_mass(current.value, current.packing.units)
    q1 = water_mass(previous.packing.step(), previous.packing.units)
    q2 = water_mass(current.packing.step(), current.packing.units)
    delta = b - a
    half_steps = q1 / 2 + q2 / 2
    if delta >= 0:
        state = "NONNEGATIVE"
    elif (previous.packing.bits != 0 and current.packing.bits != 0
          and -delta <= half_steps + 4 * max(math.ulp(a), math.ulp(b), math.ulp(half_steps))):
        state = "NEGATIVE_WITHIN_HALF_STEPS_UNVERIFIED"
    else:
        state = "NEGATIVE_REQUIRES_REVIEW"
    return {
        "raw_delta_kg_m2": delta,
        "previous_quantization_step_kg_m2": q1,
        "current_quantization_step_kg_m2": q2,
        "half_step_sum_kg_m2": half_steps,
        "status": state,
        "rounding_assumption": "nearest rounding; excludes reference/upstream error",
        "correction_applied": False,
    }
