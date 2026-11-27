"""Созданная ракетой класса 3 запись State08 до первого разрешения цели.

Документация ../../../Docs/ActionArrivalState.md#ракета-созданная-объектом-класса-3
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckCreatedState02BelowThreshold import check
from CheckIntro import ROOT
from CheckMusic import PC, SP
from ReferenceActionArrivalState import ArrivalMachine
from ReferenceControlsTextQueue import QUEUE, PRODUCER


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    modified_bytes = (reports / 'ModifiedCode.json').read_bytes()
    flow, modified = json.loads(flow_bytes), json.loads(modified_bytes)
    code = {region['name']: {row['address']: row for row in region['instructions']}
            for region in flow if region['name'] in ('Action', 'Voxel')}
    mutable = {name: {row['target'] + i for row in modified
                     if row.get('target_region') == name for i in range(row['size'])}
               for name in code}

    def observe(memory, cpu, patched):
        missile, target = 0xA180, 0xA140
        original_missile = bytes(memory[missile:missile + 64])
        assert (original_missile[10], original_missile[15], original_missile[17],
                original_missile[18]) == (8, 1, 0, 0x11)
        # Проверка ресурсов, подготовленных до первого создателя, по исходным файлам TRD.
        for slot, bank, origin in ((20, 3, 0xC000), (21, 3, 0xEC00), (24, 4, 0xC000)):
            entry = entries[slot]
            raw = disk[entry['offset']:entry['offset'] + entry['length']]
            assert bytes(memory.banks[bank][origin - 0xC000:origin - 0xC000 + len(raw)]) == raw
        rom = bytes(memory.memory[0])
        rank_before = bytes(memory[0x9BCE:0x9BD0])
        queue_before = bytes(memory.banks[1][QUEUE & 0x3FFF:(QUEUE & 0x3FFF) + 34])
        producer_before = bytes(memory.banks[1][PRODUCER & 0x3FFF:(PRODUCER & 0x3FFF) + 2])
        memory.field = missile + 17
        phases = []
        for call in range(1, 513):
            # Подготовка только внешнего вызова, поля ракеты и цели сохраняются.
            assert bytes(memory[0xBFFE:0xC000]) == b'\xFF\x3F'
            assert memory[missile + 10] == 8 and memory[missile + 18] == 0x11
            cpu.registers[PC], cpu.registers[SP] = 0xF57F, 0xBFFE
            cpu.registers[8:10] = [missile >> 8, missile & 255]
            before = bytes(memory[missile:missile + 64])
            reference = ArrivalMachine(memory.banks, cpu.registers)
            reference.arrival(rom)
            memory.events, memory.writes = [], []
            memory.recording = True
            port_begin = len(cpu.tracer.writes)
            visited = set()
            for steps in range(10000):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:break
                bank = memory.o7ffd & 7
                name = 'Voxel' if pc >= 0xC000 and bank == 3 else 'Action'
                assert pc < 0xC000 or bank in (0, 3), (pc, bank)
                row = code[name][pc]
                raw = bytes.fromhex(row['hex'])
                start = entries[row['slot']]['offset'] + row['offset']
                assert disk[start:start + len(raw)] == raw
                # Проверка изменений исполняемого операнда по зарегистрированным предшествующим записям.
                for index, original in enumerate(raw):
                    address = pc + index
                    value = memory[address]
                    physical = (5 if address < 0x8000 else 2 if address < 0xC000 else bank,
                                address & 0x3FFF)
                    if value != original:
                        assert address in mutable[name] and patched.get(physical) == value, (pc, address)
                write_begin = len(memory.writes)
                memory.watching = True
                cpu.run()
                memory.watching = False
                for page, offset, value in memory.writes[write_begin:]:patched[page, offset] = value
                visited.add((name, pc))
            else:raise AssertionError(('Нет возврата State08', call))
            memory.recording = False
            # Сравнение полного возврата с независимой числовой моделью, T не моделируется.
            assert all(cpu.registers[i] == reference.r[i] for i in (*range(25), 26, 27)), call
            assert all(bytes(memory.banks[i]) == bytes(reference.banks[i]) for i in range(8)), call
            assert Counter(memory.writes) == Counter(reference.writes), call
            assert cpu.tracer.writes[port_begin:] == reference.ports
            assert memory.o7ffd == 16 and cpu.registers[SP] == 0xC000
            assert bytes(memory[0x9BCE:0x9BD0]) == rank_before
            assert bytes(memory.banks[1][QUEUE & 0x3FFF:(QUEUE & 0x3FFF) + 34]) == queue_before
            assert bytes(memory.banks[1][PRODUCER & 0x3FFF:(PRODUCER & 0x3FFF) + 2]) == producer_before
            phases.append(dict(call=call, instructions=steps, writes=len(memory.writes),
                path=reference.path, field11_events=memory.events,
                missile_before=before.hex(), missile_after=bytes(memory[missile:missile + 64]).hex(),
                target_after=bytes(memory[target:target + 64]).hex(),
                ports=reference.ports, executed_instruction_sites=len(visited)))
            if 'approach_near_effect_target' in reference.path:
                assert memory.events == [('read', 0xF630, 0)]
                assert ('Action', 0xF63A) not in visited
                assert not any(path.startswith('text_') or path == 'arrival_counter_incremented'
                               for path in reference.path)
                assert memory[target + 12] & 6 == 6
                break
            assert reference.path == ['approach_far'] and not memory.events
        else:raise AssertionError('Ракета не разрешила цель за 512 вызовов')
        return dict(passed=True, calls=len(phases), phases=phases,
            original_missile=original_missile.hex(), ROM_sha256=sha256(rom).hexdigest(),
            instructions=sum(p['instructions'] for p in phases),
            writes=sum(p['writes'] for p in phases), RankScore_unchanged=True,
            text_queue_and_producer_unchanged=True, exact_registers_except_T=True,
            all_eight_banks_and_write_multiplicity_compared=True,
            same_RAM_and_CPU_from_real_creator=True, field_reinitialization_between_calls=False,
            first_near_resolution_complete=True, UpdateObjects_between_calls_executed=False,
            IRQ_executed=False, native_execution=False, assembly_executed=False)

    prefix = check(class3=True, missile_window=True, missile_slot=True,
                   missile_observer=observe, write_report=False)
    arrival = prefix['profiles'][0].pop('missile_continuation')
    dependencies = [Path(__file__), Path(__file__).with_name('CheckCreatedState02BelowThreshold.py'),
        Path(__file__).with_name('CheckActionSpawnedClass3Threshold.py'),
        Path(__file__).with_name('ReferenceActionArrivalState.py'),
        Path(__file__).with_name('ReferenceActionLargeClassEffect.py'),
        Path(__file__).with_name('ReferenceActionLargeEffectChildren.py'),
        ROOT / 'Source/Action/ApproachTargetRecordAndResolve.asm']
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), modified_code_sha256=sha256(modified_bytes).hexdigest(),
        dependency_sha256={p.relative_to(ROOT).as_posix(): sha256(p.read_bytes()).hexdigest() for p in dependencies},
        creation_and_State02=prefix, arrival=arrival,
        scope='Подготовленный State0B создаёт класс 3, 58 полных вызовов его State02 создают ракету. Та же RAM и CPU продолжаются полными вызовами State08 до первого ближнего разрешения цели. Цель и прочие записи между вызовами неподвижны, общий UpdateObjects и IRQ не исполняются. Ресурсы и ROM подготовлены до создания.',
        complete_game_loop_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionCreatedClass3MissileArrivalVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, calls=arrival['calls'], instructions=arrival['instructions'],
                         final=arrival['phases'][-1]), ensure_ascii=False))
    return report


if __name__ == '__main__':main()
