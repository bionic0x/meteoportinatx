"""Read-only static inventory of every workflow. Flags are review candidates, not exploit verdicts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import yaml

class UniqueLoader(yaml.BaseLoader):
    pass


def mapping(loader,node):
    result={}
    for key,value in loader.construct_pairs(node):
        if key in result:
            raise ValueError("duplicate YAML key: "+str(key))
        result[key]=value
    return result


UniqueLoader.add_constructor("tag:yaml.org,2002:map",mapping)
PR_EVENTS={"pull_request","pull_request_target"}
SECRET=re.compile(r"\bsecrets\s*(?:\.|\[)",re.I)
INTERPOLATION=re.compile(r"\$\{\{[^}]*github\.event\.",re.I)


def events(value):
    if isinstance(value,str):
        return {value}
    if isinstance(value,(dict,list)):
        return set(value)
    return set()


def write_scopes(value):
    if value=="write-all":
        return ["*"]
    if isinstance(value,dict):
        return sorted(k for k,v in value.items() if v=="write")
    return []


def inspect(path):
    doc=yaml.load(path.read_text(encoding="utf-8"),Loader=UniqueLoader)
    if not isinstance(doc,dict) or not isinstance(doc.get("jobs"),dict):
        raise ValueError("invalid workflow mapping")
    ev=events(doc.get("on"))
    flags=[]
    def add(kind,job=None,**extra):
        flags.append({"kind":kind,"job":job,**extra})
    if not ev:
        add("TRIGGER_UNKNOWN")
    if "permissions" not in doc:
        add("WORKFLOW_DEFAULT_PERMISSIONS")
    if "pull_request_target" in ev:
        add("PR_TARGET_REVIEW")
    if "workflow_run" in ev:
        add("WORKFLOW_RUN_REVIEW")
    if "workflow_call" in ev:
        add("REUSABLE_CALL_BOUNDARY_REVIEW")
    for name,job in doc["jobs"].items():
        if not isinstance(job,dict):
            raise ValueError("invalid job mapping")
        guard=job.get("if")
        perms=job.get("permissions",doc.get("permissions"))
        writes=write_scopes(perms)
        if ev&PR_EVENTS and writes:
            add("PR_WRITE_CAPABLE",name,scopes=writes,has_job_guard=bool(guard))
        if ev&PR_EVENTS and perms is None:
            add("PR_EFFECTIVE_PERMISSION_UNKNOWN",name)
        if ev&PR_EVENTS and (SECRET.search(json.dumps(job)) or job.get("secrets")=="inherit"):
            add("PR_SECRET_REFERENCE_REVIEW",name,has_job_guard=bool(guard))
        steps=job.get("steps") or []
        if not isinstance(steps,list):
            raise ValueError("invalid steps")
        for index,step in enumerate([job,*steps]):
            if not isinstance(step,dict):
                raise ValueError("invalid step")
            uses=step.get("uses","")
            if uses and not uses.startswith(("./","docker://")) and not re.search(r"@[a-fA-F0-9]{40}$",uses):
                add("ACTION_REF_NOT_FULL_SHA",name,step=index,action=uses)
            if ev&PR_EVENTS and uses.startswith("actions/checkout@") and step.get("with",{}).get("persist-credentials")!="false":
                add("PR_CHECKOUT_CREDENTIALS_DEFAULT",name,step=index)
            if ev&PR_EVENTS and INTERPOLATION.search(step.get("run","")):
                add("PR_EVENT_INTERPOLATION_REVIEW",name,step=index)
    return {"path":path.name,"events":sorted(ev),"jobs":len(doc["jobs"]),"flags":flags}


def audit(root):
    paths=sorted([*root.glob("*.yml"),*root.glob("*.yaml")])
    rows=[]
    for path in paths:
        try:
            rows.append(inspect(path))
        except (OSError,ValueError,TypeError,yaml.YAMLError) as exc:
            rows.append({"path":path.name,"parse_error":type(exc).__name__,"flags":[]})
    counts=Counter(f["kind"] for row in rows for f in row["flags"])
    parsed=sum("parse_error" not in row for row in rows)
    return {"schema":"meteo-workflow-static-inventory/1","expected":len(paths),"parsed":parsed,
            "jobs":sum(row.get("jobs",0) for row in rows),"counts":dict(sorted(counts.items())),
            "rows":rows,"administrative_settings_verified":False,
            "note":"Syntactic review flags; conditions, inherited secrets, reusable workflow permissions and branch/environment controls require independent evaluation."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,default=Path(".github/workflows"))
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=audit(a.root)
    a.out.write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="rows"},sort_keys=True))
    print(json.dumps({"priority_review":[{"path":row["path"],"flags":[f for f in row["flags"] if f["kind"] in ("PR_WRITE_CAPABLE","PR_TARGET_REVIEW","PR_EVENT_INTERPOLATION_REVIEW")]} for row in result["rows"] if any(f["kind"] in ("PR_WRITE_CAPABLE","PR_TARGET_REVIEW","PR_EVENT_INTERPOLATION_REVIEW") for f in row["flags"])]}))
    return int(result["expected"]==0 or result["parsed"]!=result["expected"])


if __name__=="__main__":
    sys.exit(main())
