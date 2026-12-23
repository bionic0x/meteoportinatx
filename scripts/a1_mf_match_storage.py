"""Immutable bounded match snapshot storage, backwards compatible with legacy JSON."""
from hashlib import sha256
import json
from pathlib import Path

MAX_PARTS=32
STEMS=("matches","ensemble-matches")
STORAGE="A1_MATCH_SHARDS/1"


class SizeBound(ValueError):
    """The snapshot does not fit the bounded shards; never raised for invalid data."""


def canonical(obj):
    return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()


def write_new(root,name,b,limit):
    if len(b)>limit:raise SizeBound(f"{name}: size bound")
    with (Path(root)/name).open("xb") as f:f.write(b)


def check_stem(stem):
    if stem not in STEMS:raise ValueError("unexpected match snapshot name")
    return stem+".json"


def part_names(stem,n):
    return [f"{stem}-part-{i:03}.json" for i in range(n)]


def write_matches(root,match,limit,stem="matches"):
    main=check_stem(stem)
    if not isinstance(match,dict) or not isinstance(match.get("pairs"),list) or "pair_storage" in match:
        raise ValueError("invalid match snapshot")
    raw=canonical(match)
    if len(raw)<=limit:
        write_new(root,main,raw,limit)
        return [main]
    # Leave headroom for future metadata; never increase per-file integrity bound.
    cap=min(limit,4_000_000)
    groups=[];parts=[];n=2
    for row in match["pairs"]:
        b=canonical(row)
        if len(b)+2>cap:raise SizeBound("individual match exceeds shard cap")
        extra=len(b)+bool(parts)
        if n+extra>cap:
            groups.append(parts);parts=[];n=2
        n+=len(b)+bool(parts);parts.append(b)
        if len(groups)>=MAX_PARTS:raise SizeBound("match shard count bound")
    if parts:groups.append(parts)
    if not 1<=len(groups)<=MAX_PARTS:raise SizeBound("match shard roster")
    names=part_names(stem,len(groups))
    descriptor={k:v for k,v in match.items() if k!="pairs"}
    descriptor["pair_storage"]={"schema":STORAGE,"pairs_count":len(match["pairs"]),
        "full_canonical_sha256":sha256(raw).hexdigest(),
        "parts":[{"name":name,"count":len(group)} for name,group in zip(names,groups)]}
    meta=canonical(descriptor)
    if len(meta)>limit:raise SizeBound("match descriptor size bound")
    # Validate roster and absence before writing any files.
    if any((Path(root)/name).exists() or (Path(root)/name).is_symlink() for name in [main,*names]):
        raise FileExistsError("match snapshot already exists")
    for name,group in zip(names,groups):
        write_new(root,name,b"["+b",".join(group)+b"]",limit)
    write_new(root,main,meta,limit)
    return [main,*names]


def read_one(root,name,index,limit):
    path=Path(root)/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        raise ValueError("match file missing or size bound: "+name)
    b=path.read_bytes()
    if sha256(b).hexdigest()!=index.get(name):raise ValueError("match file digest: "+name)
    return json.loads(b)


def read_matches(root,index,limit,stem="matches"):
    main=check_stem(stem);root=Path(root)
    match=read_one(root,main,index,limit)
    if not isinstance(match,dict):raise ValueError("match snapshot type")
    actual={p.name for p in root.glob(stem+"-part-*.json")}
    indexed={n for n in index if n.startswith(stem+"-part-")}
    if "pair_storage" not in match:
        if actual or indexed or not isinstance(match.get("pairs"),list):raise ValueError("legacy match roster")
        return match
    d=match.pop("pair_storage")
    if "pairs" in match or not isinstance(d,dict) or set(d)!={"schema","pairs_count","full_canonical_sha256","parts"} or d["schema"]!=STORAGE:
        raise ValueError("match descriptor schema")
    entries=d["parts"]
    if not isinstance(entries,list) or not 1<=len(entries)<=MAX_PARTS:raise ValueError("match part count")
    names=part_names(stem,len(entries))
    if actual!=set(names) or indexed!=set(names):
        raise ValueError("match shard roster")
    pairs=[]
    for name,entry in zip(names,entries):
        if not isinstance(entry,dict) or set(entry)!={"name","count"} or entry["name"]!=name or type(entry["count"]) is not int or entry["count"]<=0:
            raise ValueError("match shard descriptor")
        rows=read_one(root,name,index,limit)
        if not isinstance(rows,list) or len(rows)!=entry["count"] or any(not isinstance(r,dict) for r in rows):
            raise ValueError("match shard row count")
        pairs.extend(rows)
    if type(d["pairs_count"]) is not int or len(pairs)!=d["pairs_count"]:raise ValueError("match total count")
    match["pairs"]=pairs
    if sha256(canonical(match)).hexdigest()!=d["full_canonical_sha256"]:raise ValueError("reassembled match digest")
    return match
