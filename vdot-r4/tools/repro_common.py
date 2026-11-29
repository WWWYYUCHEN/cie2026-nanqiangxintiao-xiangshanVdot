"""Small standard-library helpers shared by the scratch build entry."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]
CANONICAL='4a56971a8fe96534ddbf4579f55fdb12f0b8aa88348042579fbd880a0f04f977'
REFERENCE='8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191'


def now():return dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec='milliseconds')
def need(ok,why):
    if not ok:raise ValueError(why)


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()


def save(p,value):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(value,indent=2,ensure_ascii=True)+'\n',encoding='utf-8',newline='\n')


def git(root,*argv,env=None,data=None):
    clean=dict(os.environ,GIT_ALLOW_PROTOCOL='file',GIT_TERMINAL_PROMPT='0',GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0',
        GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,GIT_ATTR_NOSYSTEM='1')
    if env:clean.update(env)
    p=subprocess.run(['git','--no-optional-locks','--no-replace-objects','-c','core.autocrlf=false','-C',str(root),*argv],
        input=data,capture_output=True,env=clean,timeout=90)
    need(p.returncode==0,'GIT_FAILED:'+repr(argv)+':'+p.stderr.decode(errors='replace')[:1500])
    return p.stdout


def member_snapshot(xs,index,windows_links=False):
    xs=Path(xs);result={}
    for row in index['files']:
        if row['type']=='directory':continue
        p=xs/row['path'];need(p.resolve().is_relative_to(xs.resolve()),'SOURCE_MEMBER_ESCAPE:'+row['path'])
        if row['type']=='symlink':
            target=os.readlink(p) if p.is_symlink() else p.read_text(encoding='utf-8') if windows_links else None
            expected=row.get('link_target',row.get('target'))
            need(target==expected,'SOURCE_LINK_CHANGED:'+row['path']);result[row['path']]=dict(type='symlink',target=target)
        else:
            need(p.is_file() and not p.is_symlink(),'SOURCE_FILE_ABSENT:'+row['path'])
            actual=sha(p);need(actual==row['sha256'] and p.stat().st_size==row['bytes'],'SOURCE_FILE_CHANGED:'+row['path'])
            result[row['path']]=dict(type='file',sha256=actual,bytes=row['bytes'])
    return result


def source_context(xs,receipt,index,require_native=False):
    xs=Path(xs).resolve();need(Path(receipt['xs_realpath']).resolve()==xs,'SOURCE_RECEIPT_ROOT_CHANGED')
    top=Path(git(xs,'rev-parse','--show-toplevel').decode().strip()).resolve()
    need(top==xs,'WRONG_GIT_TOPLEVEL')
    need(git(xs,'rev-parse','HEAD').decode().strip()==receipt['HEAD'],'SOURCE_HEAD_CHANGED')
    need(git(xs,'rev-parse','HEAD^{tree}').decode().strip()==receipt['tree'],'SOURCE_TREE_CHANGED')
    dirty=git(xs,'status','--porcelain=v1','--untracked-files=all').decode()
    need(not dirty,'SOURCE_GIT_DIRTY')
    submodules=git(xs,'submodule','status','--recursive').decode()
    actual=git(xs/'difftest','ls-files','-z').split(b'\0')
    paths=sorted(x.decode() for x in actual if x)
    expected=sorted(r['path'][len('difftest/'):] for r in index['files'] if r['type']!='directory' and r['path'].startswith('difftest/'))
    need(paths==expected and bool(paths),'DIFFTEST_RESOURCE_ENUMERATION_CHANGED')
    if require_native:need(receipt['native_filesystem_eligible'] and os.name=='posix','LINUX_SOURCE_FILESYSTEM_REQUIRED')
    return dict(toplevel=str(top),HEAD=receipt['HEAD'],tree=receipt['tree'],dirty=False,
        submodule_status=submodules,difftest_resource_files=len(paths),difftest_list_sha256=hashlib.sha256(('\n'.join(paths)+'\n').encode()).hexdigest())
