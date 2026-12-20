"""Exact private-acquisition client gate; historical receipts remain unchanged."""
from importlib.metadata import version
import re

TOOLBOX_VERSION = "2.5.3"
MIN_SEMVER = "3.2.0"


def require_toolbox():
    """Check installed distribution metadata before importing the provider client."""
    installed = version("copernicusmarine")
    semver = version("semver")
    # Accept only stable SemVer releases; reject prereleases and unknown forms.
    match = re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", semver)
    minimum = tuple(map(int, MIN_SEMVER.split(".")))
    if installed != TOOLBOX_VERSION or match is None or tuple(map(int, match.groups())) < minimum:
        raise ValueError("unapproved acquisition client or dependency")
    return {"toolbox": installed, "semver": semver}
