"""Reconstruct exact pinned Mill bytes in a new path without running a JVM or changing the source."""
import argparse,hashlib,json,struct,zipfile
from pathlib import Path
from repro_common import need,sha

def reconstruct(source,recipe_archive,target):
    source=Path(source);target=Path(target)
    need(not target.exists(),'NEW_MILL_TARGET_REQUIRED')
    with zipfile.ZipFile(recipe_archive) as z:
        recipe=json.loads(z.read('recipe.json'));literals=z.read('literals.bin')
    need(sha(source)==recipe['source_sha256'],'MILL_RECIPE_SOURCE_BYTES_CHANGED')
    need(hashlib.sha256(literals).hexdigest()==recipe['literal_sha256'],'MILL_RECIPE_LITERALS_CHANGED')
    target.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(source) as z,source.open('rb') as raw,target.open('xb') as out:
        for row in recipe['pieces']:
            if 'member' in row:
                info=z.getinfo(row['member']);need(info.compress_size==row['bytes'],'MILL_RECIPE_MEMBER_SIZE_CHANGED')
                raw.seek(info.header_offset);fields=struct.unpack('<4s5H3I2H',raw.read(30));need(fields[0]==b'PK\x03\x04','MILL_LOCAL_HEADER_CHANGED')
                raw.seek(fields[-2]+fields[-1],1);data=raw.read(row['bytes'])
                need(hashlib.sha256(data).hexdigest()==row['sha256'],'MILL_RECIPE_MEMBER_BYTES_CHANGED')
            else:data=literals[row['literal_offset']:row['literal_offset']+row['bytes']]
            need(len(data)==row['bytes'],'MILL_RECIPE_SHORT_INPUT');out.write(data)
    need(target.stat().st_size==recipe['target_bytes'] and sha(target)==recipe['target_sha256'],'MILL_RECIPE_FINAL_SHA_MISMATCH')
    target.chmod(0o755)
    return dict(method='EXACT_PINNED_CONTAINER_FROM_VERIFIED_MATCHING_COMPRESSED_MEMBERS_AND_LITERAL_METADATA',
        source_sha256=recipe['source_sha256'],target_sha256=recipe['target_sha256'],target_bytes=recipe['target_bytes'],
        recipe_archive_sha256=sha(recipe_archive),source_modified=False,JVM_invocations=0)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('source','recipe','target'):p.add_argument('--'+n,type=Path,required=True)
    a=p.parse_args();print(json.dumps(reconstruct(a.source,a.recipe,a.target)))
