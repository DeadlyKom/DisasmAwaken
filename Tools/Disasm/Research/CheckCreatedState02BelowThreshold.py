"""Созданный State02, выравнивание фаз и две ветви случайного порога.

Документация: ../../../Docs/ActionChildSpawn.md#созданный-state02-ниже-порога
Окно ракеты: ../../../Docs/ActionChildSpawn.md#созданный-state02-и-исключение-класса-09
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionChildInitialByte11 import main as create
from CheckActionParameterActivation import RecordedBanks
from CheckMusic import Simulator, PC, SP
from CheckScreenUpdate import PortTrace
from CheckIntro import ROOT
from ReferenceActionFoldedRandom import step
from ReferenceActionRecordFilters import STREAM_POINTERS
from ReferenceActionRecordCodeStep import apply_codes


def check(*, missile_window=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    tables = {
        name: {row['address']: row for region in flow if region['name'] == name
               for row in region['instructions']}
        for name in ('Action', 'Controls')
    }
    modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
    mutable = {
        name: {row['target'] + offset for row in modified
               if row.get('target_region') == name for offset in range(row['size'])}
        for name in tables
    }
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    # Подбор входа потока до создания ребёнка, сам случайный результат не подставляется.
    low = 0xF0 if missile_window else 0
    seed = next(word for word in range(65536)
                if step(word, 0)['word'] & 255 == low
                and (not missile_window or step(word, 0)['word'] >> 8 >= 0x5F))
    expected = step(seed, 0)
    profiles = []

    class ObservedBanks(RecordedBanks):
        watching = False

        def __getitem__(self, address):
            value = super().__getitem__(address)
            if self.watching and isinstance(address, int) and address == self.field:
                self.events.append(('read', self.cpu.registers[PC], value))
            return value

        def __setitem__(self, address, value):
            if self.watching and address == self.field:
                self.events.append(('write', self.cpu.registers[PC], value))
            super().__setitem__(address, value)

    def observe(memory, cpu, initial, child):
        if memory[child + 10] != 2:
            return
        before = bytes(memory[child:child + 64])
        assert (before[10], before[11], before[17], before[18]) == (2, 1, 40, 9)
        watched = ObservedBanks(banks=memory.banks, out7ffd=memory.o7ffd)
        assert all(watched.banks[i] is memory.banks[i] for i in range(8))
        runner = Simulator(watched)
        runner.registers[:] = cpu.registers[:]
        watched.cpu = runner
        watched.field = child + 17
        watched.events = []
        watched.writes = []
        ports = PortTrace(runner)
        runner.set_tracer(ports)
        patched = {(bank, offset): value for bank, offset, value in memory.writes}
        phases = []
        total_steps = 0
        total_writes = 0
        all_visited = set()
        for call_index in range(1, 257):
            # Подготовка только внешнего вызова, запись и случайное состояние сохраняются между вызовами.
            assert bytes(watched[0xBFFE:0xC000]) == b'\xff\x3f'
            runner.registers[PC] = 0xF138
            runner.registers[SP] = 0xBFFE
            runner.registers[8:10] = [child >> 8, child & 255]
            watched.writes = []
            watched.events = []
            watched.recording = True
            visited = set()
            threshold = []
            overlay_returns = []
            code_reference = None
            code_banks = None
            code_checked = False
            clipping_gate = []
            class_gate = []
            for count in range(50000):
                pc = runner.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == 0xF211:
                    threshold.append(dict(HL=256 * runner.registers[6] + runner.registers[7],
                                          low=runner.registers[7], threshold=watched[child + 17]))
                if pc == 0xF21A:
                    overlay_returns.append(dict(F=runner.registers[1], carry=runner.registers[1] & 1))
                if pc == 0x6268:
                    # Расчёт независимого шага фаз по фактическим входным регистрам и полям ребёнка.
                    code_reference = apply_codes(runner.registers, watched[child + 8],
                                                 watched[child + 9], watched[child + 0x25],
                                                 return_address=0xF204)
                    code_banks = [bytearray(bank) for bank in watched.banks]
                    for address, value in code_reference['writes']:
                        code_banks[2][address & 0x3FFF] = value
                if pc == 0xF204:
                    assert code_reference is not None
                    assert all(value == code_reference['registers'][index]
                               for index, value in enumerate(runner.registers) if index != 25)
                    assert all(bytes(watched.banks[i]) == bytes(code_banks[i]) for i in range(8))
                    code_checked = True
                if pc == 0xEB61:
                    clipping_gate.append(dict(A=runner.registers[0], F=runner.registers[1]))
                if pc == 0xF232:
                    class_gate.append(dict(A=runner.registers[0], F=runner.registers[1]))
                name = 'Controls' if pc >= 0xC000 and watched.o7ffd & 7 == 1 else 'Action'
                row = tables[name][pc]
                raw = bytes.fromhex(row['hex'])
                position = entries[row['slot']]['offset'] + row['offset']
                assert disk[position:position + len(raw)] == raw
                for offset, original in enumerate(raw):
                    address = pc + offset
                    actual = watched[address]
                    if actual != original:
                        bank = 5 if address < 0x8000 else 2 if address < 0xC000 else watched.o7ffd & 7
                        assert address in mutable[name] and patched.get((bank, address & 0x3FFF)) == actual, (pc, address)
                old_writes = len(watched.writes)
                watched.watching = True
                runner.run()
                watched.watching = False
                for bank, offset, value in watched.writes[old_writes:]:
                    patched[bank, offset] = value
                visited.add(pc)
            else:
                raise AssertionError(('Нет полного возврата', call_index))
            watched.recording = False
            assert runner.registers[SP] == 0xC000
            assert watched[child + 17] == 40
            assert bytes(watched[child:child + 6]) == before[:6]
            assert code_checked
            phases.append(dict(call=call_index, instructions=count, writes=len(watched.writes),
                               threshold=threshold, byte11_events=list(watched.events),
                               overlay_returns=overlay_returns,
                               reached_overlay=0xE804 in visited,
                               reached_missile_window=0xF222 in visited,
                               independent_phase_step_checked=code_checked,
                               clipping_gate=clipping_gate,
                               missile_class_gate=class_gate,
                               reached_missile_delay_check=0xF235 in visited,
                               reached_missile_creator=0xF255 in visited,
                               final_MissileDelay=watched[child + 0x14],
                               final_ClassCode=watched[child + 18],
                               screen_write_events=sum(bank == 5 and offset < 0x1800
                                                       for bank, offset, value in watched.writes),
                               final_StateCode=watched[child + 10]))
            total_steps += count
            total_writes += len(watched.writes)
            all_visited.update(visited)
            if threshold:
                assert threshold == [dict(HL=expected['word'], low=low, threshold=40)]
                assert watched.events == [('read', 0xF212, 40)]
                if missile_window:
                    # Проверка полного класса после допусков обоих байтов настоящего случайного слова.
                    assert 0xF222 in visited and 0xF228 in visited
                    assert class_gate and class_gate[0]['A'] == 9 and class_gate[0]['F'] & 64
                    assert not {0xF217, 0xE804, 0xF235, 0xF23C, 0xF249, 0xF255}.intersection(visited)
                    assert not overlay_returns and not clipping_gate
                    assert watched[child + 0x14] == before[0x14]
                else:
                    assert 0xF217 in visited and 0xE804 in visited and 0xF222 not in visited
                    assert len(overlay_returns) == 1
                    assert clipping_gate and clipping_gate[0]['A'] != 0 and not clipping_gate[0]['F'] & 64
                    assert 0xEB62 not in visited
                assert phases[-1]['screen_write_events'] == 0
                assert bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0] + 3]) == bytes(
                    (expected['word'] & 255, expected['word'] >> 8, expected['fold']))
                break
            assert not watched.events
            assert bytes(watched[STREAM_POINTERS[0]:STREAM_POINTERS[0] + 3]) == bytes(
                (seed & 255, seed >> 8, 0))
        else:
            raise AssertionError('Порог не достигнут')
        assert len(phases) == 49
        profiles.append(dict(child=child, created_record=before.hex(),
                             final_record=bytes(watched[child:child + 64]).hex(),
                             phases=phases, instructions=total_steps, writes=total_writes,
                             port_writes=ports.writes, visited=sorted(all_visited)))

    constructor = create(created_record_observer=observe, verify_threshold=False,
                         write_report=False, runtime_tables=True, stream0_input=(seed, 0))
    assert len(profiles) == 1
    dependencies = [Path(__file__), Path(__file__).with_name('CheckActionChildInitialByte11.py'),
                    Path(__file__).with_name('ReferenceActionFoldedRandom.py'),
                    Path(__file__).with_name('ReferenceActionRecordCodeStep.py'),
                    Path(__file__).with_name('CheckActionParameterActivation.py'),
                    Path(__file__).with_name('CheckMusic.py'),
                    ROOT / 'Source/Action/HandleLinkedTargetState.asm',
                    ROOT / 'Source/Action/CheckAndToggleLinkedOverlay.asm',
                    ROOT / 'Source/Action/ToggleTargetOverlay.asm',
                    ROOT / 'Source/Action/CheckMissileSpawnWindow.asm',
                    reports / 'ControlFlow.json', reports / 'ModifiedCode.json']
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  case='missile_window_class9_exclusion' if missile_window else 'below_threshold_overlay',
                  dependency_sha256={path.relative_to(ROOT).as_posix(): sha256(path.read_bytes()).hexdigest()
                                     for path in dependencies},
                  prepared_Stream0_word=seed, prepared_Stream0_fold=0,
                  independent_expected_Stream0=expected, constructor_seed=constructor['seed'],
                  profiles=profiles, same_created_RAM_banks=True,
                  child_fields_not_reinitialized_between_calls=True,
                  all_handler_instruction_bytes_checked_against_disk_or_prior_registered_writes=True,
                  external_call_frames_prepared=True, CONTROL_and_LOG_EXP_prepared=True,
                  UpdateObjects_between_calls_executed=False, complete_game_loop_executed=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    name = ('ActionCreatedState02MissileWindowVerification.json' if missile_window else
            'ActionCreatedState02BelowThresholdVerification.json')
    (reports / name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, calls=len(profiles[0]['phases']),
                          instructions=profiles[0]['instructions'],
                          last=profiles[0]['phases'][-1]), ensure_ascii=False))
    return result


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--missile-window', action='store_true')
    check(missile_window=parser.parse_args().missile_window)
