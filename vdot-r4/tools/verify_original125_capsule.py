"""Verify and restore the exact original125 Git snapshot capsule into a NEW object provider."""
import argparse
import hashlib
import json
import os
from pathlib import Path,PurePosixPath
import re
import subprocess
import tarfile
import zlib

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--capsule',type=Path,required=True)
parser.add_argument('--expected-sha256',required=True)
parser.add_argument('--expected-index-sha256',required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as source:
        for chunk in iter(lambda:source.read(1048576),b''):h.update(chunk)
    return h.hexdigest()


try:
    assert sha(args.capsule)==args.expected_sha256,'WRONG_CAPSULE_SHA256'
    target=args.output.resolve();assert not target.exists() and target.parent.is_dir(),'NEW_OUTPUT_REQUIRED'
    with tarfile.open(args.capsule,'r:gz') as archive:
        members=archive.getmembers()
        assert len({x.name for x in members})==len(members) and all(x.isfile() for x in members),'UNSAFE_CAPSULE_MEMBERS'
        raw=archive.extractfile('OBJECTS.json').read()
        assert hashlib.sha256(raw).hexdigest()==args.expected_index_sha256,'WRONG_OBJECT_INDEX_SHA256'
        index=json.loads(raw)
        assert index['original_paths']==125 and index['original_blob_entries']==21014 and len(index['objects'])==2924
        expected={x['loose_file']:x for x in index['objects']}
        assert {x.name for x in members}==set(expected)|{'OBJECTS.json'},'CAPSULE_MEMBERSHIP_MISMATCH'
        subprocess.run(['git','init','--bare','--quiet','--template=',str(target)],check=True,capture_output=True)
        for name,entry in expected.items():
            assert re.fullmatch(r'objects/[0-9a-f]{2}/[0-9a-f]{38}',name),'UNSAFE_OBJECT_PATH'
            data=archive.extractfile(name).read()
            assert len(data)==entry['loose_bytes'] and hashlib.sha256(data).hexdigest()==entry['loose_sha256']
            decoded=zlib.decompress(data)
            header,body=decoded.split(b'\0',1)
            assert header==entry['kind'].encode()+b' '+str(entry['bytes']).encode() and len(body)==entry['bytes']
            assert hashlib.sha1(decoded).hexdigest()==entry['oid'],'CANONICAL_GIT_OBJECT_MISMATCH'
            path=target/name;path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as output:output.write(data)
        pins={x['path']:str(target) for x in index['pins']}
        provider_map=target.parent/(target.name+'-providers.json')
        assert not provider_map.exists()
        provider_map.write_text(json.dumps(pins,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(status='EXACT_ORIGINAL125_CAPSULE_ALL_OBJECTS_VERIFIED',objects=2924,
        original_repository_paths=125,original_blob_entries=21014,source_C=None,builds_started=0,
        full_history_exported=False,providers_map=str(provider_map)),sort_keys=True))
except (AssertionError,OSError,ValueError,KeyError,tarfile.TarError,subprocess.SubprocessError) as error:
    print(json.dumps(dict(status='HOLD',reason=str(error)),sort_keys=True))
    raise SystemExit(2)
