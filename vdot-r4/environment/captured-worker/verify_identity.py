"""Read-only file/alias/package verifier. No compiler, loader, JVM or model is run."""
import argparse,hashlib,json,os,platform,subprocess,sys
from pathlib import Path,PurePosixPath

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def verify(manifest,roots,include_products=False,packages=False,strict_os=False):
    errors=[];checked=0;skipped=0
    def path(name):
        root,relative=name.split(':',1);p=PurePosixPath(relative)
        if p.is_absolute() or '..' in p.parts:raise ValueError('UNSAFE_LOGICAL_PATH:'+name)
        if root not in roots:raise ValueError('ROOT_MAPPING_REQUIRED:'+root)
        return roots[root].joinpath(*p.parts)
    for row in manifest['files']:
        if row.get('optional_product') and not include_products:skipped+=1;continue
        try:
            p=path(row['path']);real=p.resolve(strict=True)
            if p.stat().st_size!=row['bytes'] or sha(p)!=row['sha256']:errors.append(dict(path=row['path'],reason='BYTES_CHANGED'))
            if os.name=='posix' and (p.stat().st_mode&0o7777)!=int(row['mode'],8):errors.append(dict(path=row['path'],reason='MODE_CHANGED'))
            for a in row['aliases']:
                if path(a).resolve(strict=True)!=real:errors.append(dict(path=row['path'],alias=a,reason='ALIAS_TARGET_CHANGED'))
            checked+=1
        except (OSError,ValueError) as e:errors.append(dict(path=row['path'],reason=type(e).__name__+':'+str(e)))
    if packages:
        q=subprocess.run(['dpkg-query','-W','-f=${binary:Package}\t${Version}\t${Architecture}\t${db:Status-Abbrev}\n'],
            capture_output=True,text=True,timeout=10,env=dict(os.environ,LC_ALL='C'))
        if q.returncode:errors.append(dict(reason='DPKG_QUERY_FAILED',exit=q.returncode))
        found={}
        for line in q.stdout.splitlines():
            n,v,a,s=line.split('\t',3);found[n]=dict(name=n,version=v,architecture=a,status=s.strip())
        for row in manifest.get('provider_packages',[]):
            if found.get(row['name'])!=row:errors.append(dict(package=row['name'],reason='PACKAGE_METADATA_CHANGED'))
    if strict_os:
        expected=manifest['OS'];actual=dict(sysname=platform.system(),release=platform.release(),version=platform.version(),machine=platform.machine())
        if actual!=expected:errors.append(dict(reason='OS_KERNEL_CHANGED',actual=actual))
    return dict(status='PASS_CURRENT_SCOPED_IDENTITY' if not errors else 'HOLD_IDENTITY_MISMATCH',checked_files=checked,
       optional_product_files_skipped=skipped,errors=errors,native_builds=0,DUT_runs=0,files_written=0,
       package_acquisition_verified=False,historical_tool_bytes_proven=False)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=Path,required=True);p.add_argument('--manifest-sha256',required=True)
    p.add_argument('--root',action='append',default=[],metavar='NAME=/absolute/path')
    p.add_argument('--include-products',action='store_true');p.add_argument('--check-packages',action='store_true');p.add_argument('--strict-os',action='store_true')
    a=p.parse_args()
    if sha(a.manifest)!=a.manifest_sha256:print(json.dumps(dict(status='HOLD_MANIFEST_SHA')));return 2
    roots={'SYSTEM':Path('/')}
    for s in a.root:
        name,value=s.split('=',1);root=Path(value)
        if not root.is_absolute():raise ValueError('ABSOLUTE_ROOT_REQUIRED:'+name)
        roots[name]=root
    result=verify(json.loads(a.manifest.read_bytes()),roots,a.include_products,a.check_packages,a.strict_os)
    print(json.dumps(result,ensure_ascii=True));return 0 if not result['errors'] else 2
if __name__=='__main__':raise SystemExit(main())
