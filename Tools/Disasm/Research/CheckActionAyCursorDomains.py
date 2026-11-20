"""Замыкание исходных писателей и строк курсоров AY относительно узлов очереди.

Документация ../../../Docs/ActionAyEffects.md#области-курсоров-и-очередь-отрисовки
"""
from hashlib import sha256
import json
import re

from CheckActionParameterActivation import flat_action
from CheckArchiveEngineSource import ROOT


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    instructions = next(region for region in flow if region['name'] == 'Action')['instructions']
    code = {row['address']: row for row in instructions}

    def physical(row):
        data = bytes.fromhex(row['hex'])
        start = entries[row['slot']]['offset'] + row['offset']
        assert disk[start:start + len(data)] == data

    targets = {0xECA9, 0xECAA, 0xECF6, 0xECF7}
    found = []
    for row in instructions:
        operation = row['operation']
        match = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', operation)
        if match:
            target = int(match[1], 16)
            size = 1 if match[2] == 'A' else 2
            if targets.intersection((target + n) & 65535 for n in range(size)):
                physical(row)
                found.append(row)
    modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
    registered = [row for row in modified if row.get('target_region', row['region']) == 'Action'
                  and row['region'] == 'Action' and row['target'] in targets]
    assert {row['address'] for row in found} == {row['writer'] for row in registered}
    assert len(found) == len(registered) == 27
    internal = {0xECDD, 0xECE4, 0xED2E, 0xED35}
    initial = {0xECA9: set(), 0xECF6: set()}
    external = []
    for row in found:
        if row['address'] in internal:
            continue
        position = instructions.index(row)
        # Последняя установка HL непосредственно перед записью, разрешены лишь сохранения того же HL.
        prefix = []
        for previous in reversed(instructions[max(0, position - 3):position]):
            physical(previous)
            prefix.append(previous)
            if load := re.fullmatch(r'LD HL,#([0-9A-F]{4})', previous['operation']):
                value = int(load[1], 16)
                break
            assert previous['operation'] in ('LD (#ECA9),HL', 'LD (#ECF6),HL')
        else:
            raise AssertionError(('Не установлен источник HL', row))
        target = int(re.search(r'#([0-9A-F]{4})', row['operation'])[1], 16)
        assert target in initial
        initial[target].add(value)
        external.append(dict(pc=row['address'], target=target, value=value,
                             source_pc=prefix[-1]['address']))
    assert initial == {0xECA9: {0, 0xEDA8, 0xEDC1, 0xEE02, 0xEE1B, 0xEE34, 0xEF22, 0xEF3B},
                       0xECF6: {0, 0xED8F, 0xEE4D}}
    # Весь потребитель сверяется физически, существенные продвижения HL проверяются отдельно.
    for pc, row in code.items():
        if 0xECA8 <= pc < 0xED8F:
            physical(row)
    for pc, operation in {
        0xECAB: 'LD A,H', 0xECAC: 'OR A', 0xECAD: 'JR Z,#ECF5',
        0xECE1: 'OR A', 0xECE2: 'JR NZ,#ECF5',
        0xECF8: 'LD A,H', 0xECF9: 'OR A', 0xECFA: 'JR Z,#ED46',
        0xED32: 'OR A', 0xED33: 'JR NZ,#ED46',
    }.items():
        assert code[pc]['operation'] == operation
    # Хвост канала C не использует указатель потока как адрес RAM.
    for pc, row in code.items():
        if 0xED46 <= pc < 0xED8F:
            operation = row['operation']
            if not operation.startswith(('IN ', 'OUT ')):
                assert not re.search(r'\((?:HL|DE|BC|SP|IX|IY)', operation)
    relevant = [(pc, row['operation']) for pc, row in sorted(code.items())
                if 0xECA8 <= pc <= 0xED46 and
                ('HL' in row['operation'] or row['operation'] == 'OUTI'
                 or '#ECAA' in row['operation'] or '#ECF7' in row['operation'])]
    assert relevant == [(0xECA8, 'LD HL,#0000'), (0xECB7, 'OUTI'), (0xECC1, 'OUTI'),
        (0xECCD, 'OR (HL)'), (0xECD2, 'INC HL'), (0xECDB, 'OUTI'),
        (0xECDD, 'LD (#ECA9),HL'), (0xECE0, 'LD A,(HL)'), (0xECE4, 'LD (#ECAA),A'),
        (0xECF5, 'LD HL,#0000'), (0xED05, 'OUTI'), (0xED0F, 'OUTI'),
        (0xED1C, 'LD A,(HL)'), (0xED23, 'INC HL'), (0xED2C, 'OUTI'),
        (0xED2E, 'LD (#ECF6),HL'), (0xED31, 'LD A,(HL)'), (0xED35, 'LD (#ECF7),A')]
    memory = flat_action()
    skipped = {0x8F00 + 14 * node + field for node in range(18) for field in (1, 2)}
    streams = []
    all_reads = set()
    for start in sorted(set.union(*initial.values()) - {0}):
        cursor, active, reads = start, [], set()
        while True:
            assert memory[cursor] != 0
            active.append(cursor)
            reads.update(range(cursor, cursor + 5))
            cursor += 4
            assert cursor <= 0xEF4F
            if memory[cursor] == 0:
                break
        assert not skipped.intersection(reads)
        all_reads.update(reads)
        streams.append(dict(start=start, active_rows=len(active), terminator=cursor,
                            active_cursors=active, disabled_cursor_low_byte=cursor & 255))
    assert len(streams) == 9 and sum(row['active_rows'] for row in streams) == 110
    assert (min(all_reads), max(all_reads)) == (0xED8F, 0xEF4F)
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        direct_registered_writers=len(found), external_writers=external,
        internal_writer_sites=sorted(internal), streams=streams,
        active_rows=110, stream_read_min=min(all_reads), stream_read_max=max(all_reads),
        skipped_queue_addresses=sorted(skipped), stream_read_queue_intersections=sorted(skipped & all_reads),
        cursor_RAM_write_addresses=sorted(targets),
        requires_only_registered_cursor_updates_and_original_stream_bytes=True,
        requires_original_UpdateAyEffects_and_bank_0=True,
        requires_CPU_return_stack_outside_queue=True,
        indirect_ROM_stack_and_external_cursor_writers_exhausted=False,
        malformed_cursor_can_read_queue_bytes=True,
        global_unusedness_proved=False, CPU_execution=False, assembly_executed=False)
    (reports / 'ActionAyCursorDomainsInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    result = inspect()
    print('Писателей:', result['direct_registered_writers'], 'строк:', result['active_rows'],
          'пересечений:', result['stream_read_queue_intersections'])
