"""Полный круг, действительные рамки возврата и нормализация Mode-F в ACTION.

Документация: ../../../Docs/ControlsCircleWork.md#полный-растр-и-внешнее-условие-на-одной-памяти
"""
from array import array
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckCircleModePairedRaster import LocatedWrites, mode_flags
from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace, put


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry_map = {e['slot']: e for e in manifest['entries']}
    profile_bytes = (reports / 'CircleModePairedRasterVerification.json').read_bytes()
    profiles = json.loads(profile_bytes)['all_mode_profiles']
    assert len(profiles) == 11 and len({p['target'] for p in profiles}) == 11
    dispatch_targets = {p['target'] for p in profiles}
    action, controls = flat_action(), base_memory()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = action[address:address + 0x4000]
    banks[1][:] = controls[0xC000:]
    memory = LocatedWrites(banks=banks, out7ffd=0x11)
    cpu = Simulator(memory)
    memory.cpu = cpu
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    memory.out7ffd(0x10)
    # Проверка физических команд до подготовки фона, стека и геометрии.
    for group in json.loads(flow_bytes):
        if group['name'] not in ('Action', 'Controls'):
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entry_map[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            if group['name'] == 'Action' and row['address'] >= 0x6000:
                assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
            elif group['name'] == 'Controls' and row['address'] >= 0xC000:
                pc = row['address'] - 0xC000
                assert bytes(memory.banks[1][pc:pc + len(raw)]) == raw
    baseline = [bytes(bank) for bank in memory.banks]
    flag_pushes = {0xD1B6, 0xD1CB, 0xD5A2}
    # Выбор представителя каждого возможного F после AND A, прежние четыре Mode сохраняются.
    flag_representatives = {}
    for mode in range(256):
        flag_representatives.setdefault(mode_flags(mode), mode)
    modes = sorted({0, 1, 0x80, 0xFF} | set(flag_representatives.values()))
    assert {mode_flags(mode) for mode in modes} == {mode_flags(mode) for mode in range(256)}
    groups = []
    cases = 0
    # Проверка всех одиннадцати геометрических назначений и обоих исходов каждого внешнего условия.
    for profile in profiles:
        for route, condition in (('wide_vector_loop', 0x6B50), ('body_then_wide_vectors', 0x6B25)):
            for context in (0, 1):
                reference = None
                for mode in modes:
                    memory.recording = False
                    for bank in range(8):
                        memory.banks[bank][:] = baseline[bank]
                    memory.out7ffd(0x11)
                    memory.banks[2][:3072] = bytes([0x5A]) * 3072
                    for address, value in ((0xD17D, profile['y']), (0xD17E, profile['x']),
                            (0xD17F, profile['bits']), (0xD180, profile['radius']),
                            (0xD18C, mode), (0xD240, 0), (0xD241, 0), (0x688B, context)):
                        memory[address] = value
                    words = ([0xD235, 0xCF0A, 0x6C89, 0x6B4B, 0xA500 | context, 0x5C3A, 0x247A]
                             if route == 'wide_vector_loop' else [0xD235, 0xCF0A, 0x6B10, 0xE0C8])
                    put(memory, 0xBF7E, bytes(byte for word in words for byte in (word & 255, word >> 8)))
                    cpu.registers[:] = get_registers(dict(PC=0xD236, SP=0xBF7E,
                        HL=0x1357, DE=0x247A, BC=0x369C, AF=0x5A54,
                        IX=0xABCD, IY=0x5C3A), None, False)
                    ports = PortTrace(cpu)
                    cpu.set_tracer(ports)
                    memory.writes, memory.write_sites = [], []
                    memory.read_trace, memory.read_values = array('I'), bytearray()
                    commands = array('H')
                    observed_dispatch = None
                    memory.recording = True
                    for _ in range(100000):
                        pc = cpu.registers[PC]
                        if observed_dispatch is None and pc in dispatch_targets:
                            observed_dispatch = pc
                        if observed_dispatch is None and pc == 0xD235:
                            observed_dispatch = 0x3FFF
                        commands.append(pc)
                        cpu.run()
                        if pc == condition:
                            break
                    else:
                        raise AssertionError(('condition_not_reached', profile['target'], route, mode))
                    memory.recording = False
                    assert observed_dispatch == profile['target']
                    expected_pc = (0x6B52 if context == 1 else 0x6B64) if route == 'wide_vector_loop' else (
                        0x6B26 if context else 0xE0CB)
                    assert cpu.registers[PC] == expected_pc
                    assert memory.o7ffd == 0x10 and ports.writes == [(0x7FFD, 0x10)]
                    events = list(zip(memory.write_sites, memory.writes))
                    result = (list(cpu.registers), commands, events, [bytes(b) for b in memory.banks])
                    if reference is None:
                        reference = result
                    else:
                        registers0, commands0, events0, banks0 = reference
                        assert result[0] == registers0 and commands == commands0
                        assert len(events) == len(events0)
                        for ((site, sp), (bank, offset, value)), ((site0, sp0), (bank0, offset0, value0)) in zip(events, events0):
                            assert (site, sp, bank, offset) == (site0, sp0, bank0, offset0)
                            if value != value0:
                                assert site in flag_pushes and bank == 2 and offset == (sp & 0x3FFF)
                                assert value == mode_flags(mode) and value0 == mode_flags(0)
                        expected = [bytearray(b) for b in banks0]
                        expected[1][0x118C] = mode
                        last = {(bank, offset): (site, value) for (site, _), (bank, offset, value) in events}
                        for (bank, offset), (site, value) in last.items():
                            if site in flag_pushes:
                                expected[bank][offset] = value
                        assert all(bytes(a) == b for a, b in zip(expected, result[3]))
                    cases += 1
                groups.append(dict(target=profile['target'], route=route, context_byte=context,
                    modes=modes, final_PC=expected_pc))
    helpers = ('CheckCircleModePairedRaster.py', 'CheckActionParameterActivation.py',
               'CheckControlsTextQueue.py', 'CheckScreenUpdate.py')
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        geometry_profile_report_sha256=sha256(profile_bytes).hexdigest(),
        helper_source_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
                              for name in helpers},
        all_10_drawing_targets_and_early_rejection_observed=True,
        profile_3FFF_means_early_dispatch_return_to_D235=True,
        CPU_runs=cases, paired_groups=len(groups), groups=groups,
        Mode_values_executed=modes,
        AND_Mode_flag_classes={f'{flags:02X}': mode for flags, mode in sorted(flag_representatives.items())},
        all_possible_AND_Mode_flag_values_represented=True,
        all_256_Mode_values_executed=False,
        full_raster_executed=True, return_flags_not_substituted=True,
        original_page_selector_and_next_condition_executed=True,
        all_final_registers_including_R_T_equal_within_Mode_groups=True,
        PC_traces_and_write_order_equal=True,
        all_eight_banks_compared_except_Mode_and_verified_last_saved_F_bytes=True,
        original_call_frames_prepared=True, one_geometry_per_dispatch_target=True,
        all_modes_geometries_stacks_and_other_callers_exhausted=False,
        global_unused_Mode_or_original_graphics_intent_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'CircleModeCallerChainVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_runs=cases, paired_groups=len(groups))))


if __name__ == '__main__':
    check()
