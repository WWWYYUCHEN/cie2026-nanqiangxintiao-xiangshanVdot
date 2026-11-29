#!/usr/bin/env python3
"""Offline ID -> archived RAM/ELF/assembly/cycles navigation, Python 3.9+.

Reads ZIP/JSON/TSV only. No owner imports, network, subprocess, emulator or build.
An archive hash must come from the separately trusted release index.
"""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import struct
import sys
import zipfile
import aonly_contract as AC

sys.dont_write_bytecode = True
MASK = (1 << 64) - 1


def need(value, message):
    if not value:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def pinned(path, digest):
    need(re.fullmatch('[0-9a-f]{64}', digest or ''), 'explicit lowercase SHA256 required')
    need(file_sha(path) == digest, 'input SHA mismatch: ' + Path(path).name)


class Archive:
    def __init__(self, path, digest):
        pinned(path, digest)
        self.z = zipfile.ZipFile(path)
        names = self.z.namelist()
        need(len(names) == len(set(names)), 'duplicate ZIP member')
        for n in names:
            p = PurePosixPath(n)
            need(not p.is_absolute() and '..' not in p.parts and '\\' not in n,
                 'unsafe ZIP member')
        self.meta = json.loads(self.z.read('MANIFEST.json'))
        need(self.meta['schema'] == 'vdot-timing-public-captures-v3', 'requires v3 PLAN/job identity')
        self.index = {}
        for run in self.meta['runs'].values():
            for r in run['members']:
                self.index[r['path']] = r
        for f in self.meta['fixtures'].values():
            for r in f['members']:
                self.index[r['path']] = r
        for r in self.meta['assembly']:
            self.index[r['path']] = r
        for r in self.meta['plans']:
            self.index[r['public_member']['path']] = r['public_member']

    def read(self, name):
        r = self.index[name]
        b = self.z.read(name)
        need(len(b) == r['bytes'] and sha(b) == r['sha256'], 'member SHA/size: ' + name)
        return b

    def identity(self, name):
        r = self.index[name]
        return dict(path=name, public_sha256=r['sha256'], public_bytes=r['bytes'],
                    original_sha256=r.get('original_sha256', r['sha256']),
                    original_bytes=r.get('original_bytes', r['bytes']),
                    byte_preserved=r['sha256'] == r.get('original_sha256', r['sha256']))


class ELF:
    def __init__(self, data):
        need(data[:6] == b'\x7fELF\x02\x01' and struct.unpack_from('<H', data, 18)[0] == 243,
             'expected little-endian ELF64 RISC-V')
        self.data = data
        phoff, shoff = struct.unpack_from('<QQ', data, 32)
        phsize, phnum, shsize, shnum, shstr = struct.unpack_from('<5H', data, 54)
        self.loads = []
        for i in range(phnum):
            kind, flags, off, va, pa, filesz, memsz, align = struct.unpack_from('<II6Q', data, phoff+i*phsize)
            if kind == 1:
                need(off+filesz <= len(data), 'truncated PT_LOAD')
                self.loads.append(dict(offset=off, address=va, filesz=filesz,
                                       memsz=memsz, flags=flags, sha256=sha(data[off:off+filesz])))
        self.symbols = {}
        sections = [struct.unpack_from('<II4QII2Q', data, shoff+i*shsize) for i in range(shnum)]
        for sec in sections:
            if sec[1] != 2:
                continue
            strings = sections[sec[6]]
            st = data[strings[4]:strings[4]+strings[5]]
            for off in range(sec[4], sec[4]+sec[5], sec[9]):
                name, info, other, ndx, value, size = struct.unpack_from('<IBBHQQ', data, off)
                end = st.find(b'\0', name)
                label = st[name:end].decode('utf-8')
                if label:
                    self.symbols[label] = value

    def at(self, address, size):
        if size == 0:
            return b'', None
        for p in self.loads:
            if p['address'] <= address and address+size <= p['address']+p['filesz']:
                off = p['offset'] + address-p['address']
                return self.data[off:off+size], off
        raise ValueError('address not file-backed by PT_LOAD: ' + hex(address))


def source_block(source, label):
    lines = source.splitlines()
    start = next((i for i, x in enumerate(lines) if x.strip() == label+':'), None)
    need(start is not None, 'assembly label missing: ' + label)
    out = []
    for line in lines[start:]:
        if out and (re.match(r'^\s*\.size\s+'+re.escape(label)+r'\s*,', line)
                    or (line and not line[0].isspace() and line.endswith(':'))):
            break
        out.append(line)
        need(len(out) < 512, 'unbounded source function')
    return '\n'.join(x for x in out if x.strip())


def material_selection(options):
    if options.selection:
        pinned(options.selection, options.selection_sha256)
        v = json.loads(Path(options.selection).read_bytes())
        need(v['schema'] == AC.SELECTION, 'selection schema')
        return AC.selection(v)
    need(options.materials and options.materials_sha256, 'supply pinned selection or materials BUNDLE')
    root = Path(options.materials)
    pinned(root/'BUNDLE.json', options.materials_sha256)
    bundle = json.loads((root/'BUNDLE.json').read_bytes())
    tables = {}
    for name in (AC.MATRIX, 'SAMPLES.tsv'):
        pinned(root/name, bundle['files'][name]['sha256'])
        tables[name] = list(csv.DictReader(io.StringIO((root/name).read_text(encoding='utf-8-sig')), delimiter='\t'))
    AC.tag(bundle);need(bundle['schema']==AC.BUNDLE,'typed A-only BUNDLE required')
    return AC.selection(dict(schema=AC.SELECTION,performance_scope=AC.SCOPE,performance_roles=AC.ROLES,
                source_bundle_sha256=options.materials_sha256,
                source_owner_sha256=bundle['source_owner']['sha256'],
                source_bundle_status=bundle['status'], formal33=bundle['formal33'],
                matrix=tables[AC.MATRIX], samples=tables['SAMPLES.tsv'],
                source_tables={n:bundle['files'][n]['sha256'] for n in tables}))


def raw_counter(raw, offset):
    need(0 <= offset and offset+640 <= len(raw), 'RAM record range')
    vals = struct.unpack_from('<16Q', raw, offset+512)
    keys = ['begin_cycle','end_cycle','begin_instret','end_instret','N','actual_entries',
            'setup_entries','candidate_index','role_code','phase','vl','vtype','vstart','vcsr','done','record_id']
    r = dict(zip(keys, vals))
    r['cycles'] = (r['end_cycle']-r['begin_cycle']) & MASK
    r['instret'] = (r['end_instret']-r['begin_instret']) & MASK
    r['record_sha256'] = sha(raw[offset:offset+640])
    return r


def navigate(options):
    arc = Archive(options.timing, options.timing_sha256)
    selection = material_selection(options)
    ident = options.config_id
    matrices = [r for r in selection['matrix'] if r['config_id'] == ident]
    need(len(matrices) == 1 and {r['configuration'] for r in matrices} == {'A'}, 'ID must have exactly one A timing row')
    samples = [r for r in selection['samples'] if r['config_id'] == ident]
    need(samples and all(r['ELF_sha256'] == samples[0]['ELF_sha256'] for r in samples), 'same actual A ELF across candidate/SUT samples required')
    need({r['configuration'] for r in samples} == {'A'}, 'A-only actual timing samples required')
    dis = arc.read('assembly/algorithms.dis').decode('utf-8')
    dis_words = {}
    for line in dis.splitlines():
        x = re.fullmatch(r'([0-9a-fA-F]{16})\s+([0-9a-fA-F]{8})\s+(.+)', line.strip())
        if x:
            dis_words[int(x[1],16)] = (int(x[2],16),line.strip())
    sources = {n:arc.read(n).decode('utf-8') for n in ('assembly/algorithms.S', 'assembly/ordered-library/overlay.S')}
    cache = {}
    rows = []
    for s in samples:
        rawsha = s['raw_artifact'].removeprefix('sha-')
        hits = [(key,run) for key,run in arc.meta['runs'].items()
                if run['job'].endswith('-'+s['configuration']) or ('-'+s['configuration']+'-s') in run['job']]
        hits = [(key,run) for key,run in hits if any(x['path'].endswith('/observed.raw') and x['sha256']==rawsha for x in run['members'])]
        need(len(hits) == 1, 'raw/role must resolve to exactly one PLAN/job')
        key, run = hits[0]
        need(key == run['plan_sha256']+'/'+run['job'], 'qualified run identity')
        base = 'captured/'+key+'/'
        fxroot = 'fixtures/'+run['fixture_sha256']+'/'
        if key not in cache:
            raw = arc.read(base+'observed.raw')
            receipt = json.loads(arc.read(base+'receipt.json'))
            fx = json.loads(arc.read(fxroot+'fixture.json'))
            elf = ELF(arc.read(fxroot+'thin.elf'))
            need(arc.identity(fxroot+'thin.elf')['original_sha256'] == s['ELF_sha256'], 'original ELF join')
            need(receipt['raw']['sha256']==sha(raw) and receipt['fixture']['sha256']==run['fixture_sha256'], 'receipt input binding')
            need(receipt['configuration']==s['configuration'] and not receipt['synthetic'] and receipt['producer']=='whole-core-difftest', 'actual producer/role')
            need(receipt['reference']['sha256']==arc.meta['reference_sha256'], 'common historical reference')
            need(receipt['emu']['sha256']==arc.meta['products'][s['configuration']], 'actual emulator')
            proc=json.loads(arc.read(base+'process-result.json'))
            need(proc['exit_code']==0 and not proc['timed_out'] and not proc['interrupted'] and not proc['launch_error'], 'process did not finish normally')
            need(arc.read(base+'run.exit').strip()==b'0', 'child exit')
            plan = next(p for p in arc.meta['plans'] if p['sha256']==run['plan_sha256'])
            arc.read(plan['public_member']['path'])
            need(plan['fixture_sha256_by_job'][run['job']]==run['fixture_sha256'], 'PLAN fixture binding')
            cache[key] = raw,receipt,fx,elf
        raw, receipt, fx, elf = cache[key]
        offset, eo = int(s['raw_offset']), int(s['empty_raw_offset'])
        need(s['empty_raw_artifact']==s['raw_artifact'], 'empty control must be same raw in this navigator')
        rec = next(r for r in fx['records'] if r['offset']==offset)
        er = next(r for r in fx['records'] if r['offset']==eo)
        observed = next(r for r in receipt['rows'] if r['record_offset']==offset)
        need(rec['config_id']==ident and er['config_id']==ident and er['role']=='empty', 'same-ID matching empty')
        need(rec.get('sample_index',0)==er.get('sample_index',0)==int(s['sample_index']), 'matched sample index')
        need(rec['phase']==er['phase']==1 and rec['N']==er['N']==int(s['N']), 'matched measured phase and N')
        need((rec['role']=='custom' and s['variant']=='VDOT') or (rec['role']=='rvv' and s['candidate']==rec['candidate']), 'candidate/variant binding')
        c, e = raw_counter(raw,offset), raw_counter(raw,eo)
        for a, b in [('raw_cycles',c['cycles']),('empty_cycles',e['cycles']),('net_cycles',c['cycles']-e['cycles']),
                     ('actual_instret',c['instret']),('expected_instret',rec['expected_instret_delta_no_offset']),('setup_count',c['setup_entries'])]:
            need(int(s[a])==b, 'table/RAM mismatch: '+a)
        need(c['cycles']==observed['cycles'] and c['instret']==observed['retired'], 'receipt/RAM counters')
        need(c['instret']==rec['expected_instret_delta_no_offset'], 'expected retired count')
        need([c[k] for k in ['N','actual_entries','setup_entries','candidate_index','role_code','phase','vl','vtype','vstart','vcsr','done','record_id']]
             == [rec['N'],rec['N'],rec['setup_expected'],rec['candidate_index'],0 if rec['role']=='rvv' else 1,
                 rec['phase'],rec['post_vl'],rec['post_vtype'],0,5,1,rec['id']], 'RAM counts/CSR/completion')
        need(e['N']==c['N'] and e['actual_entries']==c['N'] and e['role_code']==2 and e['done']==1, 'empty control counters')
        expected,_ = elf.at(rec['expected_address'],rec['expected_bytes'])
        vd=raw[offset+128:offset+128+rec['expected_bytes']]
        need(vd==expected and vd.hex()==observed['output_vd'] and observed['output_pass'], 'archived endpoint bytes')
        body, boff = elf.at(rec['step_address'],rec['step_words']*4)
        setup, soff = elf.at(rec['setup_address'],rec['setup_words']*4)
        need(sha(body)==s['body_sha256'] and sha(setup)==s['setup_sha256'], 'ELF body/setup digest')
        source_name = 'assembly/algorithms.S' if rec['role']=='rvv' else 'assembly/ordered-library/overlay.S'
        label = 'r4_%04d_step'%rec['candidate_index'] if rec['role']=='rvv' else rec['custom_stub']
        # The thin image embeds original algorithm bytes with .incbin, so its
        # symbol table does not contain the base r4_* labels. The archived
        # address/word/label listing supplies that join; overlay stubs have real
        # symbols in this ELF. Do not invent a base-image ELF symbol.
        if rec['role']=='custom':
            need(elf.symbols.get(label)==rec['step_address'], 'overlay ELF symbol/function binding')
        words=[]
        for i in range(0,len(body),4):
            addr=rec['step_address']+i
            word=struct.unpack_from('<I',body,i)[0]
            item=dict(address=hex(addr),word='0x%08x'%word)
            if rec['role']=='rvv':
                need(addr in dis_words and dis_words[addr][0]==word
                     and dis_words[addr][1].split()[-1]==label+'+'+str(i), 'archived address/word/label mismatch')
                item['archived_disassembly']=dis_words[addr][1]
            words.append(item)
        setup_navigation=dict(address=hex(rec['setup_address']),ELF_offset=soff,bytes=len(setup),sha256=sha(setup))
        if setup:
            setup_label='r4_%04d_setup'%rec['candidate_index']
            need(rec['role']=='rvv', 'unexpected custom setup')
            setup_navigation['label']=setup_label
            setup_navigation['assembly_source']=source_block(sources['assembly/algorithms.S'],setup_label)
            setup_navigation['archived_disassembly']=[]
            for i in range(0,len(setup),4):
                addr=rec['setup_address']+i
                need(addr in dis_words and dis_words[addr][0]==struct.unpack_from('<I',setup,i)[0]
                     and dis_words[addr][1].split()[-1]==setup_label+'+'+str(i), 'setup address/word/label mismatch')
                setup_navigation['archived_disassembly'].append(dis_words[addr][1])
        rows.append(dict(configuration=s['configuration'],variant=s['variant'],candidate=s['candidate'],
            N=rec['N'],sample_index=int(s['sample_index']),protocol=s['protocol'],
            plan_sha256=run['plan_sha256'],job=run['job'],identity=key,
            original_capsule_sha256=run['original_capsule_sha256'],scheduler=run['scheduler'],
            receipt=arc.identity(base+'receipt.json'),raw=arc.identity(base+'observed.raw'),
            raw_offset=offset,empty_raw_offset=eo,raw_record_sha256=c['record_sha256'],
            original_ELF_sha256=s['ELF_sha256'],ELF=arc.identity(fxroot+'thin.elf'),
            fixture=arc.identity(fxroot+'fixture.json'),PT_LOAD=elf.loads,
            counters=c,empty_counters=e,net_cycles=c['cycles']-e['cycles'],cycles_per_macro=(c['cycles']-e['cycles'])/rec['N'],
            endpoint_vd=vd.hex(),endpoint_matches_archived_expected=True,
            assembly=arc.identity(source_name),assembly_label=label,assembly_source=source_block(sources[source_name],label),
            symbol_binding='archived address/word/label listing; base labels absent from thin ELF' if rec['role']=='rvv' else 'thin ELF symbol table',
            body=dict(address=hex(rec['step_address']),ELF_offset=boff,bytes=len(body),sha256=sha(body),words=words),
            setup=setup_navigation,
            reference_sha256=receipt['reference']['sha256'],emu_sha256=receipt['emu']['sha256']))
    return dict(schema='vdot-review-id-navigation-aonly-v1',status='ARCHIVED_SAMPLE_JOINS_PASS',config_id=ident,
        performance_scope=AC.SCOPE,performance_roles=AC.ROLES,
        timing_zip_sha256=options.timing_sha256,archive_scope=arc.meta['scope'],
        archive_expected_runs=arc.meta['expected_runs'],archive_observed_runs=arc.meta['observed_runs'],
        archive_pending_runs=len(arc.meta['pending_jobs']),
        source_bundle_sha256=selection['source_bundle_sha256'],source_bundle_status=selection['source_bundle_status'],
        source_owner_sha256=selection['source_owner_sha256'],source_tables=selection['source_tables'],
        material_formal33=selection['formal33'],matrix=[{k:v for k,v in r.items() if k!='source_owner'} for r in matrices],
        samples=rows,formal_acceptance_issued_by_this_tool=False,
        verification_scope='selected table/receipt/RAM counter, endpoint and ELF/assembly joins; no full semantic oracle or formal campaign acceptance',
        new_builds=0,new_DUT_runs=0,VM_operations=0)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--timing',type=Path,required=True)
    p.add_argument('--timing-sha256',required=True)
    p.add_argument('--id',dest='config_id',required=True)
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--selection',type=Path)
    g.add_argument('--materials',type=Path)
    p.add_argument('--selection-sha256')
    p.add_argument('--materials-sha256',help='SHA of BUNDLE.json')
    a=p.parse_args()
    try:
        result=navigate(a)
    except (ValueError,KeyError,StopIteration,struct.error,zipfile.BadZipFile) as e:
        print(json.dumps(dict(status='REJECTED',reason=str(e)),ensure_ascii=False))
        return 2
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
