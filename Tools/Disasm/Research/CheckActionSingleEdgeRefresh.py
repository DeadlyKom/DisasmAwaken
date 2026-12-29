"""Полный C941, точные M1 и R вместе с реальными Case-путями.

Документация: ../../../Docs/ActionSingleEdge.md#точный-r-полного-одиночного-ребра
"""
import argparse
from collections import Counter
from hashlib import sha256
import json,random
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers,PC,SP
from CheckStationFlightCycle import payload
from InspectZ80 import decoder
from ReferenceActionClipping import Clipping


def main(unconditional_branch=False):
    flat=flat_action();base=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    base[5],base[2],base[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    if unconditional_branch:base[0][0xC94B-0xC000]=0x18
    m=RecordedBanks(banks=[bytearray(b) for b in base],out7ffd=16);s=Simulator(m)
    ops={i.address:dict(operation=i.operation,hex=i.bytes.hex()) for i in decoder(flat).disassemble(0xC07A,0xC477,'h')}
    counts=Counter();touched=set();maximum=0
    def check(first,second,seen):
        nonlocal touched,maximum
        m.recording=False
        for bank,index in touched:m.banks[bank][index]=base[bank][index]
        for address,(x,y) in ((0xCF0B,first),(0xCF1B,second)):
            code=(2 if x<0 else 1 if x>255 else 0)|(8 if y<0 else 4 if y>95 else 0)
            data=(x&65535).to_bytes(2,'little')+(y&65535).to_bytes(2,'little')+bytes((((code^15)<<4)|code,))
            for i,value in enumerate(data):m[address+i]=value
        m[0xCF07]=seen;m[0x9BA3]=0xA5;m[0xCF03]=0x5A;m[0xBFFE],m[0xBFFF]=255,63
        serial=counts.total()
        initial=get_registers({'AF':serial&65535,'HL':0x1357,'DE':0x2468,'BC':(serial*73)&65535,'IX':0xABCD,'IY':0x5C3A,
            '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'SP':0xBFFE,'PC':0xC941},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,serial*73&255,serial&1,serial%3
        oracle=Clipping(m.banks,initial,ops,PC,SP);oracle.single_edge()
        s.registers[:]=initial;m.writes=[];m.recording=True
        measured_m1=0
        for _ in range(2000):
            if s.registers[PC]==0x3FFF:break
            before=s.registers[15];s.run();increment=(s.registers[15]-before)&127
            assert increment in (1,2);measured_m1+=increment
        else:raise AssertionError('возврат одиночного ребра')
        assert measured_m1==oracle.refresh_m1,(first,second,seen,measured_m1,oracle.refresh_m1)
        m.recording=False
        compared=(*range(13),14,15,*range(16,24),PC,26,27)
        assert all(oracle.r[i]==s.registers[i] for i in compared),(first,second,seen,[(i,oracle.r[i],s.registers[i]) for i in compared if oracle.r[i]!=s.registers[i]])
        assert all(a==b for a,b in zip(oracle.banks,m.banks)),('RAM',first,second,seen)
        assert Counter(oracle.writes)==Counter(m.writes),('write multiplicity',first,second,seen)
        touched={(bank,index) for bank,index,value in m.writes}
        counts['special' if oracle.special else 'normal']+=1;maximum=max(maximum,m[0x9BA3])
    # Проверка всех девяти зон и полного байта прежних отметок, в том числе перестановки внутренней точки.
    representatives=[(x,y) for x in (-64,7,319) for y in (-64,11,159)]
    for first in representatives:
        for second in representatives:
            for seen in range(256):check(first,second,seen)
    rng=random.Random(0xC941)
    for _ in range(4096):check(tuple(rng.randrange(-512,768) for _ in range(2)),tuple(rng.randrange(-512,768) for _ in range(2)),rng.randrange(256))
    report=dict(passed=True,total_cases=counts.total(),exits=dict(counts),maximum_output_bytes_in_series=maximum,
        all_zone_pairs_and_corner_bytes=True,inside_first_swap_checked=not unconditional_branch,inside_first_swap_suppressed=unconditional_branch,corner_block_forced_to_one=True,
        all_final_registers_including_R_proved=True,full_M1_count_compared=True,exact_T_claimed=False,all_physical_ram_bytes_proved=True,write_multiplicity_proved=True,
        real_helpers_without_stubs=True,unconditional_C94B_branch=unconditional_branch,independent_geometry_proof=False,all_joint_inputs_exhausted=False,
        refresh_and_timing_independently_checked=False,assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/('Tools/Disasm/Reports/ActionSingleEdgeUnconditionalRefreshVerification.json' if unconditional_branch else 'Tools/Disasm/Reports/ActionSingleEdgeRefreshVerification.json')).write_bytes((json.dumps(report,indent=2)+'\n').encode('utf-8'));print(json.dumps(report,indent=2))


def check_seen_upper_nibble():
    flat = flat_action()
    overlay = payload(19)
    assert len(overlay) == 8224 and overlay == bytes(flat[0xC000:0xE020])
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][:], banks[2][:], banks[0][:] = flat[0x4000:0x8000], flat[0x8000:0xC000], flat[0xC000:]
    primary = RecordedBanks(banks=[bank.copy() for bank in banks], out7ffd=16)
    overlay_memory = RecordedBanks(banks=[bank.copy() for bank in banks], out7ffd=16)
    overlay_memory.banks[0][:len(overlay)] = overlay
    cpus = Simulator(primary), Simulator(overlay_memory)
    points = [(x, y, horizontal | vertical)
              for x, horizontal in ((-64, 2), (7, 0), (319, 1))
              for y, vertical in ((-64, 8), (11, 0), (159, 4))]
    initial = get_registers(dict(PC=0xC941, SP=0xBFFE, AF=0xA55A, BC=0x7341, DE=0x2518,
                                 HL=0x3824, IX=0xABCD, IY=0x5C3A), None, False)
    flags_address = 0xCF07
    flags_offset = flags_address - 0xC000

    def run(cpu, first, second, seen):
        memory = cpu.memory
        memory.recording = False
        for address, (x, y, code) in zip((0xCF0B, 0xCF1B), (first, second)):
            data = ((x & 65535).to_bytes(2, 'little') + (y & 65535).to_bytes(2, 'little')
                    + bytes((((code ^ 15) << 4) | code,)))
            for offset, value in enumerate(data):
                memory[address + offset] = value
        memory[flags_address], memory[0xCF03], memory[0x9BA3] = seen, 0x5A, 0xA5
        memory[0xBFFE], memory[0xBFFF] = 255, 63
        memory.writes = []
        memory.recording = True
        cpu.registers[:] = initial
        path = []
        for _ in range(2000):
            pc = cpu.registers[PC]
            if pc == 0x3FFF:
                break
            path.append(pc)
            cpu.run()
        else:
            raise AssertionError(('Не завершено одиночное ребро', first, second, seen))
        memory.recording = False
        assert cpu.registers[SP] == 0xC000
        flags = memory[flags_address]
        assert (flags & 0xF0) == (seen & 0xF0)
        visits = sum(1 for bank, offset, _ in memory.writes if (bank, offset) == (0, flags_offset))
        writes = [(bank, offset, value & 15 if (bank, offset) == (0, flags_offset) else value)
                  for bank, offset, value in memory.writes]
        memory[flags_address] &= 15
        return path, tuple(cpu.registers), writes, visits

    cases = flag_writes = 0
    for first in points:
        for second in points:
            for low in range(16):
                original = run(cpus[0], first, second, low)
                # Восстанавливаем начальные страницы перед каждым исполнением второй физической копии.
                for high in range(0, 256, 16):
                    for target, source in zip(overlay_memory.banks, banks):
                        target[:] = source
                    overlay_memory.banks[0][:len(overlay)] = overlay
                    result = run(cpus[1], first, second, low | high)
                    assert result == original, (first, second, low, high)
                    assert overlay_memory.banks == primary.banks
                    cases += 1
                    flag_writes += result[-1]
                for target, source in zip(primary.banks, banks):
                    target[:] = source
    assert cases == 20736 and flag_writes > 0
    report = dict(passed=True, base_slot=17, overlay_slot=19, overlay_sha256=sha256(overlay).hexdigest(),
        entry=0xC941, zone_pairs=81, low_nibbles=16, upper_nibbles=16, comparisons=cases,
        seen_flag_writes=flag_writes, actual_input_codes_match_coordinates=True,
        execution_path_full_final_registers_and_write_order_equal=True,
        all_banks_equal_excluding_preserved_seen_upper_nibble=True,
        overlay_disk_payload_mapped_at_0xC000=True, original_overlay_loader_executed=False,
        IRQ_executed=False, assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/ClipSingleEdgeSeenUpperNibbleVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seen-upper-nibble', action='store_true')
    args = parser.parse_args()
    if args.seen_upper_nibble:
        result = check_seen_upper_nibble()
        print(f"Совпали {result['comparisons']} сравнений одиночного ребра ACTION и 3DPART")
    else:
        main()
