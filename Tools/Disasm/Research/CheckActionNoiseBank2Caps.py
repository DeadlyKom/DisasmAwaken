"""Достижимость BIT 3,(IY+#30) в банке 2 для буквы A на втором шумовом кадре.

Документация: ../../../Docs/ActionNoiseExit.md#проверка-регистра-буквы-в-банке-2
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckActionNoiseIrqAddressDomain as domains
from CheckActionNoiseExit import COPY_SEED, NoiseIrqMemory, run_to
from CheckActionNoiseLetterCase import LetterA, boot_noise, run_seeded_frame
from CheckMusic import ROOT, PC
from skoolkit.simutils import B, E


BASE = ROOT/'Tools/Disasm'


class WatchBank(NoiseIrqMemory):
    watched = None

    def observe_tail(self, mode, address, value):
        if self.watched and isinstance(address, int) and address in self.watched and self.registers[PC] < 0x4000:
            self.events.append((mode, self.registers[PC], address, value))


def profile(path, extended):
    rom = Path(path).read_bytes()
    irq = domains.check_rom(path, domains.flat_action(), extended=extended)
    words = [int.from_bytes(rom[0x10FE+s:0x1100+s], 'little') for s in range(256)]
    assert rom[0x2FC:0x306] == bytes.fromhex('FD4E07 FD5601 E5 CD3303')
    assert rom[0x333:0x33C] == bytes.fromhex('7B FE3A 382F 0D FA4F03')
    assert rom[0x34F:0x35E] == bytes.fromhex('212902 CB40 28F4 CB5A 280A FDCB305E')
    assert rom[0x30B:0x30F] == bytes.fromhex('FDCB01EE')
    candidates = [(s, v) for s, v in enumerate(words) if 0x8000 <= v+48 < 0xC000]
    assert len(candidates) == 20 and len(set(v for s,v in candidates)) == 19
    cpu = boot_noise(rom, memory_type=WatchBank)
    m, r = cpu.memory, cpu.registers
    initial = r.copy()
    banks = [b.copy() for b in m.banks]
    rows = []
    for seed, iy in candidates:
        flag, mode, target = iy+1, iy+7, iy+48
        # первый кадр задаёт IY через последнее слово выводимого растра
        m.watched = None
        for bank, saved in zip(m.banks, banks):
            bank[:] = saved
        m.out7ffd(16)
        r[:] = initial
        ports = LetterA(cpu, 2)
        cpu.set_tracer(ports)
        run_seeded_frame(cpu, words, seed, 0x5C3A)
        run_to(cpu, COPY_SEED)
        assert ports.reads == [255] and m.o7ffd == 16
        # при любом IY из растра для байта флагов возможен только SET 5, а режим лишь читается
        for address, sites in [(flag, [0x2FF, 0x30B]+([0x3870] if extended else [])),
                               (mode, [0x2FC]), (target, [0x35A])]:
            domain = domains.target_accesses(irq, address)
            assert sorted(domain['indexed_pcs']) == sites
            assert not domain['absolute_pcs'] and not domain['other_indirect_pcs'] and not domain['stack_access_possible']
        next_r = r.copy()
        next_ram = m.banks[2].copy()
        assert 0x8000 <= flag < mode < target and (flag < 0x8C00) == (target < 0x8C00)
        raster = target < 0x8C00
        # после COPY_SEED второй кадр до DI изменяет растр, системную RAM и стек
        copies = {n:m.banks[n].copy() for n in (0,5)}
        def trial(s, control=False):
            m.watched = None
            r[:] = next_r
            m.banks[2][:] = next_ram
            for n, saved in copies.items():
                m.banks[n][:] = saved
            # до выхода из второго IRQ опрос #00FE не производится, A нажата в строке #FDFE
            tracer = LetterA(cpu, 1)
            tracer.ay = ports.ay.copy()
            tracer.outfffd = ports.outfffd
            cpu.set_tracer(tracer)
            if control:
                assert not raster
                m[mode], m[flag] = 0, m[flag] | 8
            def initial_byte(a):
                return rom[0x500+s+a-0x8000] if raster else m[a]
            d, c, value = map(initial_byte, (flag,mode,target))
            expect = bool(((c-1) & 128) and (d & 8))
            m.watched = {flag,mode,target}
            m.events = []
            registers = []
            def trace(pc):
                if pc == 0x2FC:
                    registers.append((r[B], r[E]))
            run_seeded_frame(cpu, words, s, iy, observe_irq=trace)
            m.watched = None
            assert registers == [(255,65)] and not tracer.reads
            events = [('read',0x3870,flag,d)] if extended else []
            events += [('read',0x2FC,mode,c), ('read',0x2FF,flag,d)]
            if expect:
                events.append(('read',0x35A,target,value))
            events += [('read',0x30B,flag,d), ('write',0x30B,flag,d | 32)]
            assert m.events == events, (seed,s,m.events,events)
            assert m[mode] == c and m[flag] == d | 32
            return expect
        # переходы по R подготовлены раздельно, сохраняется старший разряд первого номера
        begin = seed & 128
        hits = [s for s in range(begin, begin+128) if trial(s)]
        if not raster:
            assert not hits and trial(begin, True)
        rows.append(dict(seed=seed, IY=iy, target=target, raster_replaced=raster,
                         flag_before_copy=next_ram[flag-0x8000], mode_before_copy=next_ram[mode-0x8000],
                         reads=len(hits), sample_hits=hits[:3], control_outside_raster=not raster))
    return dict(rom=Path(path).name, rom_sha256=irq['sha256'], rows=rows, cases=len(rows)*128,
                reads=sum(row['reads'] for row in rows), controls=sum(not row['raster_replaced'] for row in rows))


def inspect():
    disk = (BASE/'Disk/original.trd').read_bytes()
    digest = sha256(disk).hexdigest()
    assert digest == json.loads((BASE/'Disk/Manifest.json').read_bytes())['sha256']
    profiles = [profile(path,extended) for path,extended in [(domains.ROM48,False),(domains.ROM128[1],True)]]
    assert profiles[0]['rows'] == profiles[1]['rows']
    return dict(passed=True, original_disk_sha256=digest, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                profiles=profiles, input_key='A', first_and_second_refresh_values_prepared=True,
                original_high_bit_preserved_between_frames=True, consecutive_R_sequence_proved=False,
                ordinary_game_reachability_proved=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (BASE/'Reports/ActionNoiseBank2CapsVerification.json').write_text(
        json.dumps(result,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print([(r['rom'],r['cases'],r['reads'],r['controls']) for r in result['profiles']])
