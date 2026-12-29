"""Действующие смещения трёх JR после выбора модели по OffsetPhase1.

Документация: ../../../Docs/ActionPerspective.md#переходы-при-чтении-фазы-вместо-индекса
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import CheckSt11PhaseCopy as scene
from InspectZ80 import decoder
from skoolkit.simutils import A, B, C, H, IFF, L, PC, R, SP, T

ROOT = Path(__file__).resolve().parents[3]
REPORTS = ROOT / 'Tools/Disasm/Reports'
PATCH = ((0xD5DB, 0xD7AB), (0xD5DE, 0xD7C6), (0xD5E1, 0xD9B8))
COPY = scene.copy


def owners(action):
    """Начало исходной инструкции, содержащей каждый проверяемый байт."""
    control = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
    region, = (part for part in control if part['name'] == 'Action')
    result = {}
    for op in region['instructions']:
        address = op['address']
        if not 0xD720 <= address < 0xDA40:
            continue
        raw = bytes.fromhex(op['hex'])
        assert op['slot'] == 17 and address == op['offset'] + 0x6000
        assert raw == action[op['offset']:op['offset'] + len(raw)]
        for index in range(len(raw)):
            assert address + index not in result
            result[address + index] = address
    return result


def observe_entry(cpu, memory, phase, pc):
    """Первая фактически выбранная команда после изменения относительного перехода."""
    r = cpu.registers
    assert r[PC] == pc and memory.o7ffd == 0x10 and not r[IFF]
    # Декодируем текущие байты по адресу исполнения, включая изменённые операнды соседних команд.
    window = bytearray(65536)
    window[pc:pc+4] = bytes(memory[pc:pc+4])
    inst, = decoder(window).disassemble(pc, pc+1, 'h')
    raw = bytes(inst.bytes)
    start = list(r)
    if phase == 0xAD:
        address = r[H]*256 + r[L]
        argument = memory[address]
    cpu.run()
    event = dict(operation=inst.operation, raw=raw.hex(), next_pc=r[PC], cycles=r[T]-start[T])
    if raw == bytes([0xD7]):
        # Второй байт адреса внутри команды становится RST #10, PUSH занимает поле First первой точки.
        assert start[SP] == 0x8E04 and r[SP] == 0x8E02 and r[PC] == 0x10
        assert bytes(memory[0x8E02:0x8E04]) == (pc+1).to_bytes(2, 'little')
        event.update(return_address=pc+1, stack_after=r[SP])
    if phase == 0x0F:
        assert pc == 0xD77C and raw[:2] == bytes.fromhex('01 3E') and len(raw) == 3
        assert r[PC] == 0xD77F and (r[B], r[C]) == (raw[2], raw[1])
        event['BC'] = r[B]*256 + r[C]
    if phase == 0xAD:
        assert pc == 0xD73B and raw == bytes([0xAE]) and r[PC] == 0xD73C
        assert r[A] == start[A] ^ argument
        event.update(hl=address, operand=argument, input_a=start[A], result_a=r[A])
    if phase in (0x29, 0x2D):
        assert pc == 0xD7AB and raw == bytes.fromhex('18 FE')
        # У JR с возвратом к себе нет записи в RAM. За 128 выполнений R возвращается к входному значению.
        memory.writes.clear()
        memory.recording = True
        for _ in range(127):
            assert r[PC] == pc
            cpu.run()
        memory.recording = False
        start[T] += 128 * 12
        assert list(r) == start and not memory.writes and r[R] == start[R]
        event.update(self_jumps=128, return_to_initial_R=True)
    return event


def project(cpu, memory, phase, step, *, action, basis, code):
    # Повторно выполняем штатный копировщик до его возврата либо изменения первого байта собственного кода.
    record = COPY(cpu, memory, phase, step)
    assert record == basis['copies'][phase]
    if record['first_code_byte_written']:
        return dict(phase=phase, stop='copy_overwrites_entry')
    r = cpu.registers
    assert r[PC] == 0xD5D0 and memory.o7ffd == 0x10
    assert bytes(memory[0xD5D0:0xD5E4]) == action[0x75D0:0x75E4]
    stream = bytes(memory[scene.BUFFER:scene.BUFFER + record['bytes_written']])
    assert sha256(stream).hexdigest() == record['data_sha256']
    exponent, mask = stream[1:3]
    displacement = (6 - exponent) & 255
    delta = (displacement ^ 128) - 128
    # Проверяем не только конечную RAM, но и событие записи при повторном значении операнда.
    memory.writes.clear()
    memory.recording = True
    try:
        for pc in (0xD5D0, 0xD5D3, 0xD5D5, 0xD5D8, 0xD5DA, 0xD5DB, 0xD5DE, 0xD5E1):
            assert r[PC] == pc
            memory.pc = pc
            cpu.run()
    finally:
        memory.recording = False
    assert r[PC] == 0xD5E4 and memory.writes == [(0, 0x1699, 4)] + [
        (0, jr + 1 - 0xC000, displacement) for _, jr in PATCH]
    targets = []
    for _, jr in PATCH:
        assert bytes(memory[jr:jr+2]) == bytes([0x18, displacement])
        pc = jr + 2 + delta
        targets.append([pc, code[pc], memory[pc]])
    out = dict(phase=phase, source=record['source'], exponent=exponent, mask=mask,
               displacement=delta, targets=targets)
    # Нулевая маска останавливает обход до проекции. В остальных случаях проверяем первую глубину.
    # Подготовка углов может изменить байт назначения между записью смещения и выполнением JR.
    target_pc = targets[0][0]
    updates = []
    for _ in range(20000):
        pc = r[PC]
        if pc == 0xD5E8 and not mask:
            old_sp = r[SP]
            cpu.run()
            assert r[SP] == old_sp + 2
            return dict(out, stop='no_group')
        if pc == 0xD7AB:
            assert memory.o7ffd == 0x10 and mask and memory[pc+1] == displacement
            cpu.run()
            assert r[PC] == target_pc and memory[r[PC]] == (updates[-1][1] if updates else targets[0][2])
            stack, byte = r[SP], memory[target_pc]
            entry = observe_entry(cpu, memory, phase, target_pc)
            return dict(out, stop='first_depth_branch', depth_target=target_pc, stack=stack,
                        target_writes=updates, byte_on_arrival=byte, entry=entry)
        before = len(memory.writes)
        memory.recording, memory.pc = True, pc
        cpu.run()
        memory.recording = False
        for bank, offset, value in memory.writes[before:]:
            if bank == 0 and offset + 0xC000 == target_pc:
                updates.append([pc, value])
    raise AssertionError((phase, hex(r[PC])))


def input_sources(action):
    """Отслеживаем две восьмёрки, происхождение у них разное."""
    from skoolkit.simutils import IXh, IXl
    registers, events = [], []
    original = scene.trace_flight

    def watch_boot(*args, **kwargs):
        registers.append(kwargs['boot_simulator'].registers)
        return original(*args, **kwargs)

    class OriginMemory(scene.TrackedStorage):
        def __setitem__(self, address, value):
            if registers and isinstance(address, int) and address in (0xD7D7, 0xD0D2, 0x50D2, 0x7ACC):
                r = registers[0]
                if address < 0xC000 or self.o7ffd == 0x1E:
                    src = (r[IXh]*256 + r[IXl] - 1) if r[PC] == 0xAB5F else r[H]*256 + r[L]
                    if r[PC] in (0x420A, 0xAB3C, 0xAB5F, 0xA83C):
                        assert self[src] == value
                        events.append((r[PC], self.o7ffd, src, address, value))
            super().__setitem__(address, value)

    with patch.object(scene, 'TrackedStorage', OriginMemory), patch.object(scene, 'trace_flight', watch_boot):
        snapshot = scene.boot_state()
    # Оригинал ACTION загружен на #6000. LDIR загрузчика сдвигает часть кода на #023D вниз.
    assert events == [(0x420A, 0x18, 0x7D09, 0x7ACC, 8),
                      (0xAB3C, 0x1E, 0xC28E, 0xD7D7, 8),
                      (0xAB5F, 0x1E, 0xD7D7, 0xD0D2, 8),
                      (0xA83C, 0x1E, 0xD0D2, 0x50D2, 8)], events
    symbols = json.loads((REPORTS/'Symbols.json').read_bytes())
    assert symbols['ActionSpawnModels.Class03'] == 0x7ACC
    assert int.from_bytes(action[0x1D09:0x1D0B], 'little') == symbols['ActionSpawnModels.C7B08_0'] == 0x7B08
    # Слот PANEL содержит HR, двенадцать первых байтов предшествуют потоку.
    panel = scene.payload(25)
    base = 256 * (16 * scene.DISK[25*16+15] + scene.DISK[25*16+14])
    assert panel == scene.DISK[base:base+len(panel)] and panel[:6] == bytes.fromhex('48 52 00 1B B7 05')
    stream = (ROOT/'Source/Screens/Panel25/Screen00.Bitstream.bin').read_bytes()
    assert stream == panel[12:0x5B7] and stream[0x282] == 8
    banks = snapshot[0]
    assert banks[5][0x10D2] == banks[6][0x10D2] == banks[5][0x3ACC] == 8
    assert symbols['ActionModels.R1780_0C'] + 2 == 0xD7CD
    assert banks[4][0x17CD] == scene.payload(24)[0x17CD] == 0x37
    return snapshot, dict(loader_transfers=events, spawn_pointer_file_offset=0x1D09,
                          panel_file_offset=0x28E, panel_disk_offset=base+0x28E, panel_stream_offset=0x282)


def control(cpu, memory, phase, step):
    """Только контрольный вариант в копии RAM перед одиннадцатым вызовом."""
    address = {0x29: 0x7ACC, 0x2D: 0x50D2}[phase]
    assert memory[address] == 8
    memory[address] = 6
    record = COPY(cpu, memory, phase, step)
    assert record['source'] == address-1 and record['stop'] == 0xD5D0 and memory[0x9F1D] == 6
    for _ in range(20000):
        if cpu.registers[PC] == 0xD7AB:
            assert bytes(memory[0xD7AB:0xD7AE]) == bytes.fromhex('18 00 29')
            cpu.run()
            assert cpu.registers[PC] == 0xD7AD
            return dict(phase=phase, prepared_address=address, old=8, replacement=6,
                        copied_bytes=record['bytes_written'], entry=cpu.registers[PC])
        cpu.run()
    raise AssertionError(phase)


def inspect():
    raw = (REPORTS / 'St11PhaseCopyVerification.json').read_bytes()
    basis = json.loads(raw)
    assert basis['passed'] and basis['original_disk_sha256'] == sha256(scene.DISK).hexdigest()
    assert basis['source_sha256'] == sha256(Path(scene.__file__).read_bytes()).hexdigest()
    action = scene.payload(17)
    start = 256 * (16 * scene.DISK[17*16+15] + scene.DISK[17*16+14])
    assert scene.DISK == (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert action == scene.DISK[start:start + 0xA000]
    snapshot, provenance = input_sources(action)
    assert [sha256(bank).hexdigest() for bank in snapshot[0]] == basis['initial_banks_sha256']
    code = owners(action)

    def capture(cpu, memory, phase, step):
        return project(cpu, memory, phase, step, action=action, basis=basis, code=code)

    # Подмена обёртки сохраняет исходный COPY и все проверки трассы. Между COPY и JR снимок не загружается.
    with patch.object(scene, 'copy', capture):
        rows = [scene.frame(snapshot, phase) for phase in range(256)]
    with patch.object(scene, 'copy', control):
        controls = [scene.frame(snapshot, phase) for phase in (0x29, 0x2D)]
    assert all(c['copied_bytes'] == basis['copies'][c['phase']]['bytes_written'] for c in controls)
    returned = [r for r in rows if 'exponent' in r]
    reached = [r for r in returned if 'depth_target' in r]
    assert len(returned) == basis['copy_returns'] == 251
    assert all(1 <= r['exponent'] <= 6 for r in rows[::2])
    assert (rows[0x63]['depth_target'], rows[0x99]['depth_target']) == (0xD7E6, 0xD79F)
    assert rows[0x65]['targets'][2][0] == 0xDA32 and rows[0x71]['targets'][2][0] == 0xD9F5
    assert len(reached) == 225 and len(reached) - sum(r['phase'] % 2 for r in reached) == 126
    assert [r['phase'] for r in reached if r['depth_target'] == 0xD7AB] == [0x29, 0x2D]
    assert [(r['phase'], r['target_writes']) for r in reached if r['target_writes']] == [
        (0x0F, [[0xD6C9, 1]]), (0xAD, [[0xD6B4, 0xAE]])]
    assert [(rows[n]['source'], rows[n]['exponent']) for n in (0x29, 0x2D, 0x0F, 0xAD)] == [
        (0x7ACB, 8), (0x50D1, 8), (0xD7CC, 0x37), (0x30D9, 0x78)]
    assert [r['phase'] for r in rows[::2] if r['stop'] == 'no_group'] == [0xBC, 0xBE]
    assert all(r['stack'] == 0x8E04 for r in reached)
    assert sum(r['entry']['raw'] == 'd7' for r in reached) == 9
    assert rows[0xAD]['entry']['hl'] == 0xFFCD and rows[0xAD]['entry']['operand'] == 0
    result = dict(passed=True, source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  original_disk_sha256=basis['original_disk_sha256'], basis_sha256=sha256(raw).hexdigest(),
                  control_flow_sha256=sha256((REPORTS / 'ControlFlow.json').read_bytes()).hexdigest(),
                  provenance=provenance, prepared_controls=controls, outcomes=dict(Counter(r['stop'] for r in rows)), written_pairs=list(PATCH),
                  stores=3 * len(returned), distinct_displacements=len({r['displacement'] for r in returned}),
                  unusual_exponents=sum(not 1 <= r['exponent'] <= 6 for r in returned),
                  depth_entries_inside_original_instruction=sum(r['depth_target'] != r['targets'][0][1] for r in reached),
                  target_fields=['address', 'original_instruction', 'byte_after_JR_setup'],
                  first_depth_entry_instruction_executed=True, axis_branches_only_computed_here=True, prepared_object_list=True,
                  disk_calls_substituted=True, interrupts_during_test=False, usual_game_scene_proved=False,
                  native_execution=False, assembly_executed=False, phases=rows)
    (REPORTS / 'St11PhaseBranchesVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print({name: value for name, value in result.items() if name != 'phases' and 'sha256' not in name})


if __name__ == '__main__':
    inspect()
