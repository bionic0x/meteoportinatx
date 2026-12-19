"""GEO-OBS: deterministic bounded asset transport, no implicit full fallback."""
import hashlib
import io
import re
from pathlib import PurePosixPath

SMALL_LIMIT=1048576
BLOCK=65536
MAX_ASSET_BYTES=8*1048576
MAX_TOTAL_BYTES=64*1048576
S3_ENDPOINT="https://eodata.dataspace.copernicus.eu"

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def validate_size(size):
    if type(size) is not int or size<=0:
        raise ValueError("unverified declared asset size")
    return size

def select_mode(size, has_s3=False):
    validate_size(size)
    if size<=SMALL_LIMIT:
        return "BOUNDED_FULL_ASSET"
    return "S3_RANGE_VERIFIED" if has_s3 else "HTTP_RANGE_VERIFIED"

def s3_location(s3path, parts):
    """Derive exact candidate from catalogue path and inventoried product root."""
    if not isinstance(s3path,str) or not s3path.startswith("/eodata/") or not parts:
        raise ValueError("unverified S3Path")
    p=s3path.strip("/").split("/")
    if any(x in ("",".","..") for x in p+list(parts)) or any("/" in x for x in parts):
        raise ValueError("invalid object path")
    if p[-1]!=parts[0]:
        raise ValueError("catalogue path and Nodes root disagree")
    return p[0],"/".join(p[1:]+list(parts[1:]))

class S3Asset:
    """One exact, size-checked object with conditional reads; no list/download-all."""
    def __init__(self,client,bucket,key,size,budget):
        self.client,self.bucket,self.key,self.budget=client,bucket,key,budget
        self.size=validate_size(size)
        self._request()
        head=client.head_object(Bucket=bucket,Key=key)
        if head.get("ResponseMetadata",{}).get("HTTPStatusCode")!=200 or head.get("ContentLength")!=size or not head.get("ETag"):
            raise ValueError("S3 object identity/size not verified")
        self.etag=head["ETag"]
    def _request(self):
        self.budget.requests+=1
        if self.budget.requests>180 or self.budget.transferred>=MAX_TOTAL_BYTES:
            raise ValueError("run budget exhausted")
    def get(self,url,limit=None,token=None,interval=None):
        self._request()
        args={"Bucket":self.bucket,"Key":self.key,"IfMatch":self.etag}
        if interval:
            a,b=interval
            b=min(b,self.size-1)
            if not 0<=a<=b<self.size:
                raise ValueError("invalid requested range")
            args["Range"]=f"bytes={a}-{b}"
            expected=b-a+1
        else:
            expected=self.size
            if limit is None or expected>limit:
                raise ValueError("full S3 asset exceeds cap")
        if expected>MAX_TOTAL_BYTES-self.budget.transferred:
            raise ValueError("run byte budget exhausted")
        response=self.client.get_object(**args)
        body=response["Body"]
        try:
            status=response.get("ResponseMetadata",{}).get("HTTPStatusCode")
            if status!=(206 if interval else 200) or response.get("ETag")!=self.etag or response.get("ContentLength")!=expected:
                raise ValueError("S3 response identity/status/size mismatch")
            if interval and response.get("ContentRange")!=f"bytes {a}-{b}/{self.size}":
                raise ValueError("S3 ContentRange mismatch")
            if response.get("ContentEncoding","identity")!="identity":
                raise ValueError("unexpected content encoding")
            raw=body.read(expected)
            self.budget.transferred+=len(raw)
            if len(raw)!=expected:
                raise ValueError("short S3 response")
            return raw,self.size if interval else None
        finally:
            body.close()

class RangeReader(io.RawIOBase):
    def __init__(self,backend,url,token,declared_size):
        super().__init__()
        self.backend,self.url,self.token=backend,url,token
        self.size=validate_size(declared_size)
        self.pos=0
        self.blocks={}
        self.bytes_read=0
        self.evidence=[]
        self._fetch(0)
    def _fetch(self,offset):
        end=min(offset+BLOCK,self.size)
        if self.bytes_read+end-offset>MAX_ASSET_BYTES:
            raise ValueError("asset byte budget exceeded")
        raw,total=self.backend.get(self.url,token=self.token,interval=(offset,end-1))
        if total!=self.size or len(raw)!=end-offset:
            raise ValueError("asset size changed or range length mismatch")
        self.blocks[offset]=raw
        self.bytes_read+=len(raw)
        self.evidence.append({"offset":offset,"length":len(raw),"sha256_range":sha(raw)})
    def readable(self): return True
    def seekable(self): return True
    def tell(self): return self.pos
    def seek(self,offset,whence=0):
        if whence not in (0,1,2):
            raise ValueError("invalid whence")
        pos=offset if whence==0 else self.pos+offset if whence==1 else self.size+offset
        if pos<0:
            raise ValueError("negative seek")
        self.pos=pos
        return pos
    def read(self,n=-1):
        if n is None or n<0:
            n=self.size-self.pos
        n=max(0,min(n,self.size-self.pos))
        if n>MAX_ASSET_BYTES:
            raise ValueError("read request exceeds cap")
        chunks=[]
        while n:
            offset=(self.pos//BLOCK)*BLOCK
            if offset not in self.blocks:
                self._fetch(offset)
            chunk=self.blocks[offset][self.pos-offset:self.pos-offset+n]
            if not chunk:
                raise ValueError("empty range")
            chunks.append(chunk)
            self.pos+=len(chunk)
            n-=len(chunk)
        return b"".join(chunks)
    def readinto(self,b):
        data=self.read(len(b))
        b[:len(data)]=data
        return len(data)

class Asset:
    """Reader and common evidence for one successful native asset transfer."""
    def __init__(self,backend,url,token,size,endpoint_kind):
        self.size=validate_size(size)
        self.endpoint_kind=endpoint_kind
        self.mode=select_mode(size,endpoint_kind=="cdse_s3")
        self.full_hash=None
        if self.mode=="BOUNDED_FULL_ASSET":
            raw,_=backend.get(url,limit=size,token=token)
            if len(raw)!=size:
                raise ValueError("full asset size mismatch")
            self.full_hash=sha(raw)
            self.reader=io.BytesIO(raw)
        else:
            self.reader=RangeReader(backend,url,token,size)
    def transfer_evidence(self,window_hashes=None):
        full=self.mode=="BOUNDED_FULL_ASSET"
        ranges=[] if full else self.reader.evidence
        transferred=self.size if full else self.reader.bytes_read
        return {"transport_mode":self.mode,"endpoint_kind":self.endpoint_kind,
                "declared_size_bytes":self.size,"bytes_transferred":transferred,
                "http_statuses":[200] if full else [206]*len(ranges),
                "range_requests_count":len(ranges),"range_evidence":ranges,
                "sha256_full_asset":self.full_hash,
                "sha256_window_array_by_domain":window_hashes or {},
                "budget_exceeded":False,
                "partial_transfer":not full and transferred<self.size}
