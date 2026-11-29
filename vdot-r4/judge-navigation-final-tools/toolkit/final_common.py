"""Read-only file/ZIP helpers for the final navigation interface."""
from pathlib import Path,PurePosixPath
import hashlib,json,os,re,zipfile

def need(ok,reason):
    if not ok:raise ValueError(reason)
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def local(p):
    value=str(Path(p).resolve())
    if os.name=='nt' and not value.startswith('\\\\?\\'):value='\\\\?\\UNC\\'+value[2:] if value.startswith('\\\\') else '\\\\?\\'+value
    return Path(value)
def jb(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
def load(p):return json.loads(Path(p).read_bytes())
def pin(p,digest,size=None):
    need(isinstance(digest,str) and re.fullmatch('[0-9a-f]{64}',digest),'explicit lowercase SHA256 required')
    need(Path(p).is_file() and file_sha(p)==digest,'file/SHA mismatch: '+Path(p).name)
    if size is not None:need(Path(p).stat().st_size==size,'size mismatch: '+Path(p).name)
def resolve(root,name):
    p=PurePosixPath(name);need(not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name,'canonical relative path required')
    result=(Path(root)/name).resolve();need(result.is_relative_to(Path(root).resolve()),'path escape');return result
def read_spec(root,row):
    p=resolve(root,row['path']);pin(p,row['sha256'],row.get('bytes'));return p
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(jb(v))
def checked_zip(path,digest):
    pin(path,digest);z=zipfile.ZipFile(path);names=z.namelist();need(len(names)==len(set(names)),'duplicate ZIP members')
    for n in names:resolve(Path.cwd(),n.rstrip('/'))
    return z
def describe(name,data,original_sha=None,original_bytes=None):
    return dict(path=name,bytes=len(data),sha256=sha(data),original_sha256=original_sha or sha(data),original_bytes=len(data) if original_bytes is None else original_bytes)
def write_member(z,name,data):
    i=zipfile.ZipInfo(name,date_time=(2026,11,29,0,0,0));i.compress_type=zipfile.ZIP_DEFLATED;i.external_attr=0o100644<<16;z.writestr(i,data)
