"""Независимая модель двух стадий таблицы и заполнения пропусков, без сборки.

Документация: ../../../Docs/IntroGeneratedEffects.md#построение-и-заполнение-таблицы-выборок
"""
from hashlib import sha256
from itertools import product
import json

from CheckIntro import ROOT, original_memory
from CheckActionParameterActivation import RecordedBanks
from CheckScreenUpdate import PortTrace
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, R, get_registers


def reference(coordinates, parameters, opcode, initial_iyl, rom, *, origins=None):
    table = bytearray([255]*32768)
    iyl = initial_iyl
    de = 0
    # Построение координат и запись пар, с сохранением последовательного порядка коллизий.
    for number, parameter in enumerate(parameters, 1):
        iyl = parameter if opcode == 0x6F else (iyl+1)&255
        step = 4*number
        origin = 0x4000-256*number
        table[:128] = bytes(((origin+k*step)&65535)>>8 for k in range(128))
        if origins is not None:
            origins[:64] = [None] * 64
        for index in range(256):
            low = (table[coordinates[index]>>1]*2)&255
            high = table[coordinates[(index+64)&255]>>1]|128
            de = high*256+low+1
            table[de-0x8001] = index
            table[de-0x8000] = iyl
            if origins is not None:
                origins[(de-0x8001)//2] = number-1
    fills = []
    # Два прохода переносят только пары с маркером FF во втором байте.
    for _ in range(2):
        count = 0
        for address in range(0x8100,0x10000,2):
            last_a = table[address+1-0x8000]
            if last_a == 255:
                source = (address+256)&65535
                low = table[source-0x8000] if source>=0x8000 else rom[source]
                high = table[source+1-0x8000] if source>=0x8000 else rom[source+1]
                table[address-0x8000:address+2-0x8000] = bytes((low,high))
                if origins is not None:
                    origins[(address-0x8000)//2] = origins[(source-0x8000)//2] if source >= 0x8000 else None
                de = high*256+low
                count += 1
        fills.append(count)
    return table, iyl, de, last_a, 0x42|int(last_a<255), fills


def check_original_parameter_use():
    """Готовые пары текстуры при координатах из исходного BuildScreenTables."""
    from collections import Counter

    flat = original_memory()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 3)
    for start, end in ((0x6400, 0x6500), (0x6638, 0x66A3), (0x6763, 0x67F1), (0x69B6, 0x69FE)):
        assert bytes(flat[start:end]) == disk[entry['offset']+start-0x6300:entry['offset']+end-0x6300]
    rom = (ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    banks = [bytearray(0x4000) for _ in range(8)]
    banks[5][:] = bytes(flat[0x4000:0x8000])
    memory = RecordedBanks(banks=banks, out7ffd=0x14)
    memory.roms = (list(rom), list(rom))
    simulator = Simulator(memory)
    ports = PortTrace(simulator)
    simulator.set_tracer(ports)
    initial = get_registers({'SP': 0x5FFE, 'PC': 0x69B6}, None, False)
    memory[0x5FFE], memory[0x5FFF] = 255, 63
    simulator.registers[:] = initial
    simulator.run(0x69B6, 0x3FFF)
    prepared = [bank.copy() for bank in memory.banks]
    coordinates = bytes(prepared[5][0x2400:0x2500])
    assert coordinates == bytes(flat[0x6400:0x6481]) + bytes(flat[0x6401:0x6480][::-1])
    parameters = bytes(prepared[5][0x2663:0x26A2])
    assert max(parameters) < 63 and prepared[5][0x26A2] == 0x29
    origins = [None] * 16384
    table, *_ = reference(coordinates, parameters, 0x6F, 0, rom, origins=origins)
    copied_origins = origins[0x1000:0x3000]
    by_parameter = Counter(copied_origins)
    assert set(by_parameter) == {None, *range(63)}
    original = bytes(value >> 2 if offset % 2 == 0 else value
                     for offset, value in enumerate(table[0x2000:0x6000]))

    for parameter in (None, *range(64)):
        for current, baseline in zip(memory.banks, prepared):
            current[:] = baseline
        memory.out7ffd(0x14)
        ports.writes.clear()
        expected = bytearray(original)
        if parameter is not None:
            address = 0x6663 + parameter
            changed = (memory[address] + 1) & 63
            memory[address] = changed
            for index, owner in enumerate(copied_origins):
                if owner == parameter:
                    expected[2*index+1] = changed
        simulator.registers[:] = initial
        simulator.run(0x6638, 0x3FFF)
        assert simulator.registers[SP] == 0x6000 and memory.o7ffd == 0x16
        assert ports.writes == [(0x7FFD, 0x11), (0x7FFD, 0x16)]
        assert memory.banks[2] == memory.banks[6] == expected, parameter
        affected = by_parameter[parameter] if parameter is not None else 0
        assert sum(new != old for new, old in zip(memory.banks[6], original)) == affected

    report = dict(passed=True, original_disk_sha256=manifest['sha256'], original_alternating_texture_CPU_cases=65,
        coordinates_built_by_original_BuildScreenTables=True, initial_rom_sha256=sha256(rom).hexdigest(),
        all_63_reader_parameters_affect_final_texture=True, change_to_parameter_63_preserves_final_texture=True,
        pair_count=len(copied_origins), unattributed_pairs=by_parameter[None],
        affected_pairs_by_parameter=[by_parameter[index] for index in range(64)],
        both_output_banks_match=True, lifecycle_after_texture_build_not_executed=True,
        assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/IntroTextureParameterUseVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    flat = original_memory()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_text(encoding='utf-8'))
    entry = next(row for row in manifest['entries'] if row['slot']==3)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    for start,end in ((0x6763,0x67F1),(0x6A0B,0x6A13),(0x6A17,0x6A1E)):
        assert bytes(flat[start:end]) == disk[entry['offset']+start-0x6300:entry['offset']+end-0x6300]
    parameters = bytes(flat[0x6663:0x66A2])
    coordinates_cases = [bytes(range(256)),bytes(reversed(range(256))),bytes([0x80]*256)]
    rom_paths = ['48.rom','128-1.rom']
    results = []
    full_alternating_cases = 0
    for case,(opcode,coordinates,rom_name,parameter_case) in enumerate(product((0x6F,0x2C),coordinates_cases,rom_paths,range(3))):
        rom = (ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources'/rom_name).read_bytes()
        banks = [bytearray([0xA0+i]*0x4000) for i in range(8)]
        banks[5][:] = bytes(flat[0x4000:0x8000])
        memory = RecordedBanks(banks=banks,out7ffd=0x14)
        memory.roms = (list(rom),list(rom))
        memory.out7ffd(0x14)
        memory[0x5FFE],memory[0x5FFF] = 255,63
        memory.banks[5][0x2400:0x2500] = coordinates
        current_parameters = parameters if parameter_case==0 else bytes([0 if parameter_case==1 else 255]*63)
        memory.banks[5][0x2663:0x26A2] = current_parameters
        baseline = [bank.copy() for bank in memory.banks]
        expected = [bank.copy() for bank in memory.banks]
        iyl_in = (case*37+0xC0)&255
        table,iyl,de,a,f,fills = reference(coordinates,current_parameters,opcode,iyl_in,rom)
        expected[2][:] = table[:0x4000]
        expected[1][:] = table[0x4000:]
        # Проверка ожидаемых изменяемых операндов и последнего сохранённого BC цикла.
        for address,values in ((0x6786,bytes.fromhex('a266')),(0x678E,bytes([opcode])),
                               (0x6793,bytes.fromhex('fc00')),(0x679E,bytes.fromhex('0001')),
                               (0x5FFC,bytes.fromhex('0001'))):
            expected[5][address-0x4000:address-0x4000+len(values)] = values
        initial = get_registers(dict(PC=0x6763,SP=0x5FFE,AF=opcode*256+0xA5,HL=0x6663,
            DE=0x2468,BC=0x369C,IX=0xABCD,IY=0x5C00|iyl_in,I=case,R=(case*19)&255,
            **{'^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC}),
            {'im':case%3,'iff':case&1},False)
        wanted = list(initial)
        wanted[:12] = [a,f,0,0,de>>8,de&255,0,0,0x64,0,0x5C,iyl]
        wanted[PC],wanted[SP] = 0x3FFF,0x6000
        # Расчёт M1 по фиксированным циклам и числу действительно заполненных пропусков.
        prefix_m1 = sum((1,1,1,1,1,2,1,1,1,1,1,1,1,1,1,1,1,1,1,65534,1,1))
        pair_m1 = sum((1,1,1,2,1,2,2,1,2,2,1,1,1,2,1,2,1,1))
        m1 = prefix_m1+63*(18+128*7+3+256*pair_m1+2)+2+2*(1+16256*8+2+1)+1+8*sum(fills)
        wanted[R] = (initial[R]&128)|((initial[R]+m1)&127)
        cpu = Simulator(memory)
        cpu.registers[:] = initial
        ports = PortTrace(cpu)
        cpu.set_tracer(ports)
        cpu.run(0x6763,0x3FFF)
        # Проверка всех физических банков и регистров, исключено только время.
        assert all(cpu.registers[i]==wanted[i] for i in (*range(25),26,27)), (case,[(i,wanted[i],cpu.registers[i]) for i in range(25) if wanted[i]!=cpu.registers[i]])
        assert memory.banks==expected, (case,'RAM',[(b,next((i for i in range(16384) if memory.banks[b][i]!=expected[b][i]),None)) for b in range(8) if memory.banks[b]!=expected[b]])
        assert ports.writes==[(0x7FFD,0x11)] and memory.o7ffd==0x11
        if opcode==0x6F and parameter_case==0:
            # Проверка полного вызывающего входа, включая чтение и преобразование перекрывающейся таблицы.
            full_memory = RecordedBanks(banks=[bank.copy() for bank in baseline],out7ffd=0x14)
            full_memory.roms = (list(rom),list(rom))
            full_memory.out7ffd(0x14)
            full_initial = list(initial)
            full_initial[PC] = 0x6638
            full_wanted = list(wanted)
            source = table[0x2000:0x6000]
            output = bytes(value>>2 if i%2==0 else value for i,value in enumerate(source))
            last_sum = (0x16+output[-1])&255
            final_flags = ((source[-2]>>1)&1)|(last_sum&8)|((last_sum&2)<<4)
            full_wanted[:8] = [0x16,final_flags,0,0,0,0,0xC0,0]
            full_wanted[R] = (initial[R]&128)|((initial[R]+m1+139664)&127)
            full_expected = [bank.copy() for bank in expected]
            full_expected[2][:] = output
            full_expected[6][:] = output
            full_expected[5][0x1FFA:0x1FFC] = bytes.fromhex('0001')
            full_expected[5][0x1FFC:0x1FFE] = bytes.fromhex('6066')
            full_cpu = Simulator(full_memory)
            full_cpu.registers[:] = full_initial
            full_ports = PortTrace(full_cpu)
            full_cpu.set_tracer(full_ports)
            full_cpu.run(0x6638,0x3FFF)
            assert all(full_cpu.registers[i]==full_wanted[i] for i in (*range(25),26,27)),(case,'full registers')
            assert full_memory.banks==full_expected,(case,'full RAM')
            assert full_ports.writes==[(0x7FFD,0x11),(0x7FFD,0x16)] and full_memory.o7ffd==0x16
            full_alternating_cases += 1
        results.append(dict(opcode=opcode,coordinates_case=case//6%3,rom=rom_name,parameter_case=parameter_case,M1=m1,
            rom_sha256=sha256(rom).hexdigest(),fills=fills,A=a,F=f,DE=de,IYL=iyl,
            table_sha256=sha256(table).hexdigest()))
    report = dict(passed=True,total_cases=len(results),profiles=results,full_BuildAlternatingTexture_cases=full_alternating_cases,
        both_opcode_variants=True,all_physical_banks_compared=True,
        exact_registers_except_T=True,original_parameter_count=63,additional_constant_parameters=[0,255],
        all_coordinate_and_parameter_inputs_exhausted=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/IntroTextureLookupVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
