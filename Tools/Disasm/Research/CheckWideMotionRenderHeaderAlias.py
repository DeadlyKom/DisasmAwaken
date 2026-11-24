"""Девятая итерация широкого смещения, заголовок рендерера как старшее слово Y.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#заголовок-в-девятой-итерации-широкого-смещения
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import Simulator, PC


class Memory(bytearray):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int) and address in (0x9B8D, 0x9B8E):
            self.reads.append((self.cpu.registers[PC], address, value))
        return value

    def __setitem__(self, address, value):
        if self.recording and isinstance(address, int) and address in (0x9B8D, 0x9B8E):
            self.writes.append((self.cpu.registers[PC], address, value))
        super().__setitem__(address, value)


def check():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot']==17)
    source = disk[entry['offset']:entry['offset']+entry['length']]
    flow_bytes = (ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    code = {row['address']:row for group in json.loads(flow_bytes) if group['name']=='Action'
            for row in group['instructions'] if 0x688A<=row['address']<0x6950}
    baseline = flat_action()
    for pc,row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset']+len(raw)] == raw
        assert bytes(baseline[pc:pc+len(raw)]) == raw
    assert 0x9B27 + 8*12 + 4 == 0x9B8B
    cases, witnesses = 0, []
    # Проверка каждого ModeBits, пяти старших байтов и наличия займа из младшего слова Y.
    for mode in range(256):
        for model_offset in (0,1,127,128,255):
            for low_word in (0,1,65535):
                memory = Memory(baseline)
                memory[0x688B] = 9
                for address in (0xE5B3,0xE5D2,0xE5ED):
                    memory[address:address+2] = bytes(2)
                memory[0x9B8B:0x9B8F] = low_word.to_bytes(2,'little') + bytes((mode,model_offset))
                expected = bytearray(memory)
                # Расчёт независимого эталона по целым 32-битным компонентам, нулевые входы дают шаг +1.
                for address in range(0x9B27,0x9B27+9*12,4):
                    value = int.from_bytes(expected[address:address+4],'little')
                    expected[address:address+4] = ((value-1)&0xFFFFFFFF).to_bytes(4,'little')
                for address in (0x68D5,0x68FD,0x6925):
                    expected[address:address+2] = bytes((1,0))
                cpu = Simulator(memory,{'PC':0x688A,'SP':0xBFFE})
                memory.cpu = cpu
                memory.reads,memory.writes,memory.recording = [],[],True
                for _ in range(2000):
                    if cpu.registers[PC]==0x6950:
                        break
                    assert cpu.registers[PC] in code
                    cpu.run()
                else:
                    raise AssertionError('Не завершены девять итераций')
                memory.recording = False
                # Проверка всей RAM за исключением двух временных байтов собственного PUSH AF.
                expected[0xBFFC:0xBFFE] = memory[0xBFFC:0xBFFE]
                assert memory==expected
                assert [(address,value) for _,address,value in memory.reads] == [(0x9B8D,mode),(0x9B8E,model_offset)]
                high_word = ((model_offset<<8)|mode) - int(low_word==0)
                assert [(address,value) for _,address,value in memory.writes] == [
                    (0x9B8D,high_word&255),(0x9B8E,(high_word>>8)&255)]
                cases += 1
                if mode in (0,1,128,255) and model_offset==0 and low_word in (0,1):
                    witnesses.append(dict(mode=mode,low_Y=low_word,reads=memory.reads,writes=memory.writes))
    result = dict(passed=True,original_disk_sha256=manifest['sha256'],
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),CPU_cases=cases,witnesses=witnesses,
                  count_prepared=9,logical_wide_record_index=8,component='Y',word_part='bits31..16',
                  header_addresses=[0x9B8D,0x9B8E],all_ModeBits_values=True,
                  fixed_input_components=[0,0,0],derived_steps=[1,1,1],
                  full_RAM_except_two_temporary_stack_bytes_compared=True,
                  whole_motion_or_near_vector_search_executed=False,
                  natural_count9_origin_proved=False,IRQ_executed=False,
                  assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/WideMotionRenderHeaderAliasVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,CPU_cases=cases)))
    return result


if __name__=='__main__':
    check()
