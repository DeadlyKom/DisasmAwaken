"""Последний шаг трёх прыжков и горизонтальное смещение из соседнего заголовка BAR.

Документация: ../../../Docs/FighterAssets.md#шесть-переходов-после-загрузки-engine
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from unittest.mock import patch

from CheckArchiveEngineSource import ROOT, ARCHIVE, compare_source
from CheckArchiveResidualSpriteCode import check as boot_check
from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckMusic import Simulator
from FighterAssetData import original
from skoolkit.simutils import H, IFF, IXh, IXl, L, PC, SP, T


STATES = (0x4842, 0x4895)
REPORTS = ROOT / 'Tools/Disasm/Reports'


def checkpoint():
    snapshots = []
    path = REPORTS / 'ArchiveResidualSpriteCodeVerification.json'
    previous = path.read_bytes()

    def capture(file, text, *args, **kwargs):
        assert file == path and json.loads(text)['passed']
        return len(text)

    with patch.object(Path, 'write_text', capture), redirect_stdout(StringIO()):
        boot = boot_check(engine_snapshot_observer=snapshots.append)
    snapshot, = snapshots
    assert boot['passed'] and path.read_bytes() == previous
    assert [sha256(bank).hexdigest() for bank in snapshot['banks']] == boot['initial_engine_checkpoint']['bank_sha256']
    return snapshot, boot


class Input(ArchivePorts):
    def read_port(self, registers, port):
        self.reads[port] += 1
        return 255 ^ self.keys.get(port, 0)


def pair(data, i):
    return data[i] * 256 + data[i+1]


def word(data, i):
    return data[i] + data[i+1] * 256


def new_cpu(snapshot, cls=ExtendedMemory):
    memory = cls()
    for bank, data in zip(memory.banks, snapshot['banks'], strict=True):
        bank[:] = data
    memory.roms = tuple(bytearray(image) for image in snapshot['roms'])
    memory.out7ffd(snapshot['page'])
    cpu = Simulator(memory)
    memory.cpu = cpu
    cpu.registers[:] = snapshot['registers']
    ports = Input(memory)
    cpu.set_tracer(ports)
    return cpu, memory, ports


def interrupt(cpu, memory, ports, ix, primary, extra):
    r = cpu.registers
    assert r[PC] == 0x4030 and r[SP] == 0x6000 and r[IFF]
    base = 0x2D if memory[ix] else 0x1E
    ports.keys, ports.reads = {}, Counter()
    for offset, bits in ((base, primary), (0x3C, extra)):
        for i in range(bits.bit_length()):
            if bits & (1 << i):
                at = ix + offset + 3 * i
                port = word(memory, at)
                ports.keys[port] = ports.keys.get(port, 0) | memory[at+2]
    r[T] = (r[T] // cpu.frame_duration + 1) * cpu.frame_duration
    assert cpu.accept_interrupt(r, memory, 0x4048)
    cpu.run(stop=0x4030)
    assert r[SP] == 0x6000


def horizontal(x, side, opponent, view, value):
    # Сначала сохраняется полное слово, при ограничении экранного столбца сравнивается только L.
    candidate = (x - value if side else x + value) & 65535
    low = candidate & 255
    if low <= view + 3:
        if ((low + 23) & 255) < opponent:
            return candidate, x, view, 'left_keep'
        view = max(0, view - 1)
        return candidate, view + 4, view, 'left_limit'
    if low > view + 27:
        if ((low - 23) & 255) >= opponent:
            return candidate, x, view, 'right_keep'
        view = min(58, view + 1)
        return candidate, view + 27, view, 'right_limit'
    return candidate, low, view, 'inside'


def vary_low_byte(cpu, ix, address, step):
    m = cpu.memory
    assert m.memory[3] is m.banks[0] and pair(cpu.registers, H) == address
    assert cpu.registers[PC] == 0x4326 and pair(cpu.registers, IXh) == ix
    assert m[address] == m[address+1] == 0 and m[0x4A4F] == 58
    assert word(m, 0x4A4B) == 92 and m[0x4A59] == 11
    before = b''.join(m.memory)
    ram = bytearray(before)
    trial = Simulator(ram)
    side, x, y, view = m[ix], m[ix+20], m[ix+21], m[0x4A57]
    opponent = m[sum(STATES)-ix+20]
    assert view <= 58
    observed = []
    for low in range(256):
        # Изменяется только физический байт следующего заголовка в проекции банка 0.
        ram[:] = before
        ram[address] = low
        trial.registers[:] = cpu.registers
        candidate, actual_x, actual_view, branch = horizontal(x, side, opponent, view, low)
        trial.run(stop=0x433A)
        assert word(ram, ix+80) == low and pair(trial.registers, H) == candidate
        trial.run(stop=0x435E)
        assert (ram[ix+20], ram[0x4A57]) == (actual_x, actual_view)
        draw_x = (actual_x - step[5] if side else actual_x + step[5]) & 255
        actual_y = (y + step[3]) & 255
        draw_y = (actual_y + step[7]) & 255
        dest = (0x7700 + 92 * ((draw_y+11) & 255) + draw_x) & 65535
        trial.run(stop=0x4242 if ix == STATES[0] else 0x4249)
        assert ram[ix+21] == actual_y and ram[ix+27:ix+29] == bytes((draw_x, draw_y))
        assert word(ram, ix+3) == dest and ram[ix+29] == 0
        observed.append((candidate, actual_x, actual_view, draw_x, actual_y, draw_y, dest, branch))
        if low == 0:
            reference = bytes(ram), list(trial.registers)
    assert len({row[0] for row in observed}) == 256
    assert b''.join(m.memory) == before and cpu.registers[PC] == 0x4326
    return reference, dict(input_X=x, input_Y=y, side=side, opponent=opponent, view=view,
        cases=len(observed), distinct_X=len({row[1] for row in observed}),
        branch_counts=dict(Counter(row[-1] for row in observed)),
        result_sha256=sha256(json.dumps(observed).encode()).hexdigest(),
        single_bit_X=[observed[1 << bit][1] for bit in range(8)], original_result=observed[0])


def transition(snapshot, bar, ix, action, index, key):
    cpu, m, ports = new_cpu(snapshot)
    r = cpu.registers
    base = word(m, ix+13)
    assert base == (0xC000 if ix == STATES[0] else 0xD000)
    own = word(bar, 2 * action)
    assert index == bar[own] and bar[own+1] == 0
    at = own + 4 + 14 * index
    assert at == word(bar, 2 * (action+1))
    step = bar[at:at+14]
    interrupt(cpu, m, ports, ix, 0, key)
    reads = []
    comparison = reference = None
    for _ in range(10000):
        pc = r[PC]
        if pc == 0x403C:
            break
        if pair(r, IXh) == ix:
            if pc in (0x42E0, 0x4321, 0x4326, 0x4328):
                address = pair(r, H)
                assert m.memory[3] is m.banks[0]
                reads.append([pc, address, m[address]])
            if pc == 0x4326:
                assert bytes(m[base+at:base+at+14]) == step
                assert m[ix+6] == action and m[ix+15] == index and m[ix+24] == index
                assert m[ix+29] == 0
                if key in (1, 4):
                    reference, comparison = vary_low_byte(cpu, ix, base+at+1, step)
            if pc == (0x4242 if ix == STATES[0] else 0x4249) and reference:
                assert (b''.join(m.memory), list(r)) == reference
                reference = None
        cpu.run()
    else:
        raise AssertionError(('переход не закончен', ix, action, key))
    assert reference is None and len(ports.keys) == 1 and set(ports.keys) <= set(ports.reads)
    assert reads == [[0x42E0, base+own+1, bar[own+1]], [0x4321, base+at, step[0]],
                     [0x4326, base+at+1, 0], [0x4328, base+at+2, 0]]
    assert m[ix+16] == step[0] and word(m, ix+80) == 0 and m[ix+29] == 0
    assert (m[ix+23], word(m, ix+1), m[ix+17], m[ix+18]) == (step[9], word(step,10), 0, step[13])
    assert m[ix+21] == (47 if action == 33 else 12)
    assert r[SP] == 0x6000
    return dict(fighter=ix, action=action, index=index, extra=key, ports=sorted(ports.keys.items()),
                bar_reads=reads, adjacent_offset=at, step=step.hex(), candidate_checks=comparison,
                X=m[ix+20], Y=m[ix+21], DrawX=m[ix+27], DrawY=m[ix+28], FrameDest=word(m,ix+3))


def check():
    snapshot, boot = checkpoint()
    bar, _ = original()
    raw = (ARCHIVE / '46_ENGINE.C.sectors.bin').read_bytes()
    assert compare_source(raw) == (1325, 653)
    graph = json.loads((REPORTS / 'FighterStepIndexClosureInspection.json').read_bytes())
    assert graph['passed'] and graph['original_disk_sha256'] == boot['original_disk_sha256']
    assert sha256(bar).hexdigest() == graph['BAR_sha256']
    assert sha256(raw).hexdigest() == graph['archive_engine_sha256']
    allowed = {row['flags_offset'] for row in graph['original_rule_indices']['header_flag_aliases']
               if row['allowed_by_rule_graph']}
    cases = []
    for ix in STATES:
        for n, (primary, jump, count) in enumerate(((1, 3, 17), (5, 7, 13), (9, 8, 13))):
            cpu, m, ports = new_cpu(snapshot)
            assert m[ix+6] == 0
            # До последнего шага выполняется весь цикл, включая ISR, обоих бойцов и отрисовку.
            for i in range(count):
                interrupt(cpu, m, ports, ix, primary, 0)
                cpu.run(stop=0x4030)
                assert set(ports.keys) <= set(ports.reads)
                assert (m[ix+6], m[ix+15], m[ix+24]) == (jump, i, count)
                assert cpu.registers[SP] == 0x6000
            saved = dict(banks=tuple(map(bytes, m.banks)), roms=snapshot['roms'],
                         page=m.o7ffd, registers=tuple(cpu.registers))
            for extra in (1, 2, 4, 8):
                action = 28 + n + 3 * (extra >= 4)
                row = transition(saved, bar, ix, action, count-1, extra)
                cases.append(dict(jump=jump, primary=primary, frames=count, **row))
    assert len(cases) == 24 and {r['adjacent_offset']+1 for r in cases} == allowed
    assert len(allowed) == 6
    return dict(passed=True, original_disk_sha256=boot['original_disk_sha256'],
        archive_engine_sha256=graph['archive_engine_sha256'], BAR_sha256=graph['BAR_sha256'],
        initial_bank_sha256=boot['initial_engine_checkpoint']['bank_sha256'],
        source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        boot_producer_sha256=boot['source_script_sha256'],
        BASIC_ROM_sha256=boot['BASIC_ROM_sha256'], DOS_ROM_sha256=boot['DOS_ROM_sha256'],
        restored_catalogue_fixture_sha256=boot['restored_catalogue_fixture_sha256'],
        previous_report_rewritten=False, restored_catalogue_required=True,
        prepared_fighter_fields_or_stack_in_original_paths=False, interrupts_at_frame_start_only=True,
        original_paths=len(cases), final_PC=0x403C, final_SP=0x6000, final_raster_executed=False,
        diagnostic_changes_at_PC=0x4326,
        diagnostic_cases=sum(r['candidate_checks']['cases'] for r in cases if r['candidate_checks']),
        native_execution=False, assembly_executed=False, cases=cases)


if __name__ == '__main__':
    result = check()
    (REPORTS / 'FighterAirStepVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(result['original_paths'], result['diagnostic_cases'])
