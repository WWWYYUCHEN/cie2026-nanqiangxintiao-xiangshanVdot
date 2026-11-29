"""Verify current external delivery size/SHA, then restore its fixed commit into a fresh checkout."""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--delivery',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--target',type=Path,required=True)
    a=p.parse_args();d=json.loads(a.delivery.read_bytes());row=d['full_bundle'];target=a.target.resolve()
    assert not target.exists(),'NEW_CHECKOUT_REQUIRED'
    assert a.bundle.name==row['name'] and a.bundle.stat().st_size==row['bytes'] and sha(a.bundle)==row['sha256'],'WRONG_CURRENT_BUNDLE_SIZE_OR_SHA'
    env=dict(os.environ,GIT_ALLOW_PROTOCOL='file',GIT_TERMINAL_PROMPT='0',GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0')
    for argv in (['git','-c','core.autocrlf=false','clone','--no-checkout','--template=',str(a.bundle),str(target)],
                 ['git','-C',str(target),'checkout','--detach',d['candidate']],['git','-C',str(target),'fsck','--full','--strict'],
                 [sys.executable,'-E','-B',str(target/'vdot-r4/tools/verify_public_checkout.py'),'--expected-commit',d['candidate']]):
        r=subprocess.run(argv,capture_output=True,env=env,timeout=90)
        assert r.returncode==0,r.stderr.decode(errors='replace')+r.stdout.decode(errors='replace')
    print(json.dumps(dict(status='CURRENT_DELIVERY_SIZE_SHA_FIXED_CHECKOUT_PASS',candidate=d['candidate'],bundle_sha256=row['sha256'],native_builds=0,GitHub_writes=0),sort_keys=True))


if __name__=='__main__':
    try:main()
    except Exception as e:print(json.dumps(dict(status='HOLD',reason=str(e))));raise SystemExit(2)
