"""Strict read-only exact-source release candidate check for both public origins."""
import argparse
import json
import re
import sys
from pathlib import Path
import urllib.request
from urllib.error import URLError

from check_backend_public_contract import get as backend_get
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from nowcast_shared import fresh, mountain_coverage
from portinatx_degen import coastal_coverage

PAGES = "https://bionic0x.github.io/meteoportinatx/"
MAX_BYTES = 16 * 1024 * 1024


def pages_get(rel):
    url = PAGES + rel
    request = urllib.request.Request(url, headers={"User-Agent": "MeteoPortinatx-release-probe",
                                                   "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.geturl() != url:
            raise ValueError("unexpected redirect")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("oversized public response")
        return raw


def verify(expected, manifest, pg=pages_get, bg=backend_get):
    if not re.fullmatch(r"[a-f0-9]{40}", expected):
        raise ValueError("full expected SHA required")
    result = {"schema": "meteo-release-candidate/1", "expected_commit": expected,
              "render_exact": False, "pages_exact": False, "source_list_exact": False,
              "cores": {}, "scientific_skill_verified": False}
    try:
        health, _ = bg("/healthz")
        result["render_exact"] = health.get("status") == "ok" and health.get("commit") == expected
        result["render_commit"] = health.get("commit") if re.fullmatch(
            r"[a-f0-9]{40}", str(health.get("commit"))) else None
    except (OSError, URLError, ValueError, TypeError, KeyError) as exc:
        result["render_error"] = type(exc).__name__
    try:
        metadata = json.loads(pg("SHA256SUMS.source.json"))
        result["pages_exact"] = (metadata.get("commit") == expected and metadata.get("dirty") == []
                                 and metadata.get("scope") == "git ls-files"
                                 and metadata.get("list") == "SHA256SUMS.txt"
                                 and metadata.get("entries") == len(manifest.splitlines()))
        result["pages_commit"] = metadata.get("commit") if re.fullmatch(
            r"[a-f0-9]{40}", str(metadata.get("commit"))) else None
        result["source_list_exact"] = bool(manifest) and pg("SHA256SUMS.txt") == manifest
    except (OSError, URLError, ValueError, TypeError, KeyError, AttributeError) as exc:
        result["pages_error"] = type(exc).__name__
    for domain in ("portinatx", "pirineo"):
        try:
            core = json.loads(pg(domain + "/api/core.json"))
            if domain == "portinatx":
                coverage = coastal_coverage(core)
                result["coastal_coverage"] = coverage
                usable = coverage["publishable"]
            else:
                coverage = mountain_coverage(core)
                result["mountain_point_coverage"] = coverage
                usable = bool(coverage["usable_points"])
            result["cores"][domain] = bool(usable and fresh(core.get("issued")))
        except (OSError, URLError, ValueError, TypeError, KeyError, AttributeError):
            result["cores"][domain] = False
    result["candidate_verified"] = (all(result[k] for k in ("render_exact", "pages_exact",
                                                          "source_list_exact"))
                                    and all(result["cores"].values()))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.sha, args.manifest.read_bytes())
    print(json.dumps(result, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if result["candidate_verified"] else 1)


if __name__ == "__main__":
    main()
