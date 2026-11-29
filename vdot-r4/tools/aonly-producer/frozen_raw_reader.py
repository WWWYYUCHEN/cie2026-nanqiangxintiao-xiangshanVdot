"""Existing pure ELF/counter readers; original arithmetic unchanged."""
import hashlib,struct
MASK=(1<<64)-1
def sha(b):return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok:raise ValueError(msg)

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
