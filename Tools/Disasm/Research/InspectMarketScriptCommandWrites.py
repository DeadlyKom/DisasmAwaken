"""Записи неарифметических команд LANG до возврата или станционного перехода.

Документация: ../../../Docs/ScriptLanguage.md#записи-остальных-команд-исходного-сценария
Вызывается из InspectMarketScriptSecondaryToken.py, сборка не используется.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectZ80 import decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


ROOT = Path(__file__).resolve().parents[3]


def inspect_other_commands(script, lang, disk, manifest):
    assert sha256(disk).hexdigest() == manifest['sha256']
    reports = ROOT / 'Tools/Disasm/Reports'
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    function_data = (reports / 'Functions.json').read_bytes()
    functions = json.loads(function_data)
    code = {group['name']: {row['address']: row for row in group['instructions']}
            for group in json.loads(flow_data) if group['name'] in ('Text', 'Station')}
    entries = {row['slot']: row for row in manifest['entries']}
    decoders = {}
    verified = set()
    sources = set()
    for region in code:
        memory = bytearray(65536)
        for pc, row in code[region].items():
            raw = bytes.fromhex(row['hex'])
            first = entries[row['slot']]['offset'] + row['offset']
            assert disk[first:first + len(raw)] == raw
            memory[pc:pc + len(raw)] = raw
        decoders[region] = decoder(memory)

    def verify(region, pc):
        row = code[region][pc]
        raw = bytes.fromhex(row['hex'])
        decoded = decoders[region].disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
        owners = [fn for fn in functions if fn['region'] == region and fn['slot'] == row['slot']
                  and fn['offset'] <= row['offset'] < fn['end_offset']]
        assert len(owners) == 1
        sources.add(owners[0]['path'])
        verified.add((region, pc))
        return row

    def operations(region, name):
        fn = next(fn for fn in functions if fn['region'] == region and fn['name'] == name)
        return [verify(region, pc)['operation'] for pc, row in code[region].items()
                if fn['offset'] <= row['offset'] < fn['end_offset']]

    # Подготовка интерпретатора пишет только сохранённый SP и байт режима завершения.
    assert operations('Text', 'RunMarketScript') == [
        'LD IX,#CA8F', 'LD (#C01C),SP', 'XOR A', 'LD (#C028),A']
    assert operations('Text', 'NextCommand') == [
        'LD SP,(#C01C)', 'LD A,(IX+#00)', 'OR A', 'RET Z', 'INC IX', 'CP #20', 'JR NZ,#C02D']
    assert operations('Text', 'SkipLine') == [
        'LD SP,#0000', 'LD A,(IX+#00)', 'INC IX', 'CP #0D', 'JR NZ,#C01E',
        'LD A,#00', 'OR A', 'JR Z,#C010', 'RET', 'CP #0D', 'JR Z,#C027',
        'LD HL,#C932', 'LD B,#0F', 'JP #C7DA']
    commands = []
    for index in range(15):
        address = 0xC935 + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        target = int.from_bytes(raw[1:], 'little')
        fn = next(fn for fn in functions if fn['region'] == 'Text' and fn['address'] == target)
        commands.append(dict(symbol=chr(raw[0]), address=address, handler=target, source=fn['path']))
    assert len({row['symbol'] for row in commands}) == 15
    assert {row['symbol'] for row in commands} == set('?:{}@+-=,TMm^#W')
    # Надмножество букв после знака учитывает также арифметику, ошибочные поля не добавляют обработчик.
    candidates = [dict(offset=match.start(), sign=chr(match[0][0]), symbol=match[1].decode())
                  for match in re.finditer(rb'[+-]([A-Za-z])', script)]
    unary = {}
    for index in range(7):
        address = 0xCA52 + 3 * index
        raw = lang[address - 0xC000:address - 0xC000 + 3]
        unary[chr(raw[0])] = int.from_bytes(raw[1:], 'little')
    assert set(unary) == set('tpvmeKR')
    selected_unary = {row['symbol'] for row in candidates} & set(unary)
    assert selected_unary == {'K'} and unary['K'] == 0xC199
    assert operations('Text', 'DispatchUnaryField') == [
        'LD A,(IX+#00)', 'INC IX', 'LD HL,#CA4F', 'LD B,#07', 'JP #C7DA']
    assert operations('Text', 'ApplyAddFieldOperation') == [
        'LD A,#01', 'LD L,A', "EX AF,AF'", 'LD A,L', "EX AF,AF'", 'CALL #C7B6', 'JP #C00C']
    assert operations('Text', 'ApplyRemoveFieldOperation') == ['XOR A', 'JR #C092']
    assert operations('Station', 'SumBank4Index') == [
        'LD A,#14', 'CALL #6396', 'LD BC,(#E146)', 'LD A,(#E148)', 'ADD A,C',
        'LD C,A', 'LD B,#00', 'LD A,#16', 'CALL #6396', 'RET']
    assert operations('Station', 'QueueTextRowForLang') == [
        'PUSH AF', 'LD A,#10', 'CALL #6396', 'POP AF', 'CALL #A85F',
        'LD A,#16', 'CALL #6396', 'RET']
    assert operations('Station', 'QueueTextRow') == [
        'PUSH AF', 'LD (#6E91),A', 'LD HL,#6E8A', 'CALL #CBA9', 'POP AF', 'RET']
    bank_driver = []
    pc = 0x6396
    while True:
        row = verify('Station', pc)
        bank_driver.append(row['operation'])
        pc += len(bytes.fromhex(row['hex']))
        if row['operation'] == 'RET':
            break
    assert bank_driver == ['PUSH BC', 'LD C,A', 'LD A,(#6306)', 'AND #F8', 'OR C', 'POP BC',
                           'PUSH BC', 'LD (#6306),A', 'LD BC,#7FFD', 'OUT (C),A', 'POP BC', 'RET']

    def walk(roots, boundaries, opaque, unary_target=None, fixed_station_page=False):
        pending = list(roots)
        seen, exits, calls = set(), set(), set()
        while pending:
            region, pc = pending.pop()
            if (region, pc) in seen:
                continue
            seen.add((region, pc))
            if (region, pc) in boundaries:
                exits.add((region, pc))
                continue
            row = verify(region, pc)
            op = row['operation']
            assert not op.startswith('RST ')
            if fixed_station_page:
                assert region == 'Station' and not op.startswith(('OUT', 'OTIR', 'OTDR'))
            if op.startswith('RET'):
                assert re.fullmatch(r'RET(?: (?:NZ|Z|NC|C|PO|PE|P|M))?', op)
                if op == 'RET':
                    continue
            if op.startswith('CALL '):
                match = re.fullmatch(r'CALL (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
                assert match
                target = int(match[2], 16)
                destination = ('Station' if target < 0xC000 else region, target)
                calls.add((region, pc, destination))
                if destination not in opaque:
                    if region == 'Text':
                        assert destination[0] == 'Text', ('Неописанный внешний вызов', destination)
                    pending.append(destination)
            elif op.startswith(('JP ', 'JR ', 'DJNZ ')):
                if (region, pc) == ('Text', 0xC7E2):
                    assert unary_target is not None
                    pending.append(('Text', unary_target))
                    continue
                match = re.fullmatch(r'(?:JP|JR|DJNZ) (?:(NZ|Z|NC|C|PO|PE|P|M),)?#([0-9A-F]{4})', op)
                assert match, (region, hex(pc), op)
                target = int(match[2], 16)
                pending.append(('Station' if target < 0xC000 else region, target))
                if match[1] is None and not op.startswith('DJNZ '):
                    continue
            pending.append((region, pc + len(bytes.fromhex(row['hex']))))
        return seen, exits, calls

    # Этот вызов исполняется целиком при странице 0 и не содержит команд смены страницы.
    callback, _, callback_calls = walk({('Station', 0xA85F)}, set(), set(), fixed_station_page=True)
    assert all(destination != ('Station', 0x6396) for region, pc, destination in callback_calls)
    roots = {('Text', row['handler']) for row in commands if row['symbol'] not in '?='}
    boundaries = {('Text', 0xC00C), ('Text', 0xC01B), ('Station', 0x7E5A)}
    summaries = {('Station', 0xA86B), ('Station', 0xAA1D)}
    active, exits, calls = walk(roots, boundaries, summaries, unary_target=unary['K'])
    assert ('Station', 0x7E5A) in exits
    stores = []
    preparation = {('Text', pc) for pc, row in code['Text'].items() if 0xC000 <= pc < 0xC00C}
    for region, pc in sorted((active - boundaries) | preparation):
        assert region == 'Text'
        row = verify(region, pc)
        op = row['operation']
        assert op.split(' ', 1)[0] not in ('LDI', 'LDIR', 'LDD', 'LDDR', 'INI', 'INIR', 'IND', 'INDR', 'RLD', 'RRD')
        assert not re.match(r'(?:INC|DEC|RLC|RRC|RL|RR|SLA|SRA|SLL|SRL|SET|RES) .*\(', op)
        assert not op.startswith('EX (SP)')
        assert not op.startswith(('OUT', 'OTIR', 'OTDR'))
        if op.startswith('LD ('):
            operand = absolute_operand(bytes.fromhex(row['hex']))
            assert operand is not None and operand[0] == 'write'
            _, address, width = operand
            touched = set(range(address, address + width))
            assert not touched & set(range(0xCA8F, 0xCF18))
            assert not touched & set(range(0xC935, 0xCA8F))
            stores.append(dict(PC=pc, address=address, width=width, operation=op))
    port_outputs, page_calls = [], []
    for region, pc in sorted(verified):
        op = code[region][pc]['operation']
        if op.split(' ', 1)[0] in ('OUT', 'OUTI', 'OUTD', 'OTIR', 'OTDR'):
            assert region == 'Station' and pc == 0x63A6 and op == 'OUT (C),A'
            port_outputs.append(dict(region=region, PC=pc, operation=op))
        if op in ('CALL #6396', 'CALL #639F', 'JP #6396', 'JP #639F'):
            previous = [row for row in code[region].values()
                        if row['address'] + len(bytes.fromhex(row['hex'])) == pc]
            assert len(previous) == 1
            match = re.fullmatch(r'LD A,#([0-9A-F]{2})', previous[0]['operation'])
            assert match and 0x10 <= int(match[1], 16) <= 0x1F
            page_calls.append(dict(region=region, PC=pc, target=int(op[-4:], 16), literal_A=int(match[1], 16)))
    return dict(producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                original_disk_sha256=manifest['sha256'],
                instruction_decoder_sha256=sha256((ROOT / 'Tools/Disasm/InspectZ80.py').read_bytes()).hexdigest(),
                memory_operand_decoder_sha256=sha256((ROOT / 'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
                method='physical_command_bindings_and_banked_nonexpression_write_classes',
                control_flow_sha256=sha256(flow_data).hexdigest(), functions_sha256=sha256(function_data).hexdigest(),
                commands=commands, expression_commands_separately_proved=['?', '='],
                unary_literal_candidates=candidates, selected_unary_symbols=sorted(selected_unary),
                active_nonexpression_positions=len(active - boundaries),
                message_callback_page0_positions=len(callback), message_callback_has_no_paging_IO=True,
                external_summaries=['QueueTextRowForLang_page0_then_restore6', 'SumBank4Index_page4_then_restore6'],
                fixed_banked_call_wrappers_verified=True, bank_driver_ops=bank_driver,
                port_output_sites=port_outputs, constant_paging_call_sites=page_calls,
                covered_command_paging_only_through_standard_driver=True,
                redecoded_instruction_positions=len(verified), non_CPU_stack_language_store_sites=stores,
                source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in sorted(sources)},
                W_handoff_boundary=dict(region='Station', PC=0x7E5A),
                active_language_writes_do_not_touch_script_tables_or_expression_buffers=True,
                page0_callback_writes_cannot_touch_physical_LANG_bank6=True,
                external_CPU_stack_in_common_RAM_below_C000_required=True,
                station_callback_drawlist_records_and_code_contracts_required=True,
                bank_shadow_consistent_and_7FFD_unlocked_required=True,
                original_opcode_table_and_captured_target_contracts_required=True,
                unchanged_literal_command_stream_and_original_entry_positions_required=True,
                IRQ_NMI_and_reentrancy_excluded=True,
                after_W_handoff_execution_excluded=True,
                all_external_writers_and_whole_game_immutability_proved=False,
                CPU_execution=False, assembly_executed=False, native_execution=False)
