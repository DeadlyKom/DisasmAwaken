"""Обращения к последним 32 байтам ACTION, без утверждения о всём игровом графе.

Документация: ../../../Docs/ActionArchivedFileEnd.md#последние-32-байта-action
"""
from hashlib import sha256
import json
import re

from CheckIntro import ROOT
from CheckActionNoiseIrqAddressDomain import check_rom, target_accesses
from CheckActionNoiseExit import ROM48, ROM128, flat_action


TAIL = range(0xFFE0, 0x10000)
REGIONS = {'Action', 'Controls', 'Voxel', 'ThreeD', 'ActionBoot'}


def inspect_registered(flow, disk, entries):
    """Сверка исходных инструкций и буквальных адресов, косвенные адреса не подменяются ими."""
    counts, absolute, literals = {}, [], []
    for region in flow:
        if region['name'] not in REGIONS:
            continue
        counts[region['name']] = len(region['instructions'])
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            item = dict(region=region['name'], pc=row['address'], operation=row['operation'])
            # Учитываются оба байта возможного слова и переход FFFF к нулю.
            for match in re.finditer(r'\(#([0-9A-F]{4})\)', row['operation']):
                address = int(match[1], 16)
                if address in TAIL or (address + 1) & 65535 in TAIL:
                    absolute.append(dict(**item, address=address))
            for match in re.finditer(r'#([0-9A-F]{4})(?![0-9A-F])', row['operation']):
                value = int(match[1], 16)
                if value in TAIL:
                    literals.append(dict(**item, value=value))
    assert set(counts) == REGIONS
    return dict(instructions_checked=sum(counts.values()), regions=counts,
                conservative_absolute_memory_candidates=absolute,
                literal_candidates=literals, indirect_accesses_exhausted=False)


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    action = flat_action()
    start = entries[17]['offset'] + 0x9FE0
    original = disk[start:start + 32]
    assert original == bytes(action[TAIL.start:TAIL.stop]) == bytes(32)
    source_map_bytes = (reports / 'SourceMap.json').read_bytes()
    source_map = json.loads(source_map_bytes)
    # Последние 32 байта образуют верхний участок DEC (HL) сразу за словом PolygonScratch.
    resource, = (row for row in source_map if row['slot'] == 17 and row['offset'] == 0x9FE0)
    assert resource['length'] == len(TAIL) and resource['kind'] == 'binary_resource'
    assert resource['format'] == 'INITIAL_ACTION_VERTEX_DECREMENT'
    assert resource['path'] == 'Source/Action/Resources/InitialVertexDecrementHigh.bin'
    assert resource['sha256'] == sha256(original).hexdigest()
    assert (ROOT / resource['path']).read_bytes() == original
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    registered = inspect_registered(flow, disk, entries)
    assert not registered['conservative_absolute_memory_candidates']

    # Проверка обнаружения обращения словом, начинающимся за байт до диапазона.
    control = [dict(name=name, instructions=[]) for name in sorted(REGIONS)]
    control[0]['instructions'] = [dict(slot=17, offset=0x9FE0, address=0x6000,
                                     hex='0000', operation='LD HL,(#FFDF)')]
    assert inspect_registered(control, disk, entries)['conservative_absolute_memory_candidates']

    # Графы ROM пересчитываются сейчас, все варианты IY и условных ветвей сохраняются.
    irq = []
    for path, extended in ((ROM48, False), (ROM128[1], True)):
        profile = check_rom(path, action, extended=extended)
        accesses = [target_accesses(profile, address) for address in TAIL]
        assert not any(row['access_possible'] for row in accesses)
        irq.append(dict(rom_sha256=profile['sha256'], instructions=profile['instructions'],
                        control_states=profile['control_states'], checked_bytes=len(accesses),
                        possible_accesses=0, verified_noise_stack_frame_required=True))

    # Исторические трассы не запускаются повторно, их границы и контрольные суммы явны.
    traces = []
    for name, key in (('ActionNonemptyRenderFrameVerification', 'bank0_tail'),
                      ('ActionStationTemplateFlightVerification', 'bank0_tail_after_hyperjump')):
        path = reports / (name + '.json')
        raw = path.read_bytes()
        result = json.loads(raw)
        assert result['passed']
        tail = result[key]
        assert (tail['start'], tail['end_exclusive']) == (0xF866, 0x10000)
        addresses = tail.get('accessed_addresses')
        if addresses is None:
            addresses = sorted({row['address'] for row in tail['accesses']})
        assert set(addresses) == {0xFFDE, 0xFFDF}
        assert not set(addresses).intersection(TAIL)
        if 'disk_sha256' in result:
            assert result['disk_sha256'] == manifest['sha256']
        traces.append(dict(report=path.relative_to(ROOT).as_posix(), sha256=sha256(raw).hexdigest(),
                           observed_addresses=addresses, rerun_in_this_check=False,
                           possible_tail_accesses_in_recorded_trace=0))

    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  source_map_sha256=sha256(source_map_bytes).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  bank=0, cpu_start=TAIL.start, file_offset=0x9FE0, length=32,
                  resource=resource['path'], resource_format=resource['format'], resource_sha256=sha256(original).hexdigest(),
                  registered_instructions=registered, fresh_rom_irq_checks=irq,
                  historical_trace_evidence=traces, zero_fill_is_not_usage_evidence=True,
                  synthetic_cross_boundary_word_candidate_detected=True,
                  global_unusedness_proved=False, all_game_states_exhausted=False,
                  native_execution=False, assembly_executed=False)
    (reports / 'ActionFinalTailInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('ACTION FFE0..FFFF: исходные 32 байта, зарегистрированные инструкции и два графа ROM сверены.')


if __name__ == '__main__':
    main()
