"""Pinned offline input and archive helpers; never execute evidence code."""
import hashlib,json,os,re,zipfile
from pathlib import Path,PurePosixPath
from datetime import datetime

def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def enc(v):return (json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def load(p):return json.loads(Path(p).read_bytes())
def now():return datetime.now().astimezone().isoformat()
def canonical(name):
    p=PurePosixPath(name)
    need(isinstance(name,str) and name and not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name and p.as_posix()==name,'CANONICAL_RELATIVE_PATH_REQUIRED')
    return name
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(enc(v))
def desc(p):
    b=Path(p).read_bytes();return dict(bytes=len(b),sha256=sha(b))
def scrub(b):
    need(not re.search(rb'(?:github_pat_|gh[pousr]_)[A-Za-z0-9_]{30,}|BEGIN (?:OPENSSH|RSA|EC) PRIVATE KEY',b),'CREDENTIAL_MARKER_IN_TEXT')
    b=re.sub(rb'D:(?:\\{1,2}|/)Vdot(?=\\|/|["\s]|$)',b'<HOST_WORKSPACE>',b,flags=re.I)
    b=re.sub(rb'/home/[^/"\s]+(?=/|["\s]|$)',b'<CAPTURE_HOME>',b)
    return b

class Inputs:
    def __init__(self,root):self.root=Path(root).resolve();self.cache={}
    def path(self,d):
        name=d['path'];s=name.replace('\\','/');p=Path(name)
        if p.is_absolute() and p.resolve().is_relative_to(self.root):out=p.resolve()
        elif not p.is_absolute() and not re.match('[A-Za-z]:',s):out=(self.root/canonical(s)).resolve()
        elif '/family/' in s:out=(self.root/canonical(s.split('/family/',1)[1])).resolve()
        else:raise ValueError('INPUT_RELOCATION_MAP_REQUIRED:'+str(d.get('sha256')))
        need(out.is_relative_to(self.root) and out.is_file() and not out.is_symlink(),'INPUT_FILE_MISSING_OR_OUTSIDE_ROOT:'+str(d.get('sha256')))
        return out
    def read(self,d):
        need(re.fullmatch('[0-9a-f]{64}',d.get('sha256','')),'EXPLICIT_SHA256_REQUIRED')
        p=self.path(d);key=(str(p),d['sha256'])
        if key not in self.cache:
            b=p.read_bytes();need(sha(b)==d['sha256'] and ('bytes' not in d or len(b)==d['bytes']),'INPUT_SHA_OR_SIZE:'+p.name)
            self.cache[key]=b
        return self.cache[key]
    def json(self,d):return json.loads(self.read(d))

class Archive:
    def __init__(self,path,digest):
        p=Path(path);need(sha(p.read_bytes())==digest,'TIMING_ZIP_SHA')
        self.z=zipfile.ZipFile(p);names=self.z.namelist();need(len(names)==len(set(names)),'DUPLICATE_ZIP_MEMBER')
        for n in names:canonical(n)
        self.meta=json.loads(self.z.read('MANIFEST.json'));self.rows={}
        m=self.meta
        for row in m.get('assembly',[]):self.add(row)
        for p in m['plans']:
            for k in ('public_member','context_public_member'):
                if p.get(k):self.add(p[k])
        for group in list(m['runs'].values())+list(m['fixtures'].values())+m.get('capsules',[]):
            for row in group['members']:self.add(row)
        for side in m.get('navigation_sidecars',[]):
            self.add(side['manifest']);b=self.read(side['manifest']['path']);d=json.loads(b)
            for k in ('context','observe_plan'):
                if d.get(k):self.add(d[k])
            for r in d['receipts']:
                for k in ('receipt','raw','fixture','ELF','context','observe_plan'):
                    if r.get(k):self.add(r[k])
                for k,v in r.get('runtime_evidence',{}).items():
                    for row in v if isinstance(v,list) else [v]:self.add(row)
    def add(self,row):
        if row['path'] in self.rows:
            old=self.rows[row['path']]
            need(all(old[k]==row[k] for k in ('sha256','bytes')) and
                 ('original_sha256' not in old or 'original_sha256' not in row or old['original_sha256']==row['original_sha256']),
                 'CONFLICTING_MEMBER_DESCRIPTOR:'+row['path'])
            row={**old,**row}
        self.rows[row['path']]=row
    def read(self,name):
        r=self.rows[name];b=self.z.read(name);need(sha(b)==r['sha256'] and len(b)==r['bytes'],'MEMBER_SHA:'+name);return b
    def original(self,row):return row.get('original_sha256',row['sha256'])

def read_request(root,path,digest):
    b=Path(path).read_bytes();need(sha(b)==digest,'REQUEST_SHA');s=json.loads(b)
    need(s.get('schema')=='vdot-A-evidence-producer-request-v1' and s.get('performance_roles')==['A'] and
         s.get('functional_roles')==['A','B'] and s.get('stage32_roles')==['A','B'],'EXPLICIT_MIXED_SCOPE_REQUIRED')
    return Inputs(root),s
