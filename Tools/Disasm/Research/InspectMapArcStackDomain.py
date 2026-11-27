"""Символьные кадры дуги, маркеров и цепочки DrawMapScene.

Документация: ../../../Docs/ArcWorkspace.md#происхождение-rasterstack-и-стек-дуги
Документация: ../../../Docs/MapMarkerSprites.md#стек-дуги-карты
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import ROOT


BRANCH = re.compile(r'(CALL|JP|JR|DJNZ) (?:(\w+),)?#([0-9A-F]+)')
DISCARDED_CALLS = {0xE5A5, 0xE5D1}


def walk(code, root, stop=None, clip_targets=()):
    pending = [(root, (('return', 0x3FFF),), None, False)]
    seen, writes, offsets, saved_at, restored_at, exits = set(), set(), set(), {}, {}, set()
    cpu_save_at_boundaries = set()
    while pending:
        pc, stack, saved, saved_cpu = state = pending.pop()
        if state in seen:
            continue
        seen.add(state)
        assert len(seen) < 1000000, ('Превышен предел состояний стека карты', root)
        offset = 2 - 2 * len(stack)
        offsets.add(offset)
        if pc == stop:
            assert stack == (('return', 0x3FFF),)
            exits.add(offset)
            cpu_save_at_boundaries.add(saved_cpu)
            continue
        if pc == 0x3FFF:
            assert not stack
            exits.add(offset)
            cpu_save_at_boundaries.add(saved_cpu)
            continue
        row = code[pc]
        operation = row['operation']
        following = pc + len(bytes.fromhex(row['hex']))
        if pc == 0xD4DC and clip_targets:
            assert operation == 'JP (HL)'
            assert stack[-3:] == (('fabricated', 0xD4DD),) * 3, 'Неполный подставной кадр'
            pending.extend((target, stack, saved, saved_cpu) for target in clip_targets)
        elif branch := BRANCH.fullmatch(operation):
            mnemonic, condition, target = branch.groups()
            target = int(target, 16)
            if mnemonic == 'CALL':
                writes.update((offset - 2, offset - 1))
                pending.append((target, stack + (('return', following),), saved, saved_cpu))
            else:
                pending.append((target, stack, saved, saved_cpu))
            if condition or mnemonic == 'DJNZ':
                pending.append((following, stack, saved, saved_cpu))
        elif operation.startswith('PUSH '):
            writes.update((offset - 2, offset - 1))
            item = ('fabricated', 0xD4DD) if pc in (0xD4D9, 0xD4DA, 0xD4DB) else ('data', 0)
            if item[0] == 'fabricated':
                assert operation == 'PUSH DE'
            pending.append((following, stack + (item,), saved, saved_cpu))
        elif operation.startswith('POP '):
            assert stack
            if pc in DISCARDED_CALLS:
                assert operation == 'POP AF' and stack[-1][0] == 'return'
            elif pc in (0xD4E0, 0xD4E1, 0xDB59, 0xDB5A, 0xDB5B):
                assert stack[-1] == ('fabricated', 0xD4DD)
            else:
                assert stack[-1][0] == 'data', (root, pc, stack)
            pending.append((following, stack[:-1], saved, saved_cpu))
        elif operation == 'LD (#DFB4),SP':
            assert stack[-1][0] == 'data'
            saved_at.setdefault(pc, set()).add(offset)
            pending.append((following, stack, stack, saved_cpu))
        elif operation == 'LD SP,(#DFB4)':
            # Проверка происхождения сохраняемого кадра, исходное дисковое слово не подставляется как адрес.
            assert saved is not None, ('Чтение RasterStack до записи', root, pc)
            restored_at.setdefault(pc, set()).add(2 - 2 * len(saved))
            pending.append((following, saved, saved, saved_cpu))
        elif (pc, operation) in ((0xC14C, 'LD (#C22E),SP'), (0xC4E6, 'LD (#C5B6),SP')):
            assert stack == (('return', 0x3FFF),)
            pending.append((following, stack, saved, True))
        elif pc in (0xC14B, 0xC4E5) and operation == 'HALT':
            # Продолжение требует внешнего пробуждения с сохранением контекста, сам IRQ этим обходом не исполняется.
            pending.append((following, stack, saved, saved_cpu))
        elif match := re.fullmatch(r'LD \(#([0-9A-F]+)\),SP', operation):
            address = int(match[1], 16)
            assert not {address, (address + 1) & 65535}.intersection({0xDFB4, 0xDFB5})
            pending.append((following, stack, saved, saved_cpu))
        elif operation == 'RET' or operation.startswith('RET '):
            assert stack and stack[-1][0] in ('return', 'fabricated'), (root, pc, stack)
            pending.append((stack[-1][1], stack[:-1], saved, saved_cpu))
            if operation != 'RET':
                pending.append((following, stack, saved, saved_cpu))
        else:
            assert 'SP' not in operation, (root, pc, operation)
            assert not operation.startswith(('RST', 'JP ', 'JR ', 'CALL ', 'DJNZ ',
                                             'HALT', 'RETI', 'RETN', 'EX (SP)'))
            pending.append((following, stack, saved, saved_cpu))
    assert exits == ({0} if stop is not None else {2})
    return dict(root=root, states=len(seen), visited_pcs=len({state[0] for state in seen}),
                SP_offset_interval=[min(offsets), max(offsets)],
                stack_write_offset_interval=[min(writes), max(writes)] if writes else [],
                return_SP_offsets=sorted(exits),
                original_CPU_SP_saved_at_boundaries=sorted(cpu_save_at_boundaries),
                RasterStack_writers=[dict(PC=pc, offsets=sorted(values))
                                     for pc, values in sorted(saved_at.items())],
                RasterStack_restores=[dict(PC=pc, offsets=sorted(values))
                                      for pc, values in sorted(restored_at.items())])


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    rows = next(group['instructions'] for group in json.loads(flow_bytes) if group['name'] == 'Map')
    code = {row['address']: row for row in rows}
    for row in rows:
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
    direct_writers = []
    for row in rows:
        if match := re.fullmatch(r'LD \(#([0-9A-F]+)\),(A|HL|DE|BC|SP|IX|IY)', row['operation']):
            address = int(match[1], 16)
            width = 1 if match[2] == 'A' else 2
            if {(address + index) & 65535 for index in range(width)}.intersection({0xDFB4, 0xDFB5}):
                direct_writers.append(row['address'])
    assert direct_writers == [0xE2D7, 0xE387, 0xE498]
    results = [walk(code, root) for root in (0xE681, 0xE688, 0xE68F, 0xE696, 0xE69D, 0xE6A4)]
    writers = {row['PC'] for result in results for row in result['RasterStack_writers']}
    restores = {row['PC'] for result in results for row in result['RasterStack_restores']}
    assert writers == {0xE2D7, 0xE387, 0xE498}
    assert len(restores) == 6
    assert all(row['offsets'] == [-2] for result in results
               for row in result['RasterStack_writers'] + result['RasterStack_restores'])
    # Обход геометрического диспетчера и его единственного прямого вызова в префиксе главного рисователя.
    dispatcher = walk(code, 0xDFC3)
    prefix = walk(code, 0xC000, 0xC0A4)
    assert dispatcher['stack_write_offset_interval'] == [-14, -1]
    assert prefix['stack_write_offset_interval'] == [-16, -1]
    assert prefix['return_SP_offsets'] == [0]
    direct_dispatch_calls = [row['address'] for row in rows
                            if re.fullmatch(r'(CALL|JP|JR) (?:(?:\w+),)?#DFC3', row['operation'])]
    assert direct_dispatch_calls == [0xC0A1]
    # Сверка всех исходных табличных целей, общий D4DD является продолжением, а не прямой целью таблицы.
    dispatch_bytes = (ROOT / 'Tools/Disasm/Reports/MapClipDispatch.json').read_bytes()
    dispatch = json.loads(dispatch_bytes)
    assert dispatch['passed']
    codes = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    assert dispatch['valid_outcodes'] == list(codes)
    assert {(row['first'], row['second'], row['index']) for row in dispatch['pairs']} == {
        (first, second, (first << 4) | second) for first in codes for second in codes}
    clip_targets = sorted({row['target'] for row in dispatch['pairs']})
    for pair in dispatch['pairs']:
        index = pair['index']
        low = disk[entries[7]['offset'] + 0x1E00 + index]
        high = disk[entries[7]['offset'] + 0x1F00 + index]
        assert low + 256 * high == pair['target']
    assert 0xD4DD not in clip_targets
    assert code[0xD4D6]['operation'] == 'LD DE,#D4DD'
    scene_before_sectors = walk(code, 0xC000, 0xC173, clip_targets)
    assert scene_before_sectors['stack_write_offset_interval'] == [-24, -1]
    assert scene_before_sectors['return_SP_offsets'] == [0]
    assert scene_before_sectors['original_CPU_SP_saved_at_boundaries'] == [True]
    assert code[0xC14C]['operation'] == 'LD (#C22E),SP'
    sector_bytes = (ROOT / 'Tools/Disasm/Reports/MapSectorStackDomainInspection.json').read_bytes()
    sector = json.loads(sector_bytes)
    assert sector['passed'] and sector['control_flow_sha256'] == sha256(flow_bytes).hexdigest()
    assert sector['original_disk_sha256'] == manifest['sha256']
    assert sector['source_script_sha256'] == sha256(
        (ROOT / 'Tools/Disasm/Research/InspectMapSectorStackDomain.py').read_bytes()).hexdigest()
    sector_scene = next(row for row in sector['profiles'] if row['name'] == 'DrawMapScene')
    assert sector_scene['start'] == 0xC173 and sector_scene['stop_before_SP_restore'] == 0xC22D
    assert sector_scene['exit_SP'] == [0xF600]
    assert code[0xC22D]['operation'] == 'LD SP,#0000'
    assert bytes.fromhex(code[0xC22D]['hex']) == bytes.fromhex('310000')
    assert code[0xC230]['operation'] == 'RET'
    # Контроль сохранения обычного SP по верному адресу операнда восстановления.
    misplaced_save = dict(code)
    misplaced_save[0xC14C] = dict(code[0xC14C], operation='LD (#C24E),SP')
    without_cpu_save = walk(misplaced_save, 0xC000, 0xC173, clip_targets)
    assert without_cpu_save['original_CPU_SP_saved_at_boundaries'] == [False]
    # Контроль полного тройного кадра, удаление одной копии должно отвергнуть косвенный переход.
    missing_copy = dict(code)
    missing_copy[0xD4DB] = dict(code[0xD4DB], operation='NOP', hex='00')
    try:
        walk(missing_copy, 0xD48B, clip_targets=clip_targets)
    except AssertionError as error:
        assert 'Неполный подставной кадр' in str(error)
        missing_copy_rejected = True
    else:
        raise AssertionError('Не отвергнут неполный подставной кадр')
    # Контроль записи другого слова, последующая загрузка RasterStack больше не имеет доказанного источника.
    altered = dict(code)
    altered[0xE2D7] = dict(code[0xE2D7], operation='LD (#DFB6),SP')
    try:
        walk(altered, 0xE681)
    except AssertionError as error:
        assert 'Чтение RasterStack до записи' in str(error)
        rejected = True
    else:
        raise AssertionError('Не отвергнуто отсутствие писателя RasterStack')
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  verified_Map_instructions=len(rows), profiles=results,
                  direct_RasterStack_word_writers=direct_writers,
                  dispatcher=dispatcher, DrawMapScene_prefix=prefix,
                  DrawMapScene_prefix_stop=0xC0A4,
                  Map_direct_dispatcher_calls=direct_dispatch_calls,
                  clip_dispatch_report_sha256=sha256(dispatch_bytes).hexdigest(),
                  original_clip_table_targets=clip_targets,
                  original_clip_table_words_preserved_required=True,
                  DrawMapScene_before_sectors=scene_before_sectors,
                  DrawMapScene_sector_boundary=0xC173,
                  incomplete_clip_frame_negative_control_rejected=missing_copy_rejected,
                  HALT_C14B_requires_context_preserving_wakeup=True,
                  sector_stack_report_sha256=sha256(sector_bytes).hexdigest(),
                  full_DrawMapScene_stack_composition=dict(
                      ordinary_stack_write_offsets=[-24, -1],
                      original_SP_saved_at=0xC14C, restore_operand=0xC22E,
                      restore_instruction=0xC22D, final_RET=0xC230,
                      final_SP_offset=2, restore_operand_external_overwrite_excluded=True,
                      sector_stack_profile=sector_scene,
                      raster_addresses_or_IRQ_safety_not_proved=True),
                  misplaced_CPU_SP_save_negative_control_detected=True,
                  missing_RasterStack_writer_negative_control_rejected=rejected,
                  all_condition_outcomes_included=True, preserved_return_words_required=True,
                  RasterStack_external_overwrite_excluded=True,
                  data_arithmetic_evaluated=False, IRQ_delivered=False,
                  ordinary_caller_SP_not_established=True,
                  global_marker_tail_nonuse_proved=False,
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MapArcStackDomainInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, roots=len(results), states=sum(row['states'] for row in results),
                stack_write_offset_interval=[-6, -1], RasterStack_offset=-2,
                dispatcher_states=dispatcher['states'], prefix_states=prefix['states'],
                prefix_stack_write_offset_interval=prefix['stack_write_offset_interval'],
                scene_before_sectors_states=scene_before_sectors['states'],
                scene_before_sectors_stack_write_offsets=scene_before_sectors['stack_write_offset_interval'])


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
