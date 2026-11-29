"""Small file/receipt helpers shared by the read-only cold consumer."""
import hashlib,json,os,re,subprocess,sys,uuid
from pathlib import Path,PurePosixPath
from datetime import datetime,timezone,timedelta
REPOSITORY='WWWYYUCHEN/cie2026-nanqiangxintiao-xiangshanVdot'
BASE='05013386aac1e2b90977c32cfe28e792698746a9'
SHA256=re.compile('[0-9a-f]{64}');SHA1=re.compile('[0-9a-f]{40}')
def need(ok,why):
    if not ok:raise ValueError(why)
def now():return datetime.now(timezone(timedelta(hours=8))).isoformat()
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()
def jb(v):return (json.dumps(v,ensure_ascii=False,indent=2)+'\n').encode('utf8')
def load(p):return json.loads(Path(p).read_bytes())
def local(p):
    value=str(Path(p).resolve())
    if os.name=='nt' and not value.startswith('\\\\?\\'):value='\\\\?\\UNC\\'+value[2:] if value.startswith('\\\\') else '\\\\?\\'+value
    return Path(value)
def plain(p):
    value=str(p)
    if value.startswith('\\\\?\\UNC\\'):return '\\\\'+value[8:]
    return value[4:] if value.startswith('\\\\?\\') else value
def pin(p,digest,size=None):
    need(isinstance(digest,str) and SHA256.fullmatch(digest),'EXPLICIT_SHA256_REQUIRED')
    p=Path(p);need(p.is_file() and not p.is_symlink() and sha(p)==digest,'FILE_SHA_MISMATCH:'+p.name)
    if size is not None:need(p.stat().st_size==size,'FILE_SIZE_MISMATCH:'+p.name)
def put(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('xb') as f:f.write(jb(v))
def replace_json(p,v):
    p=Path(p);tmp=p.with_name(p.name+'.updating-'+uuid.uuid4().hex[:12])
    with tmp.open('xb') as f:f.write(jb(v))
    tmp.replace(p)
def desc(p):return dict(bytes=Path(p).stat().st_size,sha256=sha(p))
def rel(root,name):
    p=PurePosixPath(name);need(not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name,'CANONICAL_RELATIVE_PATH_REQUIRED')
    path=Path(root)/name;need(path.resolve().is_relative_to(Path(root).resolve()),'PATH_ESCAPE');return path
from aonly_release_contract import require_mixed_scope

def read_request(path,digest):
    pin(path,digest);s=load(path)
    need(s.get('schema')=='vdot-github-cold-closeout-aonly-v1','REQUEST_SCHEMA')
    require_mixed_scope(s)
    need(s.get('scope') in ('host-rehearsal','public-final'),'REQUEST_SCOPE')
    need(s['repository']['name']==REPOSITORY and s['repository']['team_base']==BASE,'EXACT_TEAM_REPOSITORY_REQUIRED')
    need(SHA1.fullmatch(s['repository'].get('commit') or '') and SHA1.fullmatch(s['repository'].get('tree') or ''),'EXACT_COMMIT_AND_TREE_REQUIRED')
    need(s['release']['expected_commit']==s['repository']['commit'],'CHECKOUT_RELEASE_COMMIT_MISMATCH')
    need(isinstance(s['release']['id'],int) and s['release']['id']>0,'EXACT_RELEASE_ID_REQUIRED')
    need(re.fullmatch('[A-Za-z0-9_.-]+',s['release']['tag']),'CANONICAL_TAG_REQUIRED')
    ids=set();names=set()
    for row in s['assets']:
        need(isinstance(row.get('id'),str) and row['id'] not in ids,'DUPLICATE_ASSET_ID');ids.add(row['id'])
        need(re.fullmatch('[A-Za-z0-9][A-Za-z0-9_.-]*',row['name']) and row['name'] not in names,'UNSAFE_OR_DUPLICATE_ASSET_NAME');names.add(row['name'])
        need(SHA256.fullmatch(row['sha256']) and isinstance(row['bytes'],int) and 0<row['bytes']<2**31,'ASSET_METADATA_REQUIRED')
        need((s['scope']=='host-rehearsal' and row['github_asset_id'] is None) or
             (isinstance(row['github_asset_id'],int) and row['github_asset_id']>0),'EXACT_ASSET_ID_REQUIRED')
    if s['scope']=='public-final':
        need(s['release'].get('draft') is False,'PUBLIC_RELEASE_REQUIRED')
        need(s['checks']['stage32_originals_asset'] in ids and s['checks']['final_A_timing_asset'] in ids,
             'EXPLICIT_STAGE32_AND_FINAL_A_CARRIERS_MUST_EXIST')
    need(bool(ids),'ASSET_SET_REQUIRED');return s
def environment(offline=True):
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never',GIT_OPTIONAL_LOCKS='0',GIT_NO_LAZY_FETCH='1',
             GIT_TRACE='0',GIT_TRACE_CURL='0',GIT_CURL_VERBOSE='0',PYTHONDONTWRITEBYTECODE='1')
    if offline:env['GIT_ALLOW_PROTOCOL']='file'
    return env
