"""Парное исполнение коэффициентов и матрицы для всех байтов ModeBits.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#парное-исполнение-всех-байтов-modebits
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckMusic import Simulator, get_registers, PC

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    flat = flat_action()
    raw_flow = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(raw_flow)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']:row for row in manifest['entries']}
    copies = []
    for region in ('Action','ThreeD'):
        rows = [row for group in flow if group['name']==region for row in group['instructions']
                if 0xC99B <= row['address'] < 0xCEE3]
        code = bytearray()
        for row in rows:
            data = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(data)] == data
            assert bytes(flat[row['address']:row['address']+len(data)]) == data
            code.extend(data)
        assert len(code) == 0xCEE3-0xC99B
        copies.append(bytes(code))
    assert copies[0] == copies[1]
    banks = [bytearray(16384) for _ in range(8)]
    for bank,origin in ((5,0x4000),(2,0x8000),(0,0xC000)):
        banks[bank][:] = bytes(flat[origin:origin+16384])
    memory = RecordedBanks(banks=[bank.copy() for bank in banks],out7ffd=16)
    cpu = Simulator(memory)
    touched = set()
    cases = 0
    distinguished_bit0_profiles = 0
    phases = tuple(dict.fromkeys((0,a,0) for a in (0,1,63,64,65,127,128,129,191,192,193,255)))
    phases += tuple((a,(a*73+5)&255,(127-a)&255) for a in (1,63,64,127,128,191,192,255))
    for entry in (0xC99B,0xCB23):
        for phase in phases:
            baseline = {}
            for mode in range(256):
                memory.recording = False
                for bank,offset in touched:
                    memory.banks[bank][offset] = banks[bank][offset]
                for index,value in enumerate(phase):
                    memory[0x9B12+index] = value
                memory[0x9B8D] = mode
                memory[0xBFFE],memory[0xBFFF] = 255,63
                cpu.registers[:] = get_registers(dict(PC=entry,SP=0xBFFE,AF=0xA5FF,
                    HL=0x1357,DE=0x2468,BC=0x369C,IX=0xABCD,IY=0x5C3A,
                    **{'^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC}),None,False)
                memory.writes = []
                memory.recording = True
                for step in range(1000):
                    if cpu.registers[PC] == 0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError(('Нет возврата',hex(entry),phase,mode))
                memory.recording = False
                touched = {(bank,offset) for bank,offset,value in memory.writes}
                # Сравнение полного RAM исключает только намеренно разный входной ModeBits.
                current_banks = [bytes(bank) for bank in memory.banks]
                shared = bytearray(current_banks[2])
                shared[0x1B8D] = mode&1
                current_banks[2] = bytes(shared)
                signature = sha256(b''.join(current_banks)
                    +json.dumps(list(cpu.registers)).encode()
                    +json.dumps(memory.writes).encode()).hexdigest()
                if mode < 2:
                    baseline[mode] = signature
                assert signature == baseline[mode&1],(hex(entry),phase,mode)
                cases += 1
            distinguished_bit0_profiles += baseline[0] != baseline[1]
    assert distinguished_bit0_profiles == 2*len(phases)
    return dict(passed=True,cases=cases,phase_profiles=phases,all_256_mode_bytes=True,
        identical_bit0_pairs_share_all_registers_RAM_and_write_sequence=True,
        RAM_comparison_excludes_only_input_ModeBits_upper_bits=True,
        instruction_copies_Action_ThreeD_identical=True,entry_points=[0xC99B,0xCB23],
        bit0_positive_control_distinguished_profiles=distinguished_bit0_profiles,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(raw_flow).hexdigest(),
        dependency_sha256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in (
            'Tools/Disasm/Research/CheckActionParameterActivation.py',
            'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py')},
        selected_phases_and_original_numeric_immediates_only=True,
        CPU_execution=True,all_numeric_inputs_exhausted=False,
        other_consumers_or_global_upper_bit_nonuse_proved=False,
        IRQ_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/RenderModeUpperBitsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=result['cases'])))
