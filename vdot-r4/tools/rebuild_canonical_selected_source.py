"""Rebuild a deterministic selected-source tar.gz from verified original objects and selected postimages.

No filesystem symlink privilege, VM, compiler or Git history traversal is needed.
Original loose objects must already be verified with verify_original125_capsule.py.
"""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zlib

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--objects',type=Path,required=True)
p.add_argument('--packet',type=Path,required=True)
p.add_argument('--expected-members',type=Path,required=True)
p.add_argument('--expected-members-sha256',required=True)
p.add_argument('--output',type=Path,required=True)
a=p.parse_args()


def need(value,why):
 if not value:raise ValueError(why)


def digest(data):return hashlib.sha256(data).hexdigest()


def safe(name):
 path=Path(name)
 need(name and not path.is_absolute() and '..' not in path.parts and '\\' not in name and ':' not in name,'UNSAFE_PATH')


try:
 need(not a.output.exists() and a.output.parent.is_dir(),'NEW_OUTPUT_REQUIRED')
 raw=a.expected_members.read_bytes();need(digest(raw)==a.expected_members_sha256,'WRONG_SOURCE_MEMBER_INDEX')
 expected=json.loads(raw);need(len(expected['original125_pins'])==125,'WRONG_PIN_COUNT')
 manifest={}
 for line in (a.packet/'MANIFEST.sha256').read_text(encoding='utf-8').splitlines():
  h,name=line.split('  ',1);safe(name);need(digest((a.packet/name).read_bytes())==h,'REPLAY_PACKET_CHANGED');manifest[name]=h
 need({x.relative_to(a.packet).as_posix() for x in a.packet.rglob('*') if x.is_file()}==set(manifest)|{'MANIFEST.sha256'},'PACKET_MEMBERSHIP_CHANGED')
 lock=json.loads((a.packet/'source.lock.json').read_bytes())
 need(lock['original_pins']==expected['original125_pins'] and not lock['hybrid_commit_used'],'SOURCE_PINS_MISMATCH')
 objects={}
 def obj(oid,kind=None):
  if oid not in objects:
   data=zlib.decompress((a.objects/'objects'/oid[:2]/oid[2:]).read_bytes())
   header,body=data.split(b'\0',1);typ,size=header.decode().split()
   need(len(body)==int(size) and hashlib.sha1(data).hexdigest()==oid,'CANONICAL_OBJECT_CHANGED')
   objects[oid]=(typ,body)
  typ,body=objects[oid]
  need(kind is None or kind==typ,'OBJECT_KIND_CHANGED')
  return body
 model={}
 def add_parents(name):
  parent=Path(name).parent
  while str(parent)!='.':
   key=parent.as_posix();model.setdefault(key,dict(type='directory',mode='040000'));parent=parent.parent
 def walk(tree,prefix):
  data=obj(tree,'tree');position=0
  while position<len(data):
   end=data.index(b'\0',position);mode,name=data[position:end].split(b' ',1);oid=data[end+1:end+21].hex();position=end+21
   name=(prefix+'/' if prefix else '')+name.decode();safe(name);add_parents(name)
   mode=mode.decode()
   if mode in ('40000','040000'):
    model[name]=dict(type='directory',mode='040000');walk(oid,name)
   elif mode=='160000':model[name]=dict(type='directory',mode='040000')
   else:
    body=obj(oid,'blob')
    if mode=='120000':model[name]=dict(type='symlink',mode=mode,target=body.decode(),sha256=digest(body))
    else:model[name]=dict(type='file',mode=mode,bytes=len(body),sha256=digest(body),body=body)
 for pin in sorted(lock['original_pins'],key=lambda x:(x['path'].count('/'),x['path'])):
  commit=obj(pin['oid'],'commit');tree=commit.splitlines()[0].decode().split()[1]
  prefix='' if pin['path']=='.' else pin['path']
  if prefix:model[prefix]=dict(type='directory',mode='040000');add_parents(prefix)
  walk(tree,prefix)
 for group in lock['patch_groups']:
  for change in group['changes']:
   name=change['path'] if group['repository']=='.' else group['repository']+'/'+change['path']
   if change['before_sha256'] is None:need(name not in model,'ADD_ALREADY_PRESENT')
   else:need(model[name]['sha256']==change['before_sha256'],'WRONG_ORIGINAL_PREIMAGE')
   source=a.packet/'postimages'/name
   body=source.read_bytes();need(digest(body)==change['after_sha256'],'SELECTED_POSTIMAGE_CHANGED')
   model[name]=dict(type='file',mode=change['after_mode'],bytes=len(body),sha256=digest(body),body=body);add_parents(name)
 expected_map={x['path']:{k:v for k,v in x.items() if k!='path'} for x in expected['files']}
 actual={name:{key:value for key,value in row.items() if key!='body'} for name,row in model.items()}
 need(actual==expected_map,'FULL_SELECTED_SOURCE_MODEL_DIFFERS_FROM_ACTUAL_POSIX_REPLAY')
 with a.output.open('xb') as destination:
  with gzip.GzipFile(filename='',mode='wb',fileobj=destination,compresslevel=1,mtime=0) as gz:
   with tarfile.open(fileobj=gz,mode='w|',format=tarfile.PAX_FORMAT) as archive:
    for name in sorted(model,key=lambda x:x.encode('utf-8')):
     row=model[name];info=tarfile.TarInfo(name);info.mtime=0;info.uid=0;info.gid=0
     if row['type']=='directory':info.type=tarfile.DIRTYPE;info.mode=0o755;archive.addfile(info)
     elif row['type']=='symlink':info.type=tarfile.SYMTYPE;info.mode=0o777;info.linkname=row['target'];archive.addfile(info)
     else:info.mode=int(row['mode'],8)&0o777;info.size=row['bytes'];archive.addfile(info,io.BytesIO(row['body']))
 h=hashlib.sha256()
 with a.output.open('rb') as stream:
  for data in iter(lambda:stream.read(1048576),b''):h.update(data)
 print(json.dumps(dict(status='CANONICAL_COMPLETE_SELECTED_SOURCE_REBUILT_FROM_ORIGINAL_OBJECTS',
  bytes=a.output.stat().st_size,sha256=h.hexdigest(),original_repositories=125,source_model_members=len(model),
  regular_files=sum(x['type']=='file' for x in model.values()),symlinks=sum(x['type']=='symlink' for x in model.values()),
  gzip_mtime=0,gzip_filename='',source_C=None,builds_started=0,native_product_executions=0),sort_keys=True))
except (OSError,ValueError,KeyError,tarfile.TarError) as error:
 print(json.dumps(dict(status='HOLD',reason=str(error)),sort_keys=True));raise SystemExit(2)
