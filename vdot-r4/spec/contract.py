"""Reproduce the signed VDOT r3.0 encoding and legal-configuration tables."""

import argparse
import csv
from fractions import Fraction
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent
MASK = 0xFC00707F
PREFIX = 0xB000000B
VLEN, ELEN = 128, 64
FUNCT3 = {"vv": 2, "vx": 4, "vi": 3, "vs": 0, "wv": 1, "wx": 5, "wi": 6}
SOURCES = {"vv": "vs1", "vx": "rs1", "vi": "simm5", "vs": "vs1",
           "wv": "vs1", "wx": "rs1", "wi": "simm5"}
SPLIT = {"vv": "VEC_VVV", "vx": "VEC_VXV", "vi": "VEC_VXV", "vs": "reduction-tree",
         "wv": "wide-vector-source", "wx": "wide-i2v-source", "wi": "wide-i2v-source"}
MODES = {"OW": 0, "AC": 1}
LMULS = {"mf8": (Fraction(1, 8), 5), "mf4": (Fraction(1, 4), 6),
         "mf2": (Fraction(1, 2), 7), "m1": (Fraction(1), 0), "m2": (Fraction(2), 1),
         "m4": (Fraction(4), 2), "m8": (Fraction(8), 3)}
SUFFIX_BY_FUNCT3 = {value: suffix for suffix, value in FUNCT3.items()}


def match(suffix, mode):
    return PREFIX | (MODES[mode] << 26) | (FUNCT3[suffix] << 12)


def encode(suffix, mode, vd, vs2, source1, vm=1):
    if not (0 <= vd <= 31 and 0 <= vs2 <= 31 and vm in (0, 1)):
        raise ValueError("vd/vs2 must be in 0..31; vm must be 0 or 1")
    if SOURCES[suffix] == "simm5":
        if not -16 <= source1 <= 15:
            raise ValueError("simm5 must be in -16..15")
    elif not 0 <= source1 <= 31:
        raise ValueError("source register must be in 0..31")
    return match(suffix, mode) | (vm << 25) | (vs2 << 20) | ((source1 & 31) << 15) | (vd << 7)


def decode(word):
    if not 0 <= word <= 0xFFFFFFFF:
        raise ValueError("word must be an unsigned 32-bit instruction")
    if word & 0xF800007F != PREFIX:
        return None
    suffix = SUFFIX_BY_FUNCT3.get((word >> 12) & 7)
    if suffix is None:
        return None
    source = (word >> 15) & 31
    if SOURCES[suffix] == "simm5" and source >= 16:
        source -= 32
    return suffix, "AC" if word & (1 << 26) else "OW", (word >> 7) & 31, (word >> 20) & 31, source, (word >> 25) & 1


def mnemonic(suffix, mode):
    return f"{'vdotacc' if mode == 'AC' else 'vdot'}.{suffix}"


def read_tsv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def write_tsv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def encoding_rows():
    return [dict(suffix=suffix, mode=mode, mnemonic=mnemonic(suffix, mode),
                 match=f"0x{match(suffix, mode):08x}", mask=f"0x{MASK:08x}",
                 funct3=f"{FUNCT3[suffix]:03b}", mode_bit26=MODES[mode], opcode="0x0b",
                 source1_field=SOURCES[suffix], source1_bits="19:15", source2_bits="24:20",
                 destination_bits="11:7", mask_control_bit=25, uop_split=SPLIT[suffix])
            for suffix, mode in product(FUNCT3, MODES)]


def group_registers(base, emul):
    length = max(1, int(emul))
    if base % length or base + length > 32:
        raise ValueError(f"v{base} is not a legal base for EMUL {emul}")
    return list(range(base, base + length))


def byte_signed(byte):
    return byte - 256 if byte >= 128 else byte


def matrix_rows():
    r2 = {row["config_id"]: row for row in read_tsv(PREVIOUS / "config-matrix.tsv")}
    proposals = {row["config_id"]: row for row in read_tsv(PREVIOUS / "suffix-candidate-config-matrix.tsv")}
    for suffix, sew, (lmul_name, (lmul, lmul_bits)), mode in product(FUNCT3, (8, 16, 32, 64), LMULS.items(), MODES):
        wide = suffix.startswith("w")
        reduction = suffix == "vs"
        if sew > ELEN * min(lmul, 1) or (wide and (2 * sew > ELEN or 2 * lmul > 8)):
            continue
        config_id = f"v{VLEN}-el{ELEN}-e{sew}-{lmul_name}-{mode.lower()}-{suffix}"
        example = r2[config_id] if suffix in ("vv", "vx", "vi") else proposals[config_id]
        word = example.get("example_instruction") or example["example_word"]
        operation = decode(int(word, 16))
        assert operation[:2] == (suffix, mode), config_id
        _, _, vd, vs2, source1, vm = operation
        assert int(word, 16) == encode(*operation), config_id

        vs2_emul = lmul * (2 if wide else 1)
        vd_emul = Fraction(1) if reduction else lmul
        vs2_regs = group_registers(vs2, vs2_emul)
        vd_regs = group_registers(vd, vd_emul)
        vs1_regs = group_registers(source1, lmul) if SOURCES[suffix] == "vs1" else []
        assert not set(vs2_regs) & set(vs1_regs) if wide else True, config_id
        assert not set(vd_regs) & (set(vs2_regs) | set(vs1_regs)), config_id

        physical_slices = max(1, int(lmul))
        if reduction:
            arithmetic = 2 * physical_slices - 1
        elif wide and lmul >= 1 and sew != 8:
            arithmetic = 2 * physical_slices
        else:
            arithmetic = physical_slices
        broadcast = int(SOURCES[suffix] in ("rs1", "simm5"))
        assert arithmetic == int(example["arithmetic_uops"]), config_id
        assert arithmetic + broadcast == int(example["total_uops"]), config_id

        logical_bytes = int(VLEN * lmul) // 8
        element_bytes = sew // 8
        stride, payload, nominal = (16, 8, 32) if sew == 8 else (element_bytes, element_bytes, sew)
        x_bytes = bytes.fromhex(example["example_vs2_le"])
        y_bytes = bytes.fromhex(example.get("example_prepared_src1_le") or example["example_prepared_coefficient_le"])
        old_vd = bytes.fromhex(example["example_old_vd_le"])
        expected_vd = bytes.fromhex(example["example_expected_vd_le"])
        assert len(x_bytes) == len(vs2_regs) * (VLEN // 8), config_id
        assert len(old_vd) == len(expected_vd) == len(vd_regs) * (VLEN // 8), config_id
        assert len(y_bytes) >= logical_bytes, config_id
        if SOURCES[suffix] == "rs1":
            coefficient = example.get("example_rs1_value") or "0xfdfdfdfdfdfdfdfd"
            expected_element = (int(coefficient, 16) % (1 << sew)).to_bytes(element_bytes, "little")
        elif SOURCES[suffix] == "simm5":
            coefficient = str(source1)
            expected_element = (source1 % (1 << sew)).to_bytes(element_bytes, "little")
        else:
            coefficient = f"v{source1}"
            expected_element = None
        if expected_element is not None:
            assert y_bytes[:logical_bytes] == expected_element * (logical_bytes // element_bytes), config_id

        sums = []
        fields = []
        for group_start in range(0, logical_bytes, stride):
            span = min(stride, logical_bytes - group_start)
            partial_sum = 0
            for index in range(group_start, group_start + min(span, payload)):
                if wide:
                    element, offset = divmod(index, element_bytes)
                    byte_index = 2 * element_bytes * element + offset
                    x = byte_signed(x_bytes[byte_index]) + byte_signed(x_bytes[byte_index + element_bytes])
                else:
                    x = byte_signed(x_bytes[index])
                partial_sum += x * byte_signed(y_bytes[index])
            sums.append(partial_sum)
            fields.append((group_start, min(nominal // 8, span), span))
        if reduction:
            fields = [(0, max(32, sew) // 8, max(32, sew) // 8)]
            write_sums = [sum(sums)]
        else:
            write_sums = sums

        actual_example = bytearray(old_vd)
        write_bits = []
        zero_bits = []
        for (byte_offset, width, span), partial_sum in zip(fields, write_sums, strict=True):
            reg_offset, byte_in_reg = divmod(byte_offset, VLEN // 8)
            register = vd_regs[reg_offset]
            low_bit = 8 * byte_in_reg
            result_high = low_bit + 8 * width - 1
            write_bits.append(f"v{register}[{result_high}:{low_bit}]")
            if span > width:
                zero_bits.append(f"v{register}[{low_bit + 8 * span - 1}:{result_high + 1}]")
            accumulator = int.from_bytes(old_vd[byte_offset:byte_offset + width], "little") if mode == "AC" else 0
            actual_example[byte_offset:byte_offset + span] = ((partial_sum + accumulator) % (1 << (8 * width))).to_bytes(span, "little")
        assert actual_example == expected_vd and actual_example != old_vd, config_id

        vs1_align = max(1, int(lmul)) if vs1_regs else "-"
        yield dict(config_id=config_id, legacy_vv_id=example.get("legacy_vv_id", ""),
                   suffix=suffix, mode=mode, vlen=VLEN, elen=ELEN, sew=sew, lmul=lmul_name,
                   vlmax=logical_bytes // element_bytes, vtype_tu_mu=f"0x{((element_bytes.bit_length() - 1) << 3) | lmul_bits:02x}",
                   mnemonic=mnemonic(suffix, mode), match=f"0x{match(suffix, mode):08x}", mask=f"0x{MASK:08x}",
                   vs2_eew=sew * (2 if wide else 1), vs2_emul=vs2_emul,
                   vs2_group_regs=len(vs2_regs), vs2_alignment=len(vs2_regs),
                   source1_kind=SOURCES[suffix], vs1_eew=sew if vs1_regs else "-",
                   vs1_emul=lmul if vs1_regs else "-", vs1_group_regs=len(vs1_regs), vs1_alignment=vs1_align,
                   source1_arch_bits={"rs1": 64, "simm5": 5}.get(SOURCES[suffix], sew),
                   prepared_element_bits=sew, vd_eew=max(32, sew) if reduction else sew, vd_emul=vd_emul,
                   vd_group_regs=len(vd_regs), vd_alignment=len(vd_regs),
                   legal_overlap="vd-single-either-source" if reduction else "vd-low-vs2;vd-vs1-same-width;no-wv-vs1-vs2" if wide
                   else "vd-same-width-vector-source", masked_vd_v0="allowed" if reduction else "illegal",
                   result_field_count=len(fields), result_field_bits=";".join(write_bits),
                   active_group_zero_bits=";".join(zero_bits), uop_split=SPLIT[suffix],
                   arithmetic_uops=arithmetic, broadcast_uops=broadcast, total_uops=arithmetic + broadcast,
                   example_instruction=word, example_vs2=f"v{vs2}", example_source1=coefficient,
                   example_source1_register=f"x{source1}" if SOURCES[suffix] == "rs1" else "",
                   example_vd=f"v{vd}", example_policy="VL=VLMAX,vm=1,tu,mu,vstart=0", example_vm=vm,
                   example_vs2_le=x_bytes.hex(), example_prepared_src1_le=y_bytes.hex(), example_old_vd_le=old_vd.hex(),
                   example_exact_group_sums=";".join(map(str, sums)), example_result_sums=";".join(map(str, write_sums)),
                   example_expected_vd_le=expected_vd.hex())


def verify_and_write():
    encodings = encoding_rows()
    signatures = {(row["suffix"], row["mode"]): (row["match"], row["mask"]) for row in encodings}
    for name in ("encoding.tsv", "suffix-candidate-encoding.tsv"):
        for row in read_tsv(PREVIOUS / name):
            assert signatures[row["suffix"], row["mode"]] == (row["match"], row["mask"])
    for first, second in combinations(signatures.values(), 2):
        assert (int(first[0], 16) ^ int(second[0], 16)) & MASK
    roundtrips = 0
    for suffix, mode in product(FUNCT3, MODES):
        source_range = range(-16, 16) if SOURCES[suffix] == "simm5" else range(32)
        for fields in product(range(32), range(32), source_range, range(2)):
            assert decode(encode(suffix, mode, *fields)) == (suffix, mode, *fields)
            roundtrips += 1
    for mode in MODES:
        assert decode(PREFIX | (MODES[mode] << 26) | (7 << 12)) is None
    assert decode(0xB0002057) is None

    rows = list(matrix_rows())
    inputs = [PREVIOUS / name for name in ("SPEC.md", "encoding.tsv", "config-matrix.tsv",
                                          "SUFFIX-CANDIDATE-DESIGNS.md", "suffix-candidate-config-matrix.tsv",
                                          "suffix-candidate-encoding.tsv", "suffix-candidate-audit.json")]
    historical_ids = {row["config_id"] for path in (inputs[2], inputs[4]) for row in read_tsv(path)}
    assert len(rows) == len(historical_ids) == 266
    assert {row["config_id"] for row in rows} == historical_ids
    totals = {suffix: sum(row["suffix"] == suffix for row in rows) for suffix in FUNCT3}
    assert totals == {"vv": 44, "vx": 44, "vi": 44, "vs": 44, "wv": 30, "wx": 30, "wi": 30}
    write_tsv(HERE / "encoding.tsv", encodings)
    write_tsv(HERE / "config-matrix.tsv", rows)
    result = dict(level="host specification checks", checks=dict(disjoint_signature_pairs=91,
                  encoding_field_roundtrips=roundtrips, preserved_r2_encodings=6, preserved_r2_config_ids=132,
                  reserved_funct3=7, full_vd_examples_recomputed=len(rows), config_counts=totals),
                  input_sha256={f"../{path.name}": sha256(path.read_bytes()).hexdigest() for path in inputs})
    (HERE / "contract-check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    files = [HERE / n for n in ("SPEC.md", "contract.py", "encoding.tsv", "config-matrix.tsv", "contract-check.json",
                                "suffix-applicability.tsv")]
    (HERE / "MANIFEST.sha256").write_text("".join(f"{sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
                                               for path in files if path.exists()), encoding="ascii", newline="\n")
    print(f"Checked {roundtrips:,} instruction fields and {len(rows)} legal configuration rows")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action")
    encode_cmd = actions.add_parser("encode")
    encode_cmd.add_argument("suffix", choices=FUNCT3)
    encode_cmd.add_argument("mode", choices=MODES)
    encode_cmd.add_argument("vd", type=int)
    encode_cmd.add_argument("vs2", type=int)
    encode_cmd.add_argument("source1", type=int)
    encode_cmd.add_argument("--vm", type=int, choices=(0, 1), default=1)
    decode_cmd = actions.add_parser("decode")
    decode_cmd.add_argument("word", type=lambda value: int(value, 0))
    args = parser.parse_args()
    if args.action == "encode":
        print(f".word 0x{encode(args.suffix, args.mode, args.vd, args.vs2, args.source1, args.vm):08x}")
    elif args.action == "decode":
        print(json.dumps(decode(args.word)))
    else:
        verify_and_write()


if __name__ == "__main__":
    main()
