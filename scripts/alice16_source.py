"""ALICE-16 fixed public source acquisition; no credentials, no unbounded queries."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import build_opener, Request
from urllib.error import HTTPError

from alice_public_witness import NoRedirect, nc_signature

URLS = {
    "sapo09": "https://thredds.socib.es/thredds/fileServer/operational_models/oceanographical/wave/sapo_pitiuses/2025/10/sapo_pitiuses_swan_20251009120000.nc",
    "santantoni": "https://zenodo.org/records/19466980/files/santantoni_SLEV_final_v2.nc?download=1",
}
NAMES = {"sapo09": "sapo_pitiuses_swan_20251009120000.nc",
         "santantoni": "santantoni_SLEV_final_v2.nc"}
MD5 = {"santantoni": "7d80ead07848c4bd920ed4e13242aa61"}
CAP = 64 * 1024**2


def acquire(target, out, receipt):
    url = URLS[target]
    path = out / NAMES[target]
    partial = path.with_suffix(".part")
    sha = hashlib.sha256()
    md5 = hashlib.md5(usedforsecurity=False)
    size = 0
    receipt["attempts"] += 1
    try:
        req = Request(url, headers={"Accept-Encoding": "identity", "User-Agent": "MeteoPortinatx-ALICE16/0.8"})
        with build_opener(NoRedirect()).open(req, timeout=90) as res:
            receipt["http_status"] = res.status
            if res.status != 200 or res.headers.get("Content-Encoding","identity") != "identity":
                raise ValueError("unexpected response")
            declared = res.headers.get("Content-Length")
            if declared is not None and not 0 < int(declared) <= CAP:
                raise ValueError("declared cap")
            with partial.open("xb") as f:
                while True:
                    b = res.read(min(1024**2, CAP-size+1))
                    if not b:
                        break
                    size += len(b)
                    if size > CAP:
                        raise ValueError("stream cap")
                    sha.update(b)
                    md5.update(b)
                    f.write(b)
            if not size or (declared is not None and size != int(declared)):
                raise ValueError("incomplete body")
        if not nc_signature(partial) or (target in MD5 and md5.hexdigest() != MD5[target]):
            raise ValueError("container or published checksum mismatch")
        partial.rename(path)
        receipt.update(state="SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING",
                       files=[{"name":path.name,"bytes":size,"sha256":sha.hexdigest(),"md5":md5.hexdigest()}])
    finally:
        partial.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target",choices=URLS,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--execute",action="store_true")
    args = parser.parse_args()
    if not args.execute:
        print("PLAN_ONLY")
        return 0
    args.out.mkdir(parents=True,exist_ok=False)
    receipt = {"schema":"alice16-source/1","target":args.target,"attempts":0,
               "state":"UNKNOWN","operational":False,"physical_validation":False,
               "ledger_eligible":False}
    try:
        acquire(args.target,args.out,receipt)
    except HTTPError as exc:
        receipt.update(http_status=exc.code,error_type="HTTPError")
    except Exception as exc:
        receipt["error_type"]=type(exc).__name__
    (args.out/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2)+"\n")
    print(receipt["state"])
    return int(receipt["state"]!="SOURCE_CONTAINER_RECEIVED_SEMANTIC_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
