"""Exact private-acquisition client gate; historical receipts remain unchanged."""
from importlib.metadata import version

TOOLBOX_VERSION = "2.5.3"
MIN_SEMVER = "3.2.0"


def require_toolbox():
    """Check installed distribution metadata before importing the provider client."""
    from packaging.version import Version

    installed = version("copernicusmarine")
    semver = version("semver")
    if installed != TOOLBOX_VERSION or Version(semver) < Version(MIN_SEMVER):
        raise ValueError("unapproved acquisition client or dependency")
    return {"toolbox": installed, "semver": semver}
