"""Проверка поиска физических записей и записи бинарных операторов, без сборки."""

from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tools/Disasm/Research/vendor/skoolkit-10.1"))
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A, F, B, C, D, E, H, L, PC, SP, IXh, IXl, xD, xE, xH, xL


def check_windows(source):
    """Проверка действительных границ поиска и обработчиков от входов, которые задают счётчик."""
    from CheckRowHighlight import make_context
    from CheckScreenUpdate import PortTrace
    from skoolkit.pagingtracer import SliceableMemory
    from TokenTables import GROUPS, WINDOWS

    reports = ROOT / 'Tools/Disasm/Reports'
    symbols = json.loads((reports / 'Symbols.json').read_bytes())
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    station, _, pages = make_context()
    banks = [bytearray(b) for b in pages]
    for slot, data in ((4, station), (5, source)):
        item, = (row for row in manifest['entries'] if row['slot'] == slot)
        assert disk[item['offset']:item['offset']+len(data)] == data
    banks[6][:len(source)] = source
    mem = SliceableMemory(banks=banks, out7ffd=0x16)
    cpu = Simulator(mem)
    ports = PortTrace(cpu)
    cpu.set_tracer(ports)
    r = cpu.registers
    rows = []

    for (begin, end, group), (_, _, _, _, callers) in zip(GROUPS, WINDOWS, strict=True):
        keys = source[begin:end:3]
        suffix = 0x9EF <= begin < 0xA3D
        for caller in callers:
            command = caller == 'SkipLine'
            entry = symbols['Text.'+caller+('.DispatchCommand' if command else '.Entry')]
            matched = missed = cr = 0
            for code in range(256):
                # У команд символ уже в A, остальные входы берут его сами из текста по IX.
                mem[0x5D00], mem[0x5D01] = (46, code) if suffix else (code, 0)
                r[:] = get_registers({'PC': entry, 'SP': 0xBFFE, 'IX': 0x5D00, 'A': code,
                                      '^HL': 0x5D10, 'IY': 0x5C3A}, None, False)
                mem[0xBFFE], mem[0xBFFF] = 0xFF, 0x3F
                ports.writes.clear()
                for _ in range(80):
                    if r[PC] in (0xC7E3, 0xC027):
                        break
                    cpu.run()
                if command and code == 13:
                    assert r[PC] == 0xC027
                    cr += 1
                    continue
                assert r[PC] == 0xC7E3 and r[A] == code and mem.o7ffd == 0x16, (caller, code, r[PC])
                assert (r[H]*256+r[L], r[B]) == (0xC000+begin-3, len(keys))
                assert r[IXh]*256+r[IXl] == 0x5D00 + (0 if command else 2 if suffix else 1)
                if caller.startswith('ReadBank4'):
                    assert ports.writes == [(0x7FFD, 0x14), (0x7FFD, 0x16)]
                else:
                    assert not ports.writes
                # Учитываем первый найденный символ. В частности, вторую строчную y перекрывает PushTrue.
                idx = keys.find(bytes([code]))
                expected = 0xC01B
                if idx >= 0:
                    off = begin + 3*idx
                    handler = int.from_bytes(source[off+1:off+3], 'little')
                    expected = 0x3FFF if caller == 'EmitOperator' else handler
                visits = []
                for _ in range(190):
                    if r[PC] == expected:
                        break
                    if r[PC] == 0xC7E6:
                        visits.append(r[H]*256 + r[L] + 3)
                    cpu.run()
                assert r[PC] == expected and mem.o7ffd == 0x16, (caller, code, expected, r[PC])
                count = len(keys) if idx < 0 else idx+1
                assert visits == [0xC000+begin+3*j for j in range(count)]
                if idx < 0:
                    assert r[B] == 0
                    missed += 1
                else:
                    if caller == 'EmitOperator':
                        assert mem[0x5D10] + 256*mem[0x5D11] == handler
                    elif suffix:
                        assert r[SP] == 0xBFFC
                    matched += 1
            assert matched == len(set(keys)) and matched+missed+cr == 256
            rows.append(dict(group=group, caller=caller, entry=entry, begin=0xC000+begin,
                             size=len(keys), matches=matched, missing=missed, bypass_cr=cr))
    assert len(rows) == 19 and len(GROUPS) == 15
    return rows


def main():
    from TokenTables import GROUPS
    source = (ROOT / "Tools/Disasm/Extracted/Active/05_LANG.C.bin").read_bytes()
    memory = [0] * 65536
    memory[0xC000:0xC000 + len(source)] = source
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]
    simulator = Simulator(memory)

    def pair(high, low):
        return 256 * simulator.registers[high] + simulator.registers[low]

    def execute(config, stop=0x3FFF):
        simulator.registers[:] = get_registers({"SP": 0xBFFE, "IY": 0x5C3A, **config}, None, False)
        for _ in range(2000):
            if simulator.registers[PC] == stop:
                return
            simulator.run()
        raise ValueError("Поиск токена не достиг ожидаемого выхода")

    # Проверка входов с фактическим выбором диапазона, включая обе смены банка в SumBank4Index.
    windows = check_windows(source)
    # Проверка поиска первого совпадения по каждой исходной трёхбайтовой записи.
    records_checked = 0
    for begin, end, _ in GROUPS:
        symbols = list(source[begin:end:3])
        for symbol in symbols:
            index = symbols.index(symbol)
            execute({"PC": 0xC7E3, "HL": 0xC000 + begin - 3,
                     "BC": len(symbols) * 256 + 0x5A, "A": symbol})
            if (pair(H, L) != 0xC000 + begin + index * 3 or pair(D, E) != 3
                    or simulator.registers[B] != len(symbols) - index or simulator.registers[C] != 0x5A
                    or simulator.registers[A] != symbol or not simulator.registers[F] & 0x40
                    or simulator.registers[SP] != 0xC000):
                raise ValueError("Не совпало состояние найденной записи FScriptToken")
            records_checked += 1
    # Проверка нулевого счётчика на синтетической таблице из 256 разных символов.
    for index in range(256):
        memory[0x7000 + index * 3:0x7003 + index * 3] = [index, 0, 0]
    for symbol in range(256):
        execute({"PC": 0xC7E3, "HL": 0x6FFD, "BC": 0x005A, "A": symbol})
        if pair(H, L) != 0x7000 + symbol * 3 or simulator.registers[B] != (256 - symbol) & 255:
            raise ValueError("B=0 не соответствует 256 записям")
    # Проверка неуспешного поиска до хвостового входа SkipLine, без исполнения остального сценария.
    execute({"PC": 0xC7E3, "HL": 0xC95F, "BC": 11 * 256, "A": 0xFF}, stop=0xC01B)
    if simulator.registers[B] != 0:
        raise ValueError("Неуспешный поиск не исчерпал таблицу")
    # Проверка записи всех одиннадцати адресов операторов через альтернативный HL.
    for offset in range(0x962, 0x983, 3):
        symbol = source[offset]
        target = int.from_bytes(source[offset + 1:offset + 3], "little")
        memory[0x7000] = symbol
        execute({"PC": 0xC79C, "IX": 0x7000, "^HL": 0x9000, "^BC": 0x1357, "^AF": 0x2468})
        if (memory[0x9000] + 256 * memory[0x9001] != target
                or pair(xH, xL) != 0x9002 or pair(xD, xE) != target
                or pair(D, E) != target or pair(IXh, IXl) != 0x7001
                or simulator.registers[SP] != 0xC000):
            raise ValueError("EmitOperator не записал правильный указатель")
    report = {"method": "original_z80_bytes_without_assembly", "table_records_checked": records_checked,
              "caller_cases": len(windows)*256, "callers": windows, "ranges": len(GROUPS),
              "caller_matches": sum(row['matches'] for row in windows),
              "caller_misses": sum(row['missing'] for row in windows),
              "cr_bypass": sum(row['bypass_cr'] for row in windows),
              "zero_counter_cases": 256, "missing_symbol_tail_checked": True,
              "operators_emitted": 11, "source_sha256": hashlib.sha256(source).hexdigest(),
              "whole_script_verified": False, "passed": True, "assembly_executed": False}
    (ROOT / "Tools/Disasm/Reports/TokenDispatchVerification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
