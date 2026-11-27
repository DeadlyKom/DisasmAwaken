"""Цели косвенного перехода карты и условное исполнение конечной пары маркера.

Документация: ../../../Docs/MapMarkerSprites.md#цели-переходов-и-условное-исполнение-ресурса
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from CheckMusic import ROOT, Simulator, get_registers, PC, SP
from MarkerSpriteTables import RESOURCES


class Memory(list):
    watching = False
    current_pc = None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.watching and isinstance(address, int) and address in self.tails:
            self.reads.append(dict(PC=self.current_pc, address=address, value=value,
                kind='opcode' if self.current_pc == address else 'operand_or_data'))
        return value


def main():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    source = disk[entry['offset']:entry['offset'] + entry['length']]
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    code = {row['address']: row for group in json.loads(flow_raw) if group['name'] == 'Map'
            for row in group['instructions']}
    assert len(code) == 4636
    for row in code.values():
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset'] + len(raw)] == raw
    indirect = [(pc, row['operation']) for pc, row in code.items() if row['operation'].startswith('JP (')]
    assert indirect == [(0xD4DC, 'JP (HL)')]
    resource_addresses = set(range(0xCDC3, 0xD0C3))
    tails = {base + 16 * phase + offset for _, base in RESOURCES for phase in range(8) for offset in (14, 15)}
    assert len(tails) == 96 and tails <= resource_addresses
    assert all(source[address - 0xC000] == 0 for address in tails)
    direct = []
    branch = re.compile(r'(?:CALL|JP|JR|DJNZ) (?:(?:[A-Z]+),)?#([0-9A-F]{4})')
    for pc, row in code.items():
        match = branch.fullmatch(row['operation'])
        if match and int(match[1], 16) in resource_addresses:
            direct.append(dict(PC=pc, target=int(match[1], 16)))
    assert direct == []
    baseline = [0] * 65536
    baseline[0xC000:0xC000 + len(source)] = source
    baseline[0xBFFE:0xC000] = [0xFF, 0x3F]
    memory = Memory(baseline)
    memory.tails, memory.reads = tails, []
    cpu = Simulator(memory)
    seed = get_registers(dict(PC=0xD4D0, SP=0xBFFE, HL=0x1357, DE=0x2468,
                              BC=0x369C, AF=0x5A5D, IX=0xABCD, IY=0x5C3A), None, False)
    cases = []

    def run(index, high=None):
        memory[:] = baseline
        if high is not None:
            memory[0xDFAD] = high
        expected = memory.copy()
        target = memory[0xDE00 + index] + 256 * memory[0xDF00 + index]
        expected[0xBFF8:0xBFFE] = [0xDD, 0xD4] * 3
        cpu.registers[:] = seed
        cpu.registers[7] = index
        for _ in range(10):
            assert 0xD4D0 <= cpu.registers[PC] <= 0xD4DC
            cpu.run()
        assert cpu.registers[PC] == target and cpu.registers[SP] == 0xBFF8
        assert memory == expected
        return target

    # Проверка каждого табличного индекса, включая неподдерживаемые сочетания кодов.
    for index in range(256):
        target = run(index)
        cases.append(dict(index=index, target=target))
    assert not any(row['target'] in resource_addresses for row in cases)
    valid = (0, 1, 2, 4, 5, 6, 8, 9, 10)
    valid_targets = {cases[first * 16 + second]['target'] for first in valid for second in valid}
    assert all(0xD4DD <= target < 0xDB63 for target in valid_targets)
    # Полный байтовый домен старшего адреса из QuadrantCode при неподдерживаемом индексе AD.
    assert baseline[0xDEAD] == 0 and baseline[0xDFAD] == 15
    workspace_targets = [run(0xAD, high) for high in range(256)]
    workspace_resource_targets = [target for target in workspace_targets if target in resource_addresses]
    assert workspace_resource_targets == [0xCE00, 0xCF00, 0xD000]
    assert not set(workspace_targets) & tails
    # Полный исходный диспетчер получает индекс AD из несогласованного второго ClipCodes.
    memory[:] = baseline
    memory[0xDE33], memory[0xDE38], memory[0xDFAD] = 0x5A, 0x2D, 0xCE
    cpu.registers[:] = seed
    cpu.registers[PC] = 0xD48B
    dispatcher_steps = 0
    while cpu.registers[PC] != 0xD4DC:
        assert dispatcher_steps < 100 and cpu.registers[PC] in code
        cpu.run()
        dispatcher_steps += 1
    cpu.run()
    assert cpu.registers[PC] == 0xCE00 and cpu.registers[SP] == 0xBFF8
    memory.watching = True
    fetched = []
    for _ in range(10):
        memory.current_pc = cpu.registers[PC]
        fetched.append(dict(PC=memory.current_pc, opcode=list.__getitem__(memory, memory.current_pc)))
        cpu.run()
        if {row['address'] for row in memory.reads} >= {0xCE01, 0xCE02}:
            break
    else:
        raise AssertionError('Не прочитана конечная пара фазы')
    memory.watching = False
    assert all(row['value'] == 0 for row in memory.reads)
    assert [(row['PC'], row['address'], row['kind']) for row in memory.reads] == [
        (0xCE01, 0xCE01, 'opcode'), (0xCE02, 0xCE02, 'opcode')]
    tail_owner = next((name, (0xCE01 - base) // 16) for name, base in RESOURCES
                      if base <= 0xCE01 < base + 128)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], original_map_sha256=sha256(source).hexdigest(),
        control_flow_sha256=sha256(flow_raw).hexdigest(), original_Map_instruction_positions_checked=len(code),
        helper_sha256={name: sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckMusic.py', 'MarkerSpriteTables.py')},
        direct_Map_transfer_targets_in_resources=direct, indirect_Map_transfers=indirect,
        original_table_all_256_indices=cases, valid_outcodes=list(valid), valid_pair_count=81,
        original_256_targets_all_outside_resources=True,
        split_table_prefix_CPU_cases=512, prefix_all_64K_and_stack_frame_checked=True,
        AD_QuadrantCode_full_byte_targets_formula='QuadrantCode << 8, original low byte is zero',
        AD_QuadrantCode_resource_targets=workspace_resource_targets,
        AD_targets_never_point_directly_to_phase_tail=True,
        conditional_execution=dict(first_ClipCodes=0x5A, second_ClipCodes=0x2D,
            QuadrantCode=0xCE, dispatcher_entry=0xD48B, dispatcher_steps_before_JP=dispatcher_steps,
            target_after_actual_JP=0xCE00, SP_after_JP=0xBFF8,
            tail_resource=tail_owner[0], tail_phase=tail_owner[1],
            executed_resource_instructions=fetched, observed_tail_fetches=memory.reads),
        flat_Map_address_context=True, fixed_RAM_synthetic_except_return_frame=True,
        unsupported_codes_and_QuadrantCode_prepared=True, natural_game_provenance_not_proved=True,
        other_modules_modified_tables_generated_code_and_returns_not_exhausted=True,
        independent_tail_format_role_not_proved=True, IRQ_executed=False,
        assembly_executed=False, native_execution=False)
    (reports / 'MapMarkerControlTargetsVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, prefix_cases=512, tail_fetches=memory.reads)))


if __name__ == '__main__':
    main()
