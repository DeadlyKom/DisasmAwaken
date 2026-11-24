"""Условное чтение слова PLAYER как двух фаз при прямом IX=PLAYER.

Документация: ../../../Docs/ActionPanelPhysicalData.md#слово-player-как-две-фазы-при-прямом-входе
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, PC, SP
from CheckIntro import ROOT
from InspectZ80 import decoder


def check_loop_origin(flat, action_code, source):
    profiles = []
    # Проверка исходного ограничителя и контроля, в котором ограничитель заменён пропускаемой записью.
    for damaged in (False, True):
        memory = Memory(flat)
        for index in range(25):
            memory[0xA100 + 64 * index:0xA102 + 64 * index] = bytes((0, 128))
        assert memory[0xA740:0xA742] == bytes((128, 128))
        if damaged:
            memory[0xA740] = 0
        memory[0xA78A] = 4
        memory[0xA78C] = 0
        memory[0xBFFE:0xC000] = bytes.fromhex('FF 3F')
        cpu = Simulator(memory, dict(PC=0xF729, SP=0xBFFE))
        memory.cpu = cpu
        memory.reads, memory.writes, memory.recording = [], [], True
        for _ in range(1000):
            if cpu.registers[PC] in (0xF6CD, 0x3FFF):
                break
            row = action_code[cpu.registers[PC]]
            raw = bytes.fromhex(row['hex'])
            assert source[row['offset']:row['offset'] + len(raw)] == raw
            assert bytes(memory[cpu.registers[PC]:cpu.registers[PC] + len(raw)]) == raw
            cpu.run()
        else:
            raise AssertionError('Не завершён проход к маркеру или обработчику')
        memory.recording = False
        assert cpu.registers[PC] == (0xF6CD if damaged else 0x3FFF)
        ix = 256 * cpu.registers[8] + cpu.registers[9]
        assert ix == (0xA780 if damaged else 0xA740)
        assert not memory.reads
        profiles.append(dict(marker_damaged=damaged, final_IX=ix, final_PC=cpu.registers[PC],
                             final_SP=cpu.registers[SP], PLAYER_StateCode_prepared=4))
    return profiles


class Memory(bytearray):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address, int) and address in (0xA78D, 0xA78E):
            self.reads.append(dict(PC=self.cpu.registers[PC], address=address, value=value))
        return value

    def __setitem__(self, address, value):
        if self.recording:
            assert isinstance(address, int)
            self.writes.append((address, value))
        super().__setitem__(address, value)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    flat = flat_action()
    assert bytes(flat[0xA780:0xA795]) == source[0x4780:0x4795]
    assert bytes(flat[0xA78D:0xA78F]) == bytes(2)
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    action_code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Action'
                   for row in group['instructions']}
    rows = {pc: row for pc, row in action_code.items() if 0xF6CD <= pc < 0xF6F0}
    # Проверка исходных табличных состояний и зарегистрированных прямых входов в общий хвост.
    assert bytes(flat[0xEF50:0xEF7C]) == source[0x8F50:0x8F7C]
    assert int.from_bytes(flat[0xEF58:0xEF5A], 'little') == 0xF6AB
    assert int.from_bytes(flat[0xEF74:0xEF76], 'little') == 0xF6BD
    direct = [(pc, row['operation']) for pc, row in action_code.items()
              if row['operation'].endswith('#F6CD') and row['operation'].startswith(('JP ', 'JR ', 'CALL '))]
    assert direct == [(0xF6BA, 'JP #F6CD'), (0xF6C0, 'JR Z,#F6CD')]
    assert action_code[0xF6CA]['operation'] == 'CALL #E86B'
    disassembler = decoder(list(flat))
    for pc, row in rows.items():
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset'] + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
    witnesses = []
    # Проверка всего байтового домена каждой половины слова, вторая половина сохраняется нулевой.
    for half in range(2):
        for value in range(256):
            memory = Memory(flat)
            memory[0xA78D + half] = value
            old_phase = memory[0xA787]
            p0, p1, p2 = memory[0xA78D:0xA790]
            expected = bytearray(memory)
            expected[0xA787] = (old_phase + 1) & 255
            expected[0xB045], expected[0xB04F], expected[0xB05C] = p0, (p1 + 128) & 255, p2
            cpu = Simulator(memory, dict(PC=0xF6CD, IX=0xA780, SP=0xBFFE))
            memory.cpu = cpu
            memory.reads, memory.writes, memory.recording = [], [], True
            for _ in range(20):
                if cpu.registers[PC] == 0x6D06:
                    break
                assert cpu.registers[PC] in rows
                cpu.run()
            else:
                raise AssertionError('Не достигнут исходный вычислитель')
            memory.recording = False
            assert memory == expected and cpu.registers[SP] == 0xBFFE
            assert [(r['address'], r['value']) for r in memory.reads] == [(0xA78D, p0), (0xA78E, p1)]
            assert memory.writes == [(0xA787, (old_phase + 1) & 255),
                                     (0xB045, p0), (0xB04F, (p1 + 128) & 255), (0xB05C, p2)]
            if value in (0, 127, 128, 255):
                witnesses.append(dict(half=half, input=value, reads=memory.reads,
                                      phase_operands=[p0, (p1 + 128) & 255, p2]))
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(), CPU_cases=512,
                  witnesses=witnesses, direct_IX_PLAYER_prepared=True,
                  exact_full_64K_and_all_writes_checked=True, original_word_not_overwritten=True,
                  entry=0xF6CD, stop_before_calculator=0x6D06,
                  normal_game_caller_with_IX_PLAYER_proved=False,
                  original_independent_PLAYER_word_purpose_proved=False,
                  full_calculator_executed=False,IRQ_executed=False,assembly_executed=False,native_execution=False)
    result['direct_registered_tail_entries'] = direct
    result['table_state_targets'] = {'04': 0xF6AB, '12': 0xF6BD}
    result['loop_origin_profiles'] = check_loop_origin(flat, action_code, source)
    (ROOT / 'Tools/Disasm/Reports/PlayerWordPhaseAliasVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, CPU_cases=512, reads=witnesses[0]['reads'])))
    return result


if __name__ == '__main__':
    check()
