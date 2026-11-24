"""Подготовка E020 до ADB7 и публикация девяти коэффициентов после него."""
from itertools import product
import json
import argparse
from hashlib import sha256
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory


DESTINATIONS = (0xCB3E, 0xCB8B, 0xCBD8, 0xCB54, 0xCBA1, 0xCBEE, 0xCB6F, 0xCBBC, 0xCC09)


def main():
    memory = Memory(flat_action())
    sim = Simulator(memory)
    counts = dict(offsets=0, skipped_offsets=0, coefficients=0)

    def run(entry, stops, writes, stack):
        sim.registers[:] = get_registers({'PC': entry, 'SP': 0xBFFE}, None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(85):
            if sim.registers[PC] in stops:
                break
            sim.run()
        memory.recording = False
        assert sim.registers[PC] in stops and sim.registers[SP] == stack
        assert memory.writes == writes, (entry, memory.writes, writes)

    def approach(value, target):
        delta = (target - value) & 255
        return (value + (1 if 0 < delta < 128 else -1 if delta else 0)) & 255

    def setup(x, y, inhibit):
        memory[0xE021] = inhibit
        memory[0x9B19:0x9B1B] = [x, y]
        triple = [x ^ 255, y ^ 128, inhibit ^ 37]
        memory[0x9B95:0x9B98] = triple
        writes = []
        if not inhibit:
            writes.extend(((0x9B19, approach(x, 0x77)), (0x9B1A, approach(y, 0x2B))))
        writes.extend(((0xE021, 0), (0xED83, 0), (0x9B12, triple[0]), (0x9B13, triple[1]),
                       (0x9B14, triple[2]), (0xBFFC, 0x5D), (0xBFFD, 0xE0)))
        run(0xE020, (0xADB7,), writes, 0xBFFC)
        counts['skipped_offsets' if inhibit else 'offsets'] += 1

    for x, y in product(range(256), repeat=2):
        setup(x, y, 0)
    for inhibit in range(1, 256):
        setup(inhibit, inhibit ^ 255, inhibit)
    for index, value, mode in product(range(9), range(256), (0, 1, 2, 255)):
        coefficients = [(position * 83 + value * 7) & 255 for position in range(9)]
        coefficients[index] = value
        for position, coefficient in enumerate(coefficients):
            memory[0x9B01 + position * 2] = coefficient
        memory[0x9B81] = mode
        writes = [(address, 0x81 if coefficient == 0x80 else coefficient)
                  for address, coefficient in zip(DESTINATIONS, coefficients)]
        target, return_low = (0x6B16, 0xCB) if mode == 1 else (0x6A6E, 0xC8)
        writes.extend(((0xBFFC, return_low), (0xBFFD, 0xE0)))
        run(0xE05D, (target,), writes, 0xBFFC)
        counts['coefficients'] += 1
    report = dict(passed=True, total_cases=sum(counts.values()), outcomes=counts,
                  actual_adb7_executed=False, assembly_executed=False, native_execution=False)
    payload = json.dumps(report, indent=2) + '\n'
    (ROOT / 'Tools/Disasm/Reports/ActionRenderFrameSetupVerification.json').write_text(payload, encoding='utf-8')
    print(payload)


def check_mode_flag():
    """Точное формирование ModeBits по E135..E144, до загрузки IY и проекции.

    Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#производитель-modebits
    """
    from CheckFighterRepeatFlags import Writes
    from skoolkit.simutils import A,B,F,R,T
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    memory=Writes(flat_action());sim=Simulator(memory);expected_memory=bytearray(memory)
    checked=[]
    for group in json.loads(flow_bytes):
        if group['name']!='Action':continue
        for row in group['instructions']:
            if not 0xE135<=row['address']<0xE145:continue
            pc=row['address'];raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert bytes(memory[pc:pc+len(raw)])==disk[offset:offset+len(raw)]==raw
            checked.append(dict(PC=pc,hex=row['hex'],operation=row['operation']))
    assert len(checked)==8
    cases=one=0
    def check(phase0,phase2,old,af):
        nonlocal cases,one
        memory.recording=False
        for address,value in ((0x9B12,phase0),(0x9B14,phase2),(0x9B8D,old)):
            memory[address]=value;expected_memory[address]=value
        initial=get_registers(dict(PC=0xE135,SP=0xBFFE,HL=0x1357,DE=0x247A,BC=0x36C9,
            AF=af,IX=0xABCD,IY=0x5C3A,
            **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
        initial[R]=(cases*73+19)&255;initial[T]=cases%1000
        initial[14]=(cases*19)&255;initial[26],initial[27]=cases&1,cases%3
        sim.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(9):
            if sim.registers[PC]==0xE145:break
            sim.run()
        else:raise AssertionError('Производитель ModeBits не достиг границы')
        memory.recording=False
        mode=int((phase0|phase2)==0);wanted=initial.copy()
        wanted[A],wanted[F],wanted[B]=mode,0x44,phase2
        wanted[R]=(initial[R]&128)|((initial[R]+(7 if mode else 8))&127)
        wanted[T]=initial[T]+(66 if mode else 65);wanted[PC]=0xE145
        assert list(sim.registers)==list(wanted),(phase0,phase2,old,af)
        assert memory.writes==[(0x9B8D,mode)]
        expected_memory[0x9B8D]=mode
        cases+=1;one+=mode
    # Полное произведение фаз, определяющих режим.
    for p0,p2 in product(range(256),repeat=2):check(p0,p2,(p0*73+p2*19)&255,(p0<<8)|p2)
    # Все входные AF на нулевых и ненулевых комбинациях фаз.
    for af,(p0,p2) in product(range(65536),((0,0),(0,1),(1,0),(255,255))):check(p0,p2,af>>8,af)
    # Каждый прежний байт режима в обеих выходных ветвях.
    for old,(p0,p2) in product(range(256),((0,0),(1,2))):check(p0,p2,old,0xA55A)
    assert cases==328192 and bytes(memory)==expected_memory
    source='Source/Action/RenderSceneFrame.asm'
    report=dict(passed=True,cases=cases,one_axis=one,three_axis=cases-one,
        original_disk_sha256=manifest['sha256'],source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckFighterRepeatFlags.py').read_bytes()).hexdigest(),
        documented_source_sha256={source:sha256((ROOT/source).read_bytes()).hexdigest()},
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_instructions=checked,
        all_Phase0_Phase2_pairs=True,all_AF_values_on_four_phase_profiles=True,
        all_previous_ModeBits_values_on_both_branches=True,all_registers_including_T_R_I_IFF_IM_checked=True,
        exact_single_byte_write_checked=True,final_full_RAM_checked=True,previous_ModeBits_preserved=False,
        full_joint_input_cartesian_domain_exhausted=False,following_projection_and_queue_executed=False,
        contention_IRQ_and_NMI_excluded=True,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/RenderHeaderModeProducerVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:report[k] for k in ('passed','cases','one_axis','three_axis')}))


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--mode-flag',action='store_true')
    args=parser.parse_args()
    if args.mode_flag:check_mode_flag()
    else:main()
