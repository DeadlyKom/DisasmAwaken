"""StationExit до TR-DOS, музыкальный банк и действительное значение тени страницы.

Документация: ../../../Docs/StationExit.md#до-tr-dos-и-байты-интерфейса
"""
from collections import deque
from hashlib import sha256
from inspect import getsource
import json
from pathlib import Path
import re
from CheckIntro import ROOT
from InspectLanguageInterfaceBankDomain import bank, outputs_port
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from InspectInterfaceFlagAccessors import memory_store_kind


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = {g['name']: {r['address']: r for r in g['instructions']} for g in json.loads(flow_bytes)}
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    music = next(row for row in manifest['entries'] if row['name'] == 'MUZ1')
    assert music['parameter'] == 0xDB00
    checked = set()
    def verify(region, pc):
        row = flow[region][pc]
        raw = bytes.fromhex(row['hex'])
        off = entries[row['slot']]['offset']+row['offset']
        assert disk[off:off+len(raw)] == raw
        checked.add((region, pc))
        return row
    def sequence(region, start, operations):
        rows = []
        for operation in operations.split('|'):
            row = verify(region, start)
            assert row['operation'] == operation
            rows.append(row)
            start += len(bytes.fromhex(row['hex']))
        return rows, start
    loader, end = sequence('StationExit', 0x4200, 'LD A,#13|CALL #6396|CALL #DB00|LD A,#10|CALL #6396|'
        'LD A,#18|LD BC,#7FFD|OUT (C),A|LD HL,#5000|LD DE,#5001|LD BC,#02FF|LD (HL),L|'
        'LD IY,#5C3A|LD HL,#4248|LD DE,#5CDD|LD BC,#0009|LDIR|XOR A|LD (#5CF9),A|LD C,#0E|CALL #3D13')
    assert end == 0x4236 and len(loader) == 21
    assert all(r['slot'] == 4 and r['offset'] == 0x216C+r['address']-0x4200 for r in loader)
    selector, _ = sequence('Station', 0x6396, 'PUSH BC|LD C,A|LD A,(#6306)|AND #F8|OR C|POP BC|'
        'PUSH BC|LD (#6306),A|LD BC,#7FFD|OUT (C),A|POP BC|RET')
    key_offset = entries[4]['offset']+0x216C+0x48
    key = disk[key_offset:key_offset+9]
    action = entries[17]
    assert key == bytes.fromhex(action['raw_name_hex'])+action['extension'].encode('ascii') == b'ACTION  C'

    # Замыкание входа DB00, без предположения о назначении последующих тиков проигрывателя.
    pending = deque([0xDB00])
    visited = set()
    branch_targets = set()
    while pending:
        pc = pending.popleft()
        if pc in visited:
            continue
        assert pc in flow['Music']
        visited.add(pc)
        row = verify('Music', pc)
        assert row['slot'] == music['slot'] and row['address'] == 0xDB00+row['offset']
        op = row['operation']
        next_pc = pc+len(bytes.fromhex(row['hex']))
        branch = re.fullmatch(r'(CALL|JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
        if branch:
            assert branch[1] != 'CALL'
            target = int(branch[3], 16)
            branch_targets.add(target)
            pending.append(target)
            if branch[1] == 'DJNZ' or branch[2]:
                pending.append(next_pc)
        elif op == 'RET':
            assert pc == 0xDB8B
        else:
            assert not op.startswith(('CALL ', 'JP ', 'JR ', 'RET', 'RST ', 'DJNZ '))
            pending.append(next_pc)
    assert len(visited) == 65
    assert branch_targets == {0xDB0A, 0xDB30, 0xDB7F}
    sequence('Music', 0xDB00, 'LD HL,#E700|JR #DB0A')
    sequence('Music', 0xDB2D, 'LD HL,#DBA0|EX DE,HL|POP HL|ADD HL,BC|EX DE,HL|LD (HL),E|INC L|LD (HL),D|INC L|JR NZ,#DB30')
    sequence('Music', 0xDB7C, 'LD DE,#0E00|DEC D|LD BC,#FFFD|OUT (C),D|LD B,#BF|OUT (C),E|JR NZ,#DB7F|RET')
    sequence('Music', 0xDB0A, 'DI|LD (#DB4D),SP')
    sequence('Music', 0xDB4C, 'LD SP,#0000')
    music_absolute_writes = []
    indirect = set()
    critical_ports = set(range(0xDB7C, 0xDB8C))
    closure_code_bytes = {pc+offset for pc in visited for offset in range(len(bytes.fromhex(flow['Music'][pc]['hex'])))}
    for pc in sorted(visited):
        row = flow['Music'][pc]
        raw = bytes.fromhex(row['hex'])
        kind = memory_store_kind(raw)
        assert kind in (None, 'absolute_data', 'indirect_data')
        if kind == 'absolute_data':
            mode, address, width = absolute_operand(raw)
            assert mode == 'write' and all(bank(a, 3) == 3 for a in range(address, address+width))
            assert not set(range(address, address+width)) & critical_ports
            assert set(range(address, address+width)) & closure_code_bytes <= {0xDB4D, 0xDB4E}
            music_absolute_writes.append(dict(PC=pc, address=address, width=width))
        elif kind == 'indirect_data':
            indirect.add(pc)
    assert indirect == {0xDB34, 0xDB36}
    table_writes = [0xDBA0+2*index+offset for index in range(48) for offset in (0, 1)]
    assert table_writes == list(range(0xDBA0, 0xDC00))
    assert not set(table_writes) & critical_ports
    assert not set(table_writes) & closure_code_bytes
    assert [pc for pc in sorted(visited) if outputs_port(bytes.fromhex(flow['Music'][pc]['hex']))] == [0xDB83, 0xDB87]
    # Используемая 128K-схема декодирует paging при A15=0 и A1=0, AY-порты в это множество не входят.
    assert 0x7FFD & 0x8002 == 0
    ay_ports = [0xFFFD, 0xBFFD]
    assert all(port & 0x8002 != 0 for port in ay_ports)
    paging_source = ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/pagingtracer.py'
    assert 'port & 0x8002 == 0' in paging_source.read_text(encoding='utf-8')

    # Тень после W может быть устаревшей, для выбора младшего банка не требуется равенство прежнему порту.
    pages = []
    for initial in range(256):
        if initial & 0x20:
            continue
        during_music = (initial & 0xF8) | 0x13
        after_music = (during_music & 0xF8) | 0x10
        assert during_music & 7 == 3 and after_music & 7 == 0
        assert after_music == (initial & 0xF8) | 0x10
        pages.append(dict(initial_shadow=initial, music_page=during_music,
            shadow_before_DOS=after_music, hardware_page_before_DOS=0x18))
    assert len(pages) == 128
    examples = [next(row for row in pages if row['initial_shadow'] == value) for value in (0x16, 0x1E)]
    assert [row['shadow_before_DOS'] for row in examples] == [0x10, 0x18]
    # После выбора банка 0 собственные записи ограничены фиксированной RAM.
    assert flow['StationExit'][0x421D]['operation'] == 'LD (HL),L'
    assert flow['StationExit'][0x422B]['operation'] == 'LDIR'
    assert flow['StationExit'][0x422E]['operation'] == 'LD (#5CF9),A'
    own_destinations = {0x5000, 0x5CF9} | set(range(0x5CDD, 0x5CE6))
    own_store_kinds = {r['address']: memory_store_kind(bytes.fromhex(r['hex'])) for r in loader
                       if memory_store_kind(bytes.fromhex(r['hex'])) is not None}
    assert own_store_kinds == {0x4202:'implicit_stack', 0x4205:'implicit_stack', 0x420A:'implicit_stack',
        0x421D:'indirect_data', 0x422B:'block_data', 0x422E:'absolute_data', 0x4233:'implicit_stack'}
    assert all(bank(address, 0) == 5 for address in own_destinations)
    assert not any(0x5001 <= address < 0x5300 for address in own_destinations)
    music_banks = {bank(address, 3) for address in range(65536)}
    assert music_banks == {None, 2, 3, 5}
    return dict(passed=True, original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(), source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        bank_function_source_sha256=sha256(getsource(bank).encode()).hexdigest(),
        port_output_function_source_sha256=sha256(getsource(outputs_port).encode()).hexdigest(),
        paging_decoder_source_sha256=sha256(paging_source.read_bytes()).hexdigest(),
        original_instruction_positions_checked=len(checked), loader_prefix_instructions=len(loader),
        predecessor_report='Tools/Disasm/Reports/LanguageInterfaceBankDomainInspection.json',
        fixed_selector_instructions=len(selector), music_initialize_instructions=len(visited),
        music_absolute_writes=music_absolute_writes, music_indirect_write_range_end_exclusive=[0xDBA0, 0xDC00],
        music_AY_ports=ay_ports, music_paging_OUT_instructions=0, music_selected_bank=3,
        music_page_shadow_written=False, music_control_targets=sorted(branch_targets),
        music_temporary_SP_in_module_allowed=True, music_SP_restore_operand=[0xDB4D, 0xDB4E],
        shadow_profiles=pages, shadow_examples=examples,
        shadow_formula_before_DOS='(entry CurrentPage AND F8) OR 10', hardware_page_before_DOS=0x18,
        own_write_addresses_after_bank0=sorted(own_destinations), ACTION_key_bytes=key.hex(),
        fixed_selector_shadow_address=0x6306, interface_bank0_data_access_before_DOS=False,
        pending_handoff=dict(PC=0x3D13, function=0x0E, A=0, BC=0x000E, HL=0x4251, DE=0x5CE6,
            IY=0x5C3A, return_address=0x4236, selected_page=0x18,
            DOS_instruction_executed=False, requires_separate_ROM_disk_analysis=True),
        assumptions=['original loader, fixed selector and music opcodes/control flow, MUZ1 with module E700 loaded in bank 3',
            'hardware paging unlocked and bit 5 of entry shadow clear, stale shadow after W explicitly allowed',
            'caller and selector frames in fixed RAM outside code, context, shadow and all listed data writes',
            'valid music module reads and saved SP restore, music cannot modify its AY-port setup instructions',
            'no IRQ NMI or external code/data/paging changes during this prefix'],
        AfterLoad_post_DOS_bootstrap_or_global_Flags_invariant_proved=False,
        CPU_executed=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/StationExitInterfaceBankDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], instructions=result['original_instruction_positions_checked'],
        shadow_profiles=len(result['shadow_profiles']), pending_DOS_handoff=0x3D13)))
