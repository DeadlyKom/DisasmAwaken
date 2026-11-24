"""IFF и исходный станционный IRQ при ROM-загрузке и продаже корабля мышью.

Документация: ../../../Docs/ScriptLanguage.md#прерывания-в-модели-загрузки-и-продажи
"""
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import re

import CheckShipSaleMouseOrigin as sale
from skoolkit.simutils import PC, SP, IFF, IM


ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
GP = tuple(range(12)) + tuple(range(16, 24))


def inspect_callers():
    functions = json.loads((REPORTS / 'Functions.json').read_bytes())
    flow = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    code = next(group['instructions'] for group in flow if group['name'] == 'Station')
    result = []
    for row in code:
        if row['operation'] != 'CALL #C000':
            continue
        fn = next(fn for fn in functions if fn['region'] == 'Station' and fn['slot'] == row['slot']
                  and fn['offset'] <= row['offset'] < fn['end_offset'])
        body = [other for other in code if fn['offset'] <= other['offset'] < fn['end_offset']]
        before = [other for other in body if other['address'] < row['address']]
        paging = [index for index, other in enumerate(before)
                  if other['operation'] in ('CALL #6396', 'CALL #639F')]
        assert paging
        last = paging[-1]
        match = re.fullmatch(r'LD A,#([0-9A-F]{2})', before[last - 1]['operation'])
        assert match
        page = int(match[1], 16)
        assert page in (0x11, 0x16)
        module = 'Text' if page == 0x16 else 'Map'
        target = next(fn for fn in functions if fn['region'] == module and fn['address'] == 0xC000)
        for instruction in body:
            raw = bytes.fromhex(instruction['hex'])
            offset = entries[instruction['slot']]['offset'] + instruction['offset']
            assert disk[offset:offset + len(raw)] == raw
        result.append(dict(PC=row['address'], source=fn['path'], nearby_page_setup=page,
                           mapped_module=module, mapped_target=target['name'], mapped_source=target['path'],
                           local_DI_EI=[other['address'] for other in body if other['operation'] in ('DI', 'EI')],
                           source_sha256=sha256((ROOT / fn['path']).read_bytes()).hexdigest()))
    assert len(result) == 9 and sum(row['mapped_module'] == 'Text' for row in result) == 8
    assert all(not row['local_DI_EI'] for row in result)
    return result


def check():
    callers = inspect_callers()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    expected_script = disk[entry['offset'] + 0xA8F:entry['offset'] + 0xF18]
    expected_hash = sha256(expected_script).hexdigest()
    opening = sale.opening
    original_loader = opening.check_intro_transition
    retained = {name: (REPORTS / name).read_bytes() for name in (
        'ShipSaleMouseOriginVerification.json', 'ShipCallbackFirstPressChordVerification.json')}
    calls, IRQs = [], []
    active_call = None
    active_IRQ = None

    def script_hash(cpu):
        return sha256(bytes(cpu.memory.banks[6][0xA8F:0xF18])).hexdigest()

    def loader(*args, **kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            original_probe(cpu)
            for opcode, original in enumerate(tuple(cpu.opcodes)):
                def execute(original=original):
                    nonlocal active_call, active_IRQ
                    memory, registers = cpu.memory, cpu.registers
                    pc, sp = registers[PC], registers[SP]
                    if pc == 0xC000 and memory.o7ffd & 7 == 6:
                        assert active_call is None
                        assert script_hash(cpu) == expected_hash
                        active_call = dict(event=memory[0x983A], entry_SP=sp,
                            return_PC=memory[sp] + 256 * memory[sp + 1],
                            entry_IFF=registers[IFF], entry_IM=registers[IM],
                            entry_page=memory.o7ffd, entry_shadow=memory[0x6306])
                        calls.append(active_call)
                    if pc == 0x7E5A and active_call is not None:
                        active_call.update(exit='W_handoff', script_hash_after=script_hash(cpu))
                        active_call = None
                    if pc == 0x9AEA and active_call is not None:
                        assert active_IRQ is None and registers[IM] == 2 and registers[IFF] == 0
                        active_IRQ = dict(call_index=len(calls) - 1, event=active_call['event'],
                            saved_PC=memory[sp] + 256 * memory[sp + 1], hardware_SP=sp,
                            hardware_page=memory.o7ffd, shadow_page=memory[0x6306],
                            entry_GP=[registers[index] for index in GP],
                            script_hash_before=script_hash(cpu))
                        IRQs.append(active_IRQ)
                    original()
                    # Наблюдение сразу после JP обработчика, до принятия следующего аппаратного IRQ.
                    if pc == 0x9C10 and active_IRQ is not None:
                        assert registers[PC] == active_IRQ['saved_PC']
                        assert registers[SP] == active_IRQ['hardware_SP'] + 2
                        assert [registers[index] for index in GP] == active_IRQ['entry_GP']
                        active_IRQ.update(return_page=memory.o7ffd, return_shadow=memory[0x6306],
                                          return_IFF=registers[IFF], script_hash_after=script_hash(cpu),
                                          GP_and_SP_restored=True)
                        assert active_IRQ['return_page'] == active_IRQ['shadow_page']
                        assert active_IRQ['return_shadow'] == active_IRQ['shadow_page'] and registers[IFF] == 1
                        assert active_IRQ['script_hash_before'] == active_IRQ['script_hash_after'] == expected_hash
                        active_IRQ = None
                    if active_call is not None and registers[PC] == active_call['return_PC']:
                        if registers[SP] == active_call['entry_SP'] + 2:
                            active_call.update(exit='normal_return', exit_IFF=registers[IFF],
                                               script_hash_after=script_hash(cpu))
                            assert active_call['script_hash_after'] == expected_hash
                            active_call = None
                cpu.opcodes[opcode] = execute

        kwargs['cpu_probe'] = probe
        return original_loader(*args, **kwargs)

    opening.check_intro_transition = loader
    try:
        with redirect_stdout(io.StringIO()):
            sale_result = sale.check()
    finally:
        opening.check_intro_transition = original_loader
        # Результаты исходного сценария сохраняются побайтово, наблюдение имеет отдельный отчёт.
        for name, data in retained.items():
            (REPORTS / name).write_bytes(data)
    assert active_call is None and active_IRQ is None and calls
    assert sale_result['original_disk_sha256'] == manifest['sha256']
    assert not sale_result['trdos_calls_substituted']
    for name, data in retained.items():
        assert (REPORTS / name).read_bytes() == data
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  sale_scenario_sha256=sha256(Path(sale.__file__).read_bytes()).hexdigest(),
                  dependency_sha256={Path(module.__file__).relative_to(ROOT).as_posix():
                      sha256(Path(module.__file__).read_bytes()).hexdigest() for module in (sale, opening)},
                  ROM_loader_sha256=sha256(Path(original_loader.__code__.co_filename).read_bytes()).hexdigest(),
                  original_disk_sha256=manifest['sha256'], original_script_sha256=expected_hash,
                  static_C000_call_contexts=callers,
                  entry_IFF_inferred_from_local_no_DI_EI=False,
                  nearby_paging_context_is_not_full_path_proof=True,
                  all_call_entry_IFF_paths_statically_proved=False,
                  observed_calls=calls, observed_IRQs_during_calls=IRQs,
                  GP_register_indices=list(GP),
                  transaction=sale_result['transaction'],
                  only_read_only_observer_added=True, original_scenario_reports_restored=True,
                  game_memory_or_CPU_context_not_assigned_by_observer=True,
                  trdos_calls_substituted=False,
                  transient_script_store_instructions_exhausted=False,
                  all_IRQ_phases_or_all_events_proved=False,
                  assembly_executed=False, native_execution=False)
    (REPORTS / 'MarketScriptInterruptOriginVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('LANG: входов', len(calls), 'IFF', sorted({row['entry_IFF'] for row in calls}),
          'IRQ во время вызовов', len(IRQs))
    return report


if __name__ == '__main__':
    check()
