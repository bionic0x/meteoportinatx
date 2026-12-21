#!/usr/bin/env python3
"""Candidate compatibility witness only: no login, catalogue request or download."""
import ast
import importlib.metadata
import inspect
import json
from pathlib import Path
import subprocess
from unittest.mock import patch

from packaging.version import Version

import geo_obs_marine_phy_wav_probe as probe
from cmems_toolbox_guard import require_toolbox


def subset_keywords():
    root = Path(__file__).parent
    phy = ast.parse((root / "geo_obs_marine_phy_wav_probe.py").read_text())
    sst = ast.parse((root / "geo_obs_cmems_sst_probe.py").read_text())
    def keys(tree):
        result = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "kwargs"
                                                   for t in node.targets)
                    and isinstance(node.value, ast.Call) and isinstance(node.value.func, ast.Name)
                    and node.value.func.id == "dict"):
                result.update(k.arg for k in node.value.keywords)
        return result
    phy_keys, sst_keys = keys(phy), keys(sst)
    if not phy_keys or not sst_keys or None in phy_keys | sst_keys:
        raise ValueError("could not identify exact acquisition argument contract")
    return phy_keys | sst_keys | {"dry_run"}


def reject_network(*args, **kwargs):
    raise RuntimeError("candidate smoke must not access network")


def check():
    version = importlib.metadata.version("copernicusmarine")
    semver = importlib.metadata.version("semver")
    if version != "2.5.3" or Version(semver) < Version("3.2.0"):
        raise ValueError("candidate package/dependency version mismatch")
    if require_toolbox() != {"toolbox": version, "semver": semver}:
        raise ValueError("acquisition guard mismatch")
    with patch("socket.socket.connect", reject_network), patch("socket.socket.connect_ex", reject_network), patch("socket.getaddrinfo", reject_network):
        import copernicusmarine as cm

        parameters = inspect.signature(cm.subset).parameters
        keys = subset_keywords()
        if not keys <= set(parameters):
            raise ValueError("missing subset parameters: " + str(sorted(keys - set(parameters))))
        payload = {
            "file_path": Path("candidate.nc"), "output_directory": Path("."),
            "filename": "candidate.nc", "file_size": .125, "data_transfer_size": 2.0,
            "variables": ["zos"], "coordinates_extent": [],
            "status": "001", "message": "The request was run with the dry-run option. No data was downloaded.",
            "file_status": "DOWNLOADED", "file_names": None,
        }
        response = cm.ResponseSubset.model_validate(payload)
        if probe.dry_gate(response, ["zos"]) != {
                "estimated_file_mb": .125, "estimated_transfer_mb": 2.0}:
            raise ValueError("candidate response changed numeric size contract")
        # Validate that the actual candidate response class still drives the old fail-closed gate.
        for change in ({"variables": ["uo"]}, {"file_size": None}, {"data_transfer_size": 65.0}):
            broken = cm.ResponseSubset.model_validate({**payload, **change})
            try:
                probe.dry_gate(broken, ["zos"])
            except ValueError:
                pass
            else:
                raise ValueError("candidate response bypasses dry gate")
    # Help only: never invoke describe or subset on a product. No secret output.
    result = subprocess.run(["copernicusmarine", "describe", "--help"], check=True,
                            capture_output=True, text=True, timeout=30)
    for option in ("--product-id", "--return-fields", "--max-concurrent-requests",
                   "--disable-progress-bar", "--raise-on-error"):
        if option not in result.stdout:
            raise ValueError("missing catalogue CLI option: " + option)
    return {"toolbox": version, "semver": semver, "subset_keyword_count": len(keys),
            "candidate_response_contract": "PASS_SYNTHETIC_ACTUAL_CLASS",
            "describe_cli_help": "PASS", "authenticated_acquisition": "NOT_TESTED",
            "catalogue_schema_live": "NOT_TESTED", "production_pin_changed": False, "research_acquisition_pin": version,
            "operational": False, "ledger_eligible": False}


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
