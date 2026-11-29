"""Verify every selected source archive member/mode/link; never execute or build."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path,PurePosixPath
import tarfile

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--archive',type=Path,required=True)
p.add_argument('--members',type=Path,required=True)
p.add_argument('--expected-sha256',required=True)
p.add_argument('--expected-members-sha256',required=True)
p.add_argument('--receipt',type=Path,required=True)
a=p.parse_args()
now=lambda:dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).isoformat(timespec='milliseconds')
result=dict(schema='vdot-r4-selected-complete-source-host-verification/1',start_utc8=now(),builds=0,native_runs=0)


def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as source:
  for chunk in iter(lambda:source.read(1048576),b''):h.update(chunk)
 return h.hexdigest()


try:
 assert not a.receipt.exists() and a.receipt.parent.is_dir(),'New receipt required'
 assert sha(a.archive)==a.expected_sha256 and sha(a.members)==a.expected_members_sha256
 index=json.loads(a.members.read_bytes());expected={x['path']:x for x in index['files']}
 assert len(expected)==len(index['files']) and len(index['original125_pins'])==125
 seen=set();files=links=directories=0
 with tarfile.open(a.archive,'r|gz') as archive:
  for member in archive:
   name=member.name
   path=PurePosixPath(name)
   assert name in expected and name not in seen and not path.is_absolute() and '..' not in path.parts
   seen.add(name);row=expected[name]
   if row['type']=='directory':
    assert member.isdir() and member.mode==0o755
    directories+=1
   elif row['type']=='symlink':
    assert member.issym() and member.linkname==row['target'] and not PurePosixPath(member.linkname).is_absolute()
    assert hashlib.sha256(member.linkname.encode()).hexdigest()==row['sha256']
    links+=1
   else:
    assert member.isfile() and member.size==row['bytes'] and member.mode==int(row['mode'],8)&0o777
    h=hashlib.sha256();source=archive.extractfile(member)
    for data in iter(lambda:source.read(1048576),b''):h.update(data)
    assert h.hexdigest()==row['sha256'],'Source postimage changed: '+name
    files+=1
 assert seen==set(expected)
 for empty in ('fudian/berkeley-softfloat-3','fudian/berkeley-testfloat-3'):
  assert expected[empty]['type']=='directory' and not any(x.startswith(empty+'/') for x in expected)
 assert files+links==21021 and len(index['postimages'])==17
 result.update(status='COMPLETE_SELECTED_SOURCE_ALL_BYTES_MODES_LINKS_AND_EMPTY_GITLINKS_VERIFIED',
  original_repositories=125,regular_files=files,symlinks=links,directories=directories,
  source_archive_sha256=a.expected_sha256,source_members_sha256=a.expected_members_sha256,
  final_source_C_assigned=False,POSIX_mode_metadata_checked=True,filesystem_symlinks_created=False)
except (AssertionError,OSError,ValueError,KeyError,tarfile.TarError) as error:
 result.update(status='HOLD',reason=str(error))
result['end_utc8']=now()
with a.receipt.open('x',encoding='utf-8') as output:json.dump(result,output,indent=2);output.write('\n')
print(json.dumps(result,sort_keys=True))
raise SystemExit(0 if result['status'].startswith('COMPLETE_SELECTED_SOURCE') else 2)
