"""ALICE20 fixed public documentary sources. No credentials, redirects or navigation use."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import build_opener, Request
from urllib.error import HTTPError
from alice_public_witness import NoRedirect

SOURCES = {
    "ecocarto": ("https://www.miteco.gob.es/content/dam/miteco/es/costas/temas/proteccion-costa/batimetria_ibiza_tcm30-288160.zip", "batimetria_ibiza_tcm30-288160.zip", 40),
    "fondeos": ("https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/participacion-publica/anexos/informacion_publica/fondeosbaleares/L8-PC_PORTINATX_v2b_f.pdf", "L8-PC_PORTINATX_v2b_f.pdf", 96),
    "ports": ("https://intranet.caib.es/sites/serveiassessoramentambiental/f/571963", "portsib-plan-dragados.pdf", 96),
    # Expediente 120a/2022: el portal retiró estos archivos (HTTP 404 el 25-12-2026, ejecución 51821289576).
    # archivopub.do solo redirige a este mismo enlace corto. No repetir; ver docs/ALICE-15-NATIVE-FORCINGS.md.
    "ua06": ("https://intranet.caib.es/sites/serveiassessoramentambiental/f/398011", "UA06PO-memoria-anejo.pdf", 48),
    "ua06-ii": ("https://intranet.caib.es/sites/serveiassessoramentambiental/f/398012", "UA06PO-parte-II-planos.pdf", 96),
    "ua06-vii": ("https://intranet.caib.es/sites/serveiassessoramentambiental/f/398017", "UA06PO-parte-VII-planos.pdf", 96),
}
MIB=1024**2


def acquire(target,out,receipt):
    url,name,limit=SOURCES[target]
    path=out/name
    partial=path.with_suffix(path.suffix+".part")
    cap=limit*MIB
    sha=hashlib.sha256()
    size=0
    receipt["attempts"]=1
    try:
        req=Request(url,headers={"Accept-Encoding":"identity","User-Agent":"MeteoPortinatx-ALICE20/0.8"})
        with build_opener(NoRedirect()).open(req,timeout=60) as res:
            receipt["http_status"]=res.status
            declared=res.headers.get("Content-Length")
            if res.status!=200 or res.headers.get("Content-Encoding","identity")!="identity":
                raise ValueError("unexpected response")
            if declared is not None and not 0<int(declared)<=cap:
                raise ValueError("declared cap")
            with partial.open("xb") as f:
                while True:
                    data=res.read(min(MIB,cap-size+1))
                    if not data:
                        break
                    size+=len(data)
                    if size>cap:
                        raise ValueError("stream cap")
                    sha.update(data)
                    f.write(data)
            if not size or (declared is not None and size!=int(declared)):
                raise ValueError("incomplete")
        with partial.open("rb") as f:
            signature=f.read(8)
        if not signature.startswith(b"PK\x03\x04" if target=="ecocarto" else b"%PDF-"):
            raise ValueError("source signature")
        partial.rename(path)
        receipt.update(state="DOCUMENT_OR_CONTAINER_RECEIVED_QC_PENDING",file={"name":name,"bytes":size,"sha256":sha.hexdigest()})
    finally:
        partial.unlink(missing_ok=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--target",choices=SOURCES,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--execute",action="store_true")
    a=p.parse_args()
    if not a.execute:
        print("PLAN_ONLY")
        return 0
    a.out.mkdir(parents=True,exist_ok=False)
    r={"schema":"alice20-source/1","target":a.target,"source":SOURCES[a.target][0],
       "state":"UNKNOWN","attempts":0,"physical_validation":False,
       "operational":False,"ledger_eligible":False,"as_built_verified":False}
    try:
        acquire(a.target,a.out,r)
    except HTTPError as exc:
        r.update(http_status=exc.code,error_type="HTTPError")
    except Exception as exc:
        r["error_type"]=type(exc).__name__
    (a.out/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2)+"\n")
    print(r["state"])
    return int(r["state"]!="DOCUMENT_OR_CONTAINER_RECEIVED_QC_PENDING")


if __name__=="__main__":
    raise SystemExit(main())
