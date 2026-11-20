"""Переключение страниц ENGINE с исполнением исходной ROM TR-DOS."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from CheckArchiveEngineStartup import RETURN, STACK, enter_call, init_prefix
from CheckAwakenBasicRun import model_rom_context
from CheckControlsLegacySectorRead import run_with_rom
from CheckStartArchiveMenu import PagingPorts
from TraceFlight import A, F, IFF, PC, ROOT, SP
from skoolkit.simutils import B, C, D, E, H, I, IM, L, R, T


def expected_select(mode, code, flags):
    common = 0x18 | (code & 7)
    if mode == 2:
        inverted = code ^ 255
        value = inverted | 0xC0
        result_flags = (flags & 0xC5) | (inverted & 0x28) | 0x12
        return [(0x7FFD, common), (0xFFF7, value)], value, result_flags
    if mode == 1:
        writes, value = [(0x1FFD, (code & 8) << 1), (0x7FFD, common)], common
    else:
        value = common | ((code & 8) << 3)
        writes = [(0x7FFD, value)]
    result_flags = (value & 0x28) | (4 if value.bit_count() % 2 == 0 else 0)
    return writes, value, result_flags


def check_mode(mode, rom, *, verify_contract=False):
    basic, dos, _ = rom
    cpu = init_prefix(mode)
    memory, registers = cpu.memory, cpu.registers
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    registers[IFF], registers[I], registers[IM] = 1, 0x5E, 2
    if verify_contract:
        from collections import Counter
        original_type=type(memory)
        class RecordedMemory(original_type):
            def __setitem__(self,address,value):
                super().__setitem__(address,value)
                if self.contract_writes is not None:self.contract_writes.append((address,value))
        memory.__class__=RecordedMemory;memory.contract_writes=None
        contract_cases=0
        assert dos[0x3D2F:0x3D31]==bytes.fromhex('00C9')
        assert dos[0x2A53:0x2A56]==bytes.fromhex('ED79C9')

    def set_rom(image):
        memory.memory[0] = image

    def select(address, argument, flags):
        nonlocal contract_cases
        enter_call(cpu, address)
        registers[A], registers[F] = argument, flags
        for index in (*range(2, 12), *range(16, 24)):
            registers[index] = (index * 73 + argument * 17 + flags * 5) & 255
        ports.writes.clear()
        set_rom(basic)
        if verify_contract:
            registers[R]=(contract_cases*73)&255
            registers[I]=(argument*37+flags*17)&255
            registers[IM]=(argument+flags)%3;registers[IFF]=(argument^flags)&1
            initial=registers.copy();measured_m1=0;bottom=registers[SP]
            original_run=cpu.run
            def observed_run(*args,**kwargs):
                nonlocal measured_m1,bottom
                opcode=memory[registers[PC]]
                measured_m1+=2 if opcode in (0xCB,0xED,0xDD,0xFD) else 1
                result=original_run(*args,**kwargs)
                bottom=min(bottom,registers[SP]);return result
            cpu.run=observed_run;memory.contract_writes=[]
            try:visited,_=run_with_rom(cpu,basic,dos,set_rom,RETURN)
            finally:
                cpu.run=original_run
                actual_writes=memory.contract_writes;memory.contract_writes=None
            sprite=address==0x5006
            page=argument+8 if sprite else argument
            root_flags=flags&0xC4 if sprite else flags
            root_hl=0x5014+argument if sprite else initial[H]*256+initial[L]
            entry_sp=initial[SP]
            root_sp=entry_sp-2 if sprite else entry_sp
            wanted=[(entry_sp-2,0x11),(entry_sp-1,0x50)] if sprite else []
            wanted += [(0x5012,page),(root_sp-2,initial[C]),(root_sp-1,initial[B])]
            if mode==1:wanted += [(root_sp-4,root_flags),(root_sp-3,page)]
            if mode==2:
                wanted += [(root_sp-4,root_hl&255),(root_sp-3,root_hl>>8),
                    (root_sp-6,root_flags),(root_sp-5,page),
                    (root_sp-6,0xFC),(root_sp-5,0x4F),(root_sp-8,0x53),(root_sp-7,0x2A)]
            assert Counter(actual_writes)==Counter(wanted),(mode,address,argument,flags,actual_writes,wanted)
            expected_m1=(21,18,29)[mode]+(7 if sprite else 0)
            expected_t=(137,148,246)[mode]+(66 if sprite else 0)
            assert measured_m1==expected_m1
            assert registers[R]==((initial[R]&128)|((initial[R]+expected_m1)&127))
            assert registers[T]-initial[T]==expected_t
            assert entry_sp-bottom==(2,4,8)[mode]+(2 if sprite else 0)
            assert all(registers[index]==initial[index] for index in (I,IM,IFF))
            contract_cases+=1
        else:
            visited, _ = run_with_rom(cpu, basic, dos, set_rom, RETURN)
        assert registers[PC] == RETURN and registers[SP] == STACK
        if not verify_contract:assert registers[IFF] and registers[I] == 0x5E and registers[IM] == 2
        assert (visited[0x3D2F], visited[0x2A53]) == ((1, 1) if mode == 2 else (0, 0))

    inputs = tuple(range(256)) if verify_contract else (0, 1, 0xC4, 0xFF)
    for code in range(256):
        for flags in inputs:
            select(0x4FB1, code, flags)
            writes, value, result_flags = expected_select(mode, code, flags)
            assert (registers[A], registers[F], ports.writes) == (value, result_flags, writes), (
                mode, code, flags, registers[A], registers[F], ports.writes)
            assert memory[0x5012] == code
            for index in (*range(2, 12), *range(16, 24)):
                assert registers[index] == (index * 73 + code * 17 + flags * 5) & 255

    for index in range(4):
        for flags in inputs:
            select(0x5006, index, flags)
            writes, value, result_flags = expected_select(mode, index + 8, flags & ~1)
            assert memory[0x5012] == index + 8
            assert (registers[A], registers[F], ports.writes) == (value, result_flags, writes)
            assert tuple(registers[r] for r in (H, L, D, E)) == (0x50, 0x14 + index, 0x50, 0x14)
            for reg in (B, C, *range(8, 12), *range(16, 24)):
                assert registers[reg] == (reg * 73 + index * 17 + flags * 5) & 255

    result=dict(mode=mode, selector_cases=256 * len(inputs), sprite_index_cases=4 * len(inputs),
                atm_rom_path=mode == 2, checked_flags=list(inputs))
    if verify_contract:
        assert contract_cases==66560
        memory.__class__=original_type
        result['contract']=dict(cases=contract_cases,selector_M1=(21,18,29)[mode],
            selector_base_T=(137,148,246)[mode],max_stack_depth=(2,4,8)[mode],
            byte_writes_per_call=(3,5,11)[mode],sprite_extra_M1=7,sprite_extra_base_T=66,
            sprite_extra_stack_depth=2,sprite_extra_byte_writes=2,
            exact_write_values_and_multiplicity_checked=True,full_A_F_cartesian_product_checked=True,
            R_base_T_I_IM_IFF_preservation_checked=True)
    return result


def check_call_contracts():
    """Три ABI селектора, ../../../Docs/ArchiveEnginePaging.md#полный-договор-вызова-и-стоимость."""
    from CheckArchiveEngineSource import ARCHIVE,DISK_OFFSET,PHYSICAL_SIZE,compare_source
    from CheckStationFlightCycle import DISK
    engine=(ARCHIVE/'46_ENGINE.C.sectors.bin').read_bytes()
    assert engine==DISK[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(engine)==(1325,653)
    rom=model_rom_context(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    profiles=[check_mode(mode,rom,verify_contract=True) for mode in range(3)]
    result=dict(passed=True,profiles=profiles,original_engine_sha256=sha256(engine).hexdigest(),
        original_engine_matches_disk=True,dos_rom_sha256=sha256(rom[1]).hexdigest(),
        cases=sum(profile['contract']['cases'] for profile in profiles),
        scope='Все 256 A и 256 F общего входа в трёх режимах, также четыре исходных индекса BD со всеми F. Подготовленный стек, настоящие NOP/RET и OUT/RET ROM TR-DOS в ATM-2. I, IM, IFF и R варьируются, IRQ/NMI не подаются. Физическая разводка Scorpion/ATM-2 и аппаратные задержки не проверены.',
        scorpion_and_atm_physical_paging_proved=False,assembly_executed=False,native_execution=False)
    assert result['cases']==199680
    (ROOT/'Tools/Disasm/Reports/ArchiveEnginePagingContractVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=result['cases'],contracts=[p['contract'] for p in profiles]),indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos_rom', type=Path)
    rom = model_rom_context(parser.parse_args().dos_rom)
    profiles = [check_mode(mode, rom) for mode in range(3)]
    result = dict(passed=True, profiles=profiles, dos_rom_sha256=sha256(rom[1]).hexdigest(),
                  scorpion_and_atm_physical_paging_proved=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEnginePagingVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
