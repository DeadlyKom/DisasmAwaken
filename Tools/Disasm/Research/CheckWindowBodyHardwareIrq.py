"""Аппаратный вход IM2 в девяти достигнутых положениях стека заливки.

Документация: ../../../Docs/StationInterrupt.md#im2-в-заимствованном-стеке-заливки
"""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckRowHighlight import ROOT, make_context
from CheckStationIrqD3DBank import BankedPorts
from CheckInsetFrame import bitmap_address
from CheckScreenUpdate import put
from skoolkit.pagingtracer import SliceableMemory
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, PC, SP, I, IM, IFF


def inspect():
    station, _, banks = make_context()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 4)
    assert station == disk[entry['offset']:entry['offset']+entry['allocated_length']]
    bindings = [tuple(station[a-0x6000:a-0x6000+2]) for a in range(0x99B6,0x99C2,2)]
    baseline = [(i*73+(i>>8)*19+17)&255 for i in range(8192)]
    cases = []
    for slot, mode, page in product(range(9), (0,255), (0x10,0x14,0x17)):
        memory = SliceableMemory(banks=[bank.copy() for bank in banks],out7ffd=0x10)
        cpu = Simulator(memory)
        ports = BankedPorts(bindings,0,0xA5)
        ports.memory = memory
        cpu.set_tracer(ports)
        # Создание подготовленного окна исходной процедурой настройки, без подмены её результата.
        put(memory,0x7FFE,[255,63])
        cpu.registers[:] = get_registers(dict(SP=0x7FFE,BC=0,DE=0x0C10,IY=0x5C3A),None,False)
        cpu.run(start=0xC233,stop=0x3FFF)
        put(memory,0x4000,baseline)
        memory.out7ffd(page)
        # Создание допустимого немузыкального профиля ISR и исходной таблицы IM2.
        for address,value in {0x6306:page,0x99B2:0,0x9B62:0,0x9B16:1,
                              0x9B7E:2,0x6639:1,0x65A8:1,0x99B4:mode}.items():
            memory[address] = value
        put(memory,0x8000,[0x81]*257)
        put(memory,0x8181,[0xC3,0xEA,0x9A])
        put(memory,0x7FFE,[255,63])
        chain = bytes(memory[0xA104:0xA116])
        flags = bytes(memory.banks[0][0x3101+16*k] for k in range(46))
        cpu.registers[:] = get_registers(dict(PC=0xA05B,SP=0x7FFE,IY=0x5C3A),None,False)
        r = cpu.registers
        r[I],r[IM],r[IFF] = 0x80,2,1
        injected = False
        for step in range(18000):
            if r[PC] == 0x3FFF:
                break
            if not injected and r[SP] == 0xA104+2*slot:
                saved = r[:]
                target = r[PC]
                # Проверка реального аппаратного PUSH PC и перехода по вектору модели.
                assert cpu.accept_interrupt(r,memory,previous_pc)
                assert r[PC] == 0x8181 and r[SP] == saved[SP]-2 and r[IFF] == 0
                assert memory[r[SP]]+256*memory[r[SP]+1] == target
                for irq_step in range(2000):
                    if r[PC] == target and r[SP] == saved[SP]:
                        break
                    cpu.run()
                else:
                    raise AssertionError('ISR не вернул исходный PC/SP заливки')
                assert r[IFF] == 1 and memory.o7ffd == page
                assert all(r[k] == saved[k] for k in (*range(12),*range(16,24)))
                assert bytes(memory[0xA104:0xA116]) == chain
                assert bytes(memory.banks[0][0x3101+16*k] for k in range(46)) == flags
                injected = True
            previous_pc = r[PC]
            cpu.run()
        else:
            raise AssertionError('Заливка не завершилась')
        assert injected and r[SP] == 0x8000
        # Расчёт независимого пиксельного результата окна 16x12 знакомест.
        expected = baseline.copy()
        for row in range(16,88):
            offset = bitmap_address(row,1)-0x4000
            expected[offset:offset+14] = [0 if mode&1 else 255]*14
        actual = memory[0x4000:0x6000]
        differences = [k for k,(a,b) in enumerate(zip(actual,expected)) if a != b]
        assert not differences,(slot,mode,page,[(hex(k+0x4000),actual[k],expected[k]) for k in differences[:12]],len(differences))
        cases.append(dict(slot=slot,fill_mode=mode,page=page,hardware_PC_word=saved[SP]-2,
                          interrupted_PC=target,IRQ_steps=irq_step,final_SP=r[SP]))
    return dict(passed=True,cases=cases,case_count=len(cases),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependency_sha256={path:sha256((ROOT/path).read_bytes()).hexdigest() for path in (
            'Tools/Disasm/Research/CheckRowHighlight.py',
            'Tools/Disasm/Research/CheckStationIrqD3DBank.py',
            'Tools/Disasm/Research/CheckStationInterrupt.py',
            'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/simulator.py',
            'Tools/Disasm/Reports/ControlFlow.json')},
        original_disk_sha256=manifest['sha256'],hardware_word_physical_bank=2,
        real_accept_interrupt_and_original_ISR=True,all_nine_SP_positions_reached_by_fill=True,
        repaired_chain_and_bitmap_checked=True,prepared_window_and_input_state=True,
        vector_table_prepared_from_documented_station_setup=True,
        automatic_interrupt_delivery_timing=False,all_instruction_phases=False,
        music_executed=False,NMI_checked=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/WindowBodyHardwareIrqVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'],cases=result['case_count'])))
