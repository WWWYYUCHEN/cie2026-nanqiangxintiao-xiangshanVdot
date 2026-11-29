"""Public raw replay: four actual counter controls plus NEMU1075. Stdlib; no DUT."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import tarfile
from types import SimpleNamespace
import zipfile

sys.dont_write_bytecode = True
PREFIX = 'counter-nemu-supplement-v1/'
REF = '8fbe0316531428e1457e4d80f5270d3cfcdec63dedfb42c933fb9038ca746191'
MODES = {'A':'725f58b1c30605e1859be97a335dc928ad67f396fe6e341be79517afc0ec50db',
         'B':'0ae07f076e9c803adba6c492f4179d3c0af7f86f0e932be50d876a633d9ea29f'}


def need(ok, text):
    if not ok: raise ValueError(text)


def sha(raw): return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    with Path(path).open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()


def safe(name):
    p = PurePosixPath(name)
    need(not p.is_absolute() and '..' not in p.parts and '\\' not in name and ':' not in name and
         p.as_posix() == name, 'Unsafe public member')


def member_bytes(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            need(z.testzip() is None and len(z.namelist()) == len(set(z.namelist())), 'External ZIP CRC/duplicate')
            for row in z.infolist():
                if row.is_dir(): continue
                safe(row.filename);need(row.file_size <= 64*1024**2,'Oversized external member')
                yield row.filename,z.read(row.filename)
    else:
        with tarfile.open(path,'r|gz') as t:
            for row in t:
                if row.isdir(): continue
                safe(row.name);need(row.isfile() and row.size <= 64*1024**2,'Unsupported external member')
                yield row.name,t.extractfile(row).read()


class Image:
    """ELF64 little-endian section/symbol reader, tested against the frozen host reader."""
    def __init__(self,path):
        raw = path.read_bytes();need(raw[:6] == b'\x7fELF\x02\x01','ELF64 little-endian required')
        shoff = struct.unpack_from('<Q',raw,40)[0]
        ents,n,strings = struct.unpack_from('<HHH',raw,58)
        need(ents >= 64 and shoff+ents*n <= len(raw),'ELF section bounds')
        sec=[struct.unpack_from('<IIQQQQIIQQ',raw,shoff+i*ents) for i in range(n)]
        names=raw[sec[strings][4]:sec[strings][4]+sec[strings][5]]
        self.sections=[];self.symbols={};self.named={}
        text=lambda b,o:b[o:b.index(b'\0',o)].decode('utf-8',errors='replace') if o else ''
        for row in sec:
            name=text(names,row[0]);self.named[name]={'sh_addr':row[3],'sh_size':row[5]}
            if row[2]&2 and row[1]!=8:
                need(row[4]+row[5] <= len(raw),'ELF section content bounds')
                self.sections.append((row[3],raw[row[4]:row[4]+row[5]]))
            if row[1]==2:
                st=sec[row[6]];strings_data=raw[st[4]:st[4]+st[5]]
                for off in range(row[4],row[4]+row[5],row[9]):
                    s=struct.unpack_from('<IBBHQQ',raw,off)
                    if s[0]: self.symbols[text(strings_data,s[0])]=(s[4],s[5])
    def raw(self,address,size):
        for start,data in self.sections:
            if start <= address and address+size <= start+len(data): return data[address-start:address-start+size]
        raise ValueError('Unmapped ELF address '+hex(address))
    def binary(self):
        rows=[(a,b) for a,b in self.sections if b]
        size=max(a+len(b) for a,b in rows)-0x80000000
        need(0<size<32*1024**2,'Unexpected ELF load range')
        data=bytearray(size)
        for addr,row in rows:data[addr-0x80000000:addr-0x80000000+len(row)]=row
        return bytes(data)


class Virtual:
    def __init__(self,store,key):self.store,self.key=store,key
    def __str__(self):return self.key
    def read_bytes(self):return self.store.get(self.key)
    def read_text(self,**kwargs):return self.read_bytes().decode(kwargs.get('encoding','utf-8'),errors=kwargs.get('errors','strict'))
    def open(self,mode):need(mode=='rb','Read-only virtual file');return io.BytesIO(self.read_bytes())
    def __truediv__(self,name):return Virtual(self.store,self.key+'/'+name)
    def glob(self,pattern):
        return [Virtual(self.store,k) for k in self.store.entries if k.startswith(self.key+'/') and PurePosixPath(k).match(pattern)]


class Store:
    def __init__(self,manifest,objects):
        self.manifest,self.entries,self.objects=manifest,manifest['entries'],objects
        self.original_index={}
        for key,row in self.entries.items():self.original_index.setdefault(row['original_sha256'],[]).append(key)
    def get(self,key):
        need(key in self.entries,'Missing logical member '+key)
        row=self.entries[key];need(row['public_sha256'] in self.objects,'Missing exact object '+key)
        raw=self.objects[row['public_sha256']]
        need(len(raw)==row['public_bytes'] and sha(raw)==row['public_sha256'],'Object hash changed '+key)
        if key.endswith(('.raw','.bin')):
            need(row['original_sha256']==row['public_sha256'] and row['original_bytes']==row['public_bytes'],
                 'Raw/image member cannot be a projection '+key)
        return raw
    def path(self,key):self.get(key);return Virtual(self,key)
    def pointer(self,ptr):
        need(set(ptr)=={'path','sha256'} and ptr['sha256'] in self.original_index,'Original pointer unavailable')
        return self.path(self.original_index[ptr['sha256']][0])
    def read(self,path):return json.loads(path.read_bytes())
    def original_sha(self,path):
        if path.key=='derived/source-image.bin':return sha(path.read_bytes())
        return self.entries[path.key]['original_sha256']


def run_replay(store):
    m=store.manifest
    need(m['schema']=='vdot-counter-nemu-public-supplement-v1' and m['reference_sha256']==REF and m['emu_sha256']==MODES,
         'Wrong auxiliary epoch')
    # Every code object is hash-verified before importing it. The code below is
    # the exact frozen arithmetic functions/modules, not an invented result table.
    def code(key,scope):
        scope=dict(scope,__name__='frozen_public_'+key.replace('/','_'));exec(compile(store.get(key),key,'exec'),scope);return scope
    O=SimpleNamespace(**code('models/oracle.py',{}));V=SimpleNamespace(**code('models/validation_oracle.py',{}))
    namespace=code('models/adapter.py',{'O':O,'V':V})
    entries=store.read(store.path('source/catalog.json'))
    source=Image(store.path('source/image.elf'));source_binary=source.binary()
    need(sha(source_binary)==m['source_image_bin_sha256'],'Source ELF/BIN programmed bytes mismatch')
    need(len(entries)==1075 and len({x['config_id'] for x in entries})==266,'Full original1075 catalog required')
    store.objects[sha(source_binary)]=source_binary
    store.entries['derived/source-image.bin']=dict(original_sha256=sha(source_binary),public_sha256=sha(source_binary),
        public_bytes=len(source_binary),original_bytes=len(source_binary),projection='derived exact programmed ELF bytes')
    def fixture(path):
        f=store.read(path);need(f['schema']=='r4-compact-view-v1','Frozen compact fixture required')
        im=Image(store.pointer(f['files']['thin.elf']))
        need(sha(im.binary())==f['files']['thin.bin']['sha256'],'Actual mini ELF/BIN mismatch')
        need(im.raw(0x8000000c,len(source_binary)-12)==source_binary[12:],'Mini source body differs')
        for row in f['records']:
            need(row['candidate_index']<len(entries) and entries[row['candidate_index']]['config_id']==row['config_id'],
                 'Mini candidate coordinate mismatch')
        return f,None,im,entries
    namespace.update(need=need,struct=struct,read=store.read,fixture=fixture,Image=Image,
        SOURCE_ELF=store.path('source/image.elf'),R4=SimpleNamespace(),
        sha=store.original_sha,sha_bytes=sha,ref=lambda p:dict(path=p.key,sha256=store.original_sha(p)),
        artifact=store.pointer,catalog=lambda:entries,MAGIC=0x523452554e54494d,RECORD=640,re=re,REFERENCE_SHA=REF)
    # Byte-for-byte selected source functions are exported with provenance.
    exec(compile(store.get('models/compact_parse.py'),'compact_parse.py','exec'),namespace)
    exec(compile(store.get('models/finish.py'),'finish.py','exec'),namespace)
    parsed_controls=[];pairs={};allrows=[]
    accepted=store.read(store.path('binding/ORDERING-ACCEPTED.json'))
    need(accepted['reference_sha256']==REF and accepted['emu_sha256']==MODES and
         accepted['counter_quantum']=={'A':1,'B':1} and accepted['instret_delta_offset']==0,'Ordering accepted binding mismatch')
    need({c['receipt_original_sha256'] for c in m['controls']} ==
         {r['sha256'] for r in accepted['observations']['receipt_members']},'Exact four formal counter controls required')
    for c in m['controls']:
        folder=c['folder'];receipt=store.read(store.path(folder+'/receipt.json'));role=receipt['configuration'];negative=receipt['negative']
        need(receipt['producer']=='whole-core-difftest' and receipt['synthetic'] is False and receipt['phase']=='observe' and
             receipt['emu']['sha256']==MODES[role] and receipt['reference']['sha256']==REF and receipt['seed']==1,
             'Wrong actual control receipt/product')
        need(store.entries[folder+'/receipt.json']['original_sha256']==c['receipt_original_sha256'],'Counter receipt pin')
        context=store.read(store.pointer(receipt['context']));fp=store.pointer(receipt['fixture']);f,_,im,_=fixture(fp)
        need(context['reference']==receipt['reference'] and context['products'][role]['emu']==receipt['emu'], 'Control context product differs')
        raw=store.pointer(receipt['raw']).read_bytes();launch=store.read(store.pointer(receipt['launch']));process=store.read(store.pointer(receipt['process']))
        log=store.pointer(receipt['run_log']);need(log.key==folder+'/run.log','Control log owner mismatch')
        for row in receipt['loaders']:store.pointer(row)
        need(launch['context']==receipt['context'] and launch['fixture']==receipt['fixture'] and launch['seed']==1 and
             launch['actual_argv'][0]==receipt['emu']['path'] and launch['actual_argv'][-1]==receipt['reference']['path'] and
             launch['command'][launch['command'].index('--args')+1:]==launch['actual_argv'], 'Recorded control argv differs')
        argv=launch['actual_argv']
        for flag,name in [('-i','thin.bin'),('-F','flash-boot.bin')]:
            need(argv.count(flag)==1 and PurePosixPath(argv[argv.index(flag)+1]).name==name,'Control image flags differ')
        env=launch['capture_environment'];need(int(env['VDOT_CAPTURE_ADDR'],0)==f['capture_base'] and
            int(env['VDOT_CAPTURE_SIZE'])==f['capture_size'] and len(raw)==f['capture_size'],'Actual capture region mismatch')
        namespace['finish'](context,role,f,Virtual(store,folder),argv,process)
        need(store.get(folder+'/run.exit').strip()==str(int(negative)).encode(),'Actual expected child exit')
        parsed=namespace['parse'](fp,raw,not negative,0,negative)
        need(parsed['rows']==receipt.get('rows',[]),'Normalized control rows differ from raw')
        pairs.setdefault(negative,{})[role]=f['files']['thin.elf']['sha256']
        parsed_controls.append(dict(role=role,negative=negative,rows=len(parsed['rows']),
            receipt_original_sha256=c['receipt_original_sha256'],raw_sha256=sha(raw),status=parsed['status']))
        allrows += [dict(row,configuration=role) for row in parsed['rows']]
    need({(x['role'],x['negative']) for x in parsed_controls}=={(v,n) for v in ('A','B') for n in (False,True)} and
         all(set(v)=={'A','B'} and v['A']==v['B'] for v in pairs.values()),'Four actual same-image A/B controls required')
    import math
    quantum={v:math.gcd(*[r['cycles'] for r in allrows if r['configuration']==v]) for v in ('A','B')}
    need(quantum=={'A':1,'B':1} and len(allrows)==48,'Observed original counter quantum/positive row count')
    # Call the unchanged standard NEMU audit with content-addressed artifact
    # resolution and a local ELF section-reader adapter, never with a VM path.
    class R4Path:
        def __truediv__(self,name):return self if name=='build-03' else store.path('derived/source-image.bin')
    class ElfSections:
        def __init__(self,stream): self.im=Image(SimpleNamespace(read_bytes=lambda:stream.read()))
        def get_section_by_name(self,name):return self.im.named[name]
    namespace.update(R4=R4Path(),ELFFile=ElfSections)
    exec(compile(store.get('models/audit_standard_nemu.py'),'audit_standard_nemu.py','exec'),namespace)
    pointer=lambda key:dict(path=key,sha256=store.entries[key]['original_sha256'])
    nemu=namespace['audit_originals']({name:pointer('nemu/'+filename) for name,filename in m['nemu_fields'].items()})
    need(nemu['status']=='ACTUAL_STANDARD_NEMU_266_1075_DUAL_ORACLE_PASS','Standard actual NEMU scalar replay failed')
    return dict(status='PUBLIC_ACTUAL_COUNTER4_AND_NEMU1075_REPLAY_PASS',counter_controls=parsed_controls,
        actual_positive_counter_rows=48,expected_empty_BAD_controls=2,counter_quantum=quantum,instret_offset=0,
        NEMU_status=nemu['status'],NEMU_IDs=nemu['IDs'],NEMU_candidates=nemu['candidates'],
        NEMU_raw_sha256=store.entries['nemu/observed.raw']['original_sha256'],reference_sha256=REF,
        arithmetic_models='Two exact frozen independent scalar models, reused with a content-addressed file adapter',
        vector_CSR_in_NEMU_raw=False,RTL_late_CSR_checked_in_positive_controls=True,
        formal32_ORIGINALS_or_Zeno_semantic_acceptance_not_inferred=True,formal_timing_acceptance=False,VM_operations=0,DUT_runs=0)


def load(asset,asset_sha,external=()):
    need(file_sha(asset)==asset_sha.lower(),'Supplement asset SHA mismatch')
    with zipfile.ZipFile(asset) as z:
        need(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'Supplement ZIP CRC/duplicate')
        manifest_raw=z.read(PREFIX+'MANIFEST.json');m=json.loads(manifest_raw)
        expected={PREFIX+'MANIFEST.json'}|{row['path'] for row in m['members']}
        need(set(z.namelist())==expected,'Unindexed or missing supplement member')
        objects={}
        for row in m['members']:
            safe(row['path']);raw=z.read(row['path']);need(len(raw)==row['bytes'] and sha(raw)==row['sha256'],'Supplement member changed')
            if row['path'].startswith(PREFIX+'objects/'):objects[row['sha256']]=raw
    required={row['public_sha256'] for row in m['entries'].values()}-set(objects)
    supplied=[]
    for path,h in external:
        need(file_sha(path)==h.lower(),'External asset SHA mismatch')
        supplied.append(dict(name=Path(path).name,sha256=h.lower()))
        for name,raw in member_bytes(path):
            value=sha(raw)
            if value in required:objects[value]=raw;required.remove(value)
    need(not required,'Missing exact external public object(s): '+','.join(sorted(required)))
    store=Store(m,objects)
    for key in store.entries:store.get(key)
    return store,supplied


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--supplement',type=Path,required=True);p.add_argument('--sha256',required=True)
    p.add_argument('--asset',nargs=2,action='append',default=[],metavar=('ZIP_OR_TAR','SHA256'))
    a=p.parse_args();store,supplied=load(a.supplement,a.sha256,a.asset);result=run_replay(store)
    result['external_assets_actually_hashed']=supplied
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
