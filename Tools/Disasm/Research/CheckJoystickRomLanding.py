"""Ветви JP (HL) по #66D2 с переходом на #3D67 и #3DD8 после загрузки станции.

Документация: ../../../Docs/PointerInputs.md#полный-байт-джойстика
"""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicReadPorts
from CheckBootBankFileReads import check_intro_transition, DISK, ENTRIES
from CheckMusic import ROOT, Simulator, PC, SP, IFF
from skoolkit.simutils import B, C, D, E, H, L, IM, T


BASE = ROOT / 'Tools/Disasm'
REPORTS = BASE / 'Reports'


def word(m, a):
    return m[a] + 256*m[a+1]


class Input(BasicReadPorts):
    """Подменяется только одна выборка джойстика в ISR. Следующая снова нейтральная."""

    def read_port(self, r, port, offset=0):
        if r[PC] == 0x663C:
            assert port == 0x001F
            self.samples.append(0 if self.samples else self.sample)
            return self.samples[-1]
        value = super().read_port(r, port, offset)
        if r[PC] == 0x3EF3 or r[PC] == 0x3EFE:
            assert port & 255 == 0x7F
            self.address.append(value)
        return value


def trial(cpu, ports, basic, dos, sample, target, allow_nested=True):
    # Регистры, страницы, состояние контроллера и время принадлежат одному моменту до IN.
    m = deepcopy(cpu.memory)
    sim = Simulator(m, config={'fast_ldir': False, 'fast_djnz': True})
    r = m.registers = sim.registers
    r[:] = cpu.registers
    assert (sim.frame_duration, sim.int_active) == (cpu.frame_duration, cpu.int_active) == (69888, 32)
    inputs = Input(m)
    for key, value in vars(ports).items():
        if key != 'memory':
            setattr(inputs, key, deepcopy(value))
    inputs.sample, inputs.samples, inputs.address = sample, [], []
    sim.set_tracer(inputs)
    elapsed = r[T]
    dos_active = False
    switches, overwrites = [], []
    counts = Counter()
    move = nested = None
    for step in range(45000):
        pc = r[PC]
        # Выбор ПЗУ по выборке команды. На входах в окно #3Dxx должна быть выбрана ROM 1.
        if dos_active and pc >= 0x4000:
            m.memory[0] = basic
            dos_active = False
            switches.append(pc)
        elif not dos_active and 0x3D00 <= pc < 0x3E00:
            assert m.o7ffd == 0x10 and bytes(m[:16384]) == basic
            m.memory[0] = dos
            dos_active = True
            switches.append(pc)
        if pc == 0x9B0F and nested is None or pc == 0 and nested is not None:
            break
        counts[pc] += 1
        if pc == 0x66D2 and nested is None:
            assert (r[H]*256+r[L], r[SP], word(m, r[SP]), r[IFF]) == (target, 0x9C29, 0x66D3, 0)
            assert r[B:C+1] == [0, 0] and r[D:E+1] == [191, 2]
        if pc == 0x1661 and not move:
            assert not dos_active and target == 0x3D67
            assert r[B:L+1] == [1, 1, 0x5E, 0x25, 0x5D, 0xB5]
            move = bytes(m[0x5CB5:0x5DB6])
        if pc == 0x1663:
            assert move and bytes(m[0x5D25:0x5E26]) == move
        if pc == 0x3E0F:
            assert dos_active and word(m, 0x5CF6) == m[0x5CFA] == 0
            assert r[H:L+1] == [0x5C, 0xFA]
        if pc == 0x9BC4:
            assert nested and word(m, 0x9C0D) == 0x9C29 and r[D:E+1] == [0, 0]
        before = word(m, 0x9C27) if nested else None
        sim.run()
        if nested and word(m, 0x9C27) != before:
            assert m[pc] == 0xE5 and r[SP] == 0x9C27
            assert word(m, 0x9C27) == 256*r[H]+r[L]
            overwrites.append([pc, before, word(m, 0x9C27)])
        # То же окно, что в Simulator.run(interrupts=True), с контролем задержки EI.
        if allow_nested and r[IFF] and r[T] % sim.frame_duration < sim.int_active:
            saved = r[PC]
            if sim.accept_interrupt(r, m, pc):
                assert not nested and dos_active and r[IM] == 2
                assert (pc, saved, r[PC], r[SP], word(m, r[SP])) == (0x3E02, 0x3E01, 0x8181, 0x9C27, saved)
                nested = dict(previous=pc, saved=saved, vector=r[PC], stack=r[SP])
    else:
        raise AssertionError(('граница не достигнута', hex(sample), hex(r[PC])))
    commands = inputs.commands[len(ports.commands):]
    assert inputs.attempts == ports.attempts and m.o7ffd == 0x10 and not dos_active
    assert counts[target] == counts[0x3D2F] == 1 and not counts[0x3D13]
    if target == 0x3D67:
        assert switches == [target, 0x5BFF, 0x3D2F, 0x66D3]
        assert counts[0x1655] == counts[0x1663] == counts[0x2F90] == 1 and counts[0x1661] == 257
        assert commands == [0xD0] and not nested and not inputs.address and not r[IFF]
        assert word(m, 0x5CFA) == word(m, 0x5CC8) == 0xFFFF and m[0x5CC2] == m[0x5BFF] == 0xC9
    else:
        assert counts[0x3E0F] == counts[0x3DFA] == counts[0x3EC9] == 1 and not counts[0x3DDF]
        assert switches == [target, 0x5CC2, 0x3D2F, 0x8181 if allow_nested else 0x66D3]
        assert commands == [0x18, 0xC0] and inputs.address == [22, 0, 1, 1, 0, 0]
        assert counts[0x3EFB] == 6 and r[IFF] and bool(nested) == allow_nested
        if nested:
            assert overwrites == [[0x65B0, 0x3E01, 0x6585], [0x63F1, 0x6585, 0]]
            assert counts[0x9AEA] == counts[0x9BC4] == counts[0x9C10] == 1
            assert (word(m, 0x9C11), r[PC], r[SP], inputs.samples) == (0, 0, 0x9C29, [sample, 0])
        else:
            assert counts[0x3E01] == 80*255 and counts[0x3E07] == 1
    if not nested:
        assert counts[0x66D3] == counts[0x66D7] == 1 and inputs.samples == [sample]
        assert (r[PC], r[SP], word(m, 0x6307), r[B], r[C]) == (0x9B0F, 0x9C2D, 0, 0, 0)
    return dict(samples=inputs.samples, target=target, nested_enabled=allow_nested, nested=nested,
                rom_changes=switches, instructions=step, ticks=r[T]-elapsed, final_PC=r[PC], final_SP=r[SP],
                final_IFF=r[IFF], overwrites=overwrites, commands=commands, read_address=inputs.address,
                LDDR_count=counts[0x1661], delay_inner_steps=counts[0x3E01], new_sector_attempts=0)


def inspect():
    source = REPORTS / 'JoystickPortDispatchVerification.json'
    dispatch = json.loads(source.read_bytes())
    assert dispatch['passed'] and dispatch['disk_sha256'] == sha256(DISK).hexdigest()
    assert dispatch['station_sha256'] == ENTRIES[4]['payload_sha256']
    assert dispatch['source_sha256'] == sha256(Path(__file__).with_name('CheckJoystickPortDispatch.py').read_bytes()).hexdigest()
    basic = (BASE/'Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (BASE/'Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    assert sha256(basic).hexdigest() == '8d93c3342321e9d1e51d60afcd7d15f6a7afd978c231b43435a7c0757c60b9a3'
    assert sha256(dos).hexdigest() == 'e21d37271d087eab5ef8f88d8f3a58c8c19da1fa857b9790eaa974b231db9e13'
    rows = []

    def station(cpu, ports, basic_rom, dos_rom, set_rom, *, mark_context):
        assert not mark_context
        cpu.run(0x9A81, 0x663C, interrupts=True)
        r, m = cpu.registers, cpu.memory
        assert (r[SP], r[IM], r[IFF], m.o7ffd, word(m, r[SP])) == (0x9C2B, 2, 0, 0x10, 0x9B0F)
        assert m[0x99B0] == 0x80 and m[0x6639] == 0 and word(m, 0x6307) == 0
        assert m[0x66D2] == 0xE9 and bytes(m[:16384]) == basic_rom
        for value, (addr, target) in dispatch['entry_page_3D'].items():
            sample = int(value)
            assert addr == (0x66F7 if sample < 0xC0 else 0x6777)
            assert word(m, addr) == target == (0x3D67 if sample < 0xC0 else 0x3DD8)
            rows.append(trial(cpu, ports, basic_rom, dos_rom, sample, target))
            if target == 0x3DD8:
                rows.append(trial(cpu, ports, basic_rom, dos_rom, sample, target, False))

    path = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=station)
    assert path['completed_station_frames'] == 7 and not path['trdos_calls_substituted']
    assert sorted(row['samples'][0] for row in rows if row['nested_enabled']) == list(range(0x84, 0x100, 16))
    assert len(rows) == 12
    return dict(passed=True, disk_sha256=dispatch['disk_sha256'], source_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                dispatch_sha256=sha256(source.read_bytes()).hexdigest(), basic_rom_sha256=sha256(basic).hexdigest(),
                dos_rom_sha256=sha256(dos).hexdigest(), completed_frames=7, modelled_FDC_and_paging=True,
                model_frame_ticks=69888, int_active_ticks=32, independent_samples=8, nested_suppressed_controls=4,
                port_values_supplied=True, original_disk_unchanged=True, native_execution=False, assembly_executed=False,
                rows=rows)


if __name__ == '__main__':
    result = inspect()
    (REPORTS/'JoystickRomLandingVerification.json').write_text(json.dumps(result, indent=2)+'\n', encoding='utf8')
    print('8 выборок с разрешённым IM2, 4 контроля без вложенного IM2, новых секторных чтений нет')
