"""Четырнадцатая широкая координата поверх полётных индексов транспорта.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#индексы-как-младшее-слово-широкой-координаты
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, PC

ROOT = Path(__file__).resolve().parents[3]


class Memory(bytearray):
    recording = False
    def __getitem__(self,address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address,int) and address in (0x9BCB,0x9BCC):
            self.reads.append((self.cpu.registers[PC],address,value))
        return value
    def __setitem__(self,address,value):
        if self.recording and isinstance(address,int) and address in (0x9BCB,0x9BCC):
            self.writes.append((self.cpu.registers[PC],address,value))
        super().__setitem__(address,value)


def inspect():
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    count_proof_path = ROOT/'Tools/Disasm/Reports/WideVectorCountDomainVerification.json'
    count_proof_bytes = count_proof_path.read_bytes()
    count_proof = json.loads(count_proof_bytes)
    assert count_proof['passed'] and count_proof['returned_A']==list(range(7))
    assert count_proof['original_disk_sha256']==manifest['sha256']
    assert count_proof['source_script_sha256']==sha256((ROOT/'Tools/Disasm/Research/CheckWideVectorCountDomain.py').read_bytes()).hexdigest()
    entries = {row['slot']:row for row in manifest['entries']}
    code = {row['address']:row for group in flow if group['name']=='Action'
            for row in group['instructions'] if 0x688A<=row['address']<0x6950}
    baseline = flat_action()
    for pc,row in code.items():
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw and bytes(baseline[pc:pc+len(raw)])==raw
    assert 0x9B27+13*12+8 == 0x9BCB
    witnesses = []
    cases = 0
    for count in (13,14):
        for ship in (0,1,6,255):
            for skimmer in range(256):
                for high_word in (0,65535):
                    memory = Memory(baseline)
                    memory[0x688B] = count
                    # Подготовка нулевых аргументов даёт исходный шаг +1 по каждой оси.
                    for address in (0xE5B3,0xE5D2,0xE5ED):
                        memory[address:address+2] = bytes(2)
                    initial = ship+256*skimmer+(high_word<<16)
                    memory[0x9BCB:0x9BCF] = initial.to_bytes(4,'little')
                    expected = bytearray(memory)
                    # Расчёт независимого результата каждой 32-битной компоненты.
                    for address in range(0x9B27,0x9B27+count*12,4):
                        value = int.from_bytes(expected[address:address+4],'little')
                        expected[address:address+4] = ((value-1)&0xFFFFFFFF).to_bytes(4,'little')
                    for address in (0x68D5,0x68FD,0x6925):
                        expected[address:address+2] = bytes((1,0))
                    cpu = Simulator(memory,{'PC':0x688A,'SP':0xBFFE})
                    memory.cpu = cpu
                    memory.reads,memory.writes,memory.recording = [],[],True
                    for step in range(3000):
                        if cpu.registers[PC]==0x6950:
                            break
                        assert cpu.registers[PC] in code
                        cpu.run()
                    else:
                        raise AssertionError('Широкое смещение не завершилось')
                    memory.recording = False
                    expected[0xBFFC:0xBFFE] = memory[0xBFFC:0xBFFE]
                    assert memory==expected
                    result = int.from_bytes(memory[0x9BCB:0x9BCF],'little')
                    assert result == ((initial-1)&0xFFFFFFFF if count==14 else initial)
                    if count==13:
                        assert not memory.reads and not memory.writes
                    else:
                        assert [(a,v) for pc,a,v in memory.reads]==[(0x9BCB,ship),(0x9BCC,skimmer)]
                        assert [(a,v) for pc,a,v in memory.writes]==[(0x9BCB,(ship-1)&255),
                            (0x9BCC,(skimmer-int(ship==0))&255)]
                    if ship in (0,6) and skimmer in (0,1,255) and high_word==0:
                        witnesses.append(dict(count=count,ship=ship,skimmer=skimmer,
                            result_32=result,reads=memory.reads,writes=memory.writes))
                    cases += 1
    return dict(passed=True,cases=cases,all_256_initial_skimmer_bytes=True,
        initial_ship_indices=[0,1,6,255],initial_high_words=[0,65535],counts=[13,14],
        witnesses=witnesses,all_RAM_checked_except_two_PUSH_AF_scratch_bytes=True,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        prepared_counter_and_zero_motion_arguments=True,CPU_execution=True,
        separate_ordinary_count_proof_sha256=sha256(count_proof_bytes).hexdigest(),
        ordinary_generator_count_domain=[0,6],normal_reachability_of_count14_proved=False,
        paging_IRQ_full_flight_frame_or_all_motion_steps_proved=False,
        assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/WideMotionPlayerIndexAliasVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=result['cases'])))
