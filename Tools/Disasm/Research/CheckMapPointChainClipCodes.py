"""Пять копирований кодов цепочки, 81 пара классов и контрпример невыровненного порядка.

Документация: ../../../Docs/MapPointChain.md#происхождение-кодов-перед-вызовом-отсекателя
"""
from hashlib import sha256
import json
from pathlib import Path
import re

from InspectMapPointOutcodeDomain import inspect as inspect_domain
from CheckRowHighlight import ROOT, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from InspectZ80 import decoder
from InspectRenderHeaderAbsoluteAccesses import absolute_operand


class Memory(bytearray):
    recording = False

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if (self.recording and isinstance(address, int) and address != self.cpu.registers[PC]
                and self.cpu.registers[PC] in (0xD4D2, 0xD4D4)):
            self.table_reads.append((self.cpu.registers[PC], address, value))
        return value


def check():
    domain = inspect_domain()
    domain_path = 'Tools/Disasm/Reports/MapPointOutcodeDomainInspection.json'
    domain_digest = sha256((ROOT / domain_path).read_bytes()).hexdigest()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    _, source, banks = make_context()
    assert bytes(source) == disk[entry['offset']:entry['offset'] + len(source)]
    flow_data = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    functions = json.loads((ROOT / 'Tools/Disasm/Reports/Functions.json').read_bytes())
    fn = next(row for row in functions if row['region'] == 'Map' and row['name'] == 'DrawMapPointChain')
    all_code = {row['address']: row for group in json.loads(flow_data) if group['name'] == 'Map'
                for row in group['instructions']}
    code = {pc: row for pc, row in all_code.items() if fn['offset'] <= row['offset'] < fn['end_offset']}
    memory = Memory(65536)
    memory[0x4000:0x8000] = bytes(banks[5])
    memory[0x8000:0xC000] = bytes(banks[2])
    memory[0xC000:0xC000 + len(source)] = source
    disassembler = decoder(list(memory))
    for pc, row in code.items():
        raw = bytes.fromhex(row['hex'])
        assert source[row['offset']:row['offset'] + len(raw)] == raw
        decoded = disassembler.disassemble(pc, pc + len(raw), 'h')
        assert len(decoded) == 1 and decoded[0].bytes == raw and decoded[0].operation == row['operation']
    callers = [pc for pc, row in all_code.items() if re.fullmatch(r'(?:CALL|JP) (?:(?:[A-Z]+),)?#D48B', row['operation'])]
    assert callers == [0xD2CE]
    copies = []
    expected_sources = {0xDE0F: {'LD A,(IX+#04)'}, 0xDE1F: {'LD A,(#DE0F)'},
                        0xDE33: {'LD A,(#DE1F)'}, 0xDE38: {'LD A,(#DE0F)'}}
    for pc, row in code.items():
        operand = absolute_operand(bytes.fromhex(row['hex']))
        if (operand and operand[0] == 'write'
                and set(range(operand[1], operand[1] + operand[2])) & set(expected_sources)):
            assert operand[1] in expected_sources
            assert operand[2] == 1 and row['operation'] == f'LD (#{operand[1]:04X}),A'
            previous = [candidate for candidate in code.values()
                        if candidate['address'] + len(bytes.fromhex(candidate['hex'])) == pc]
            assert len(previous) == 1 and previous[0]['operation'] in expected_sources[operand[1]]
            copies.append(dict(PC=pc, destination=operand[1], preceding_load=previous[0]['operation']))
    assert len(copies) == 5
    assert len([row for row in code.values() if row['operation'] == 'LD IXH,#F8']) == 1
    assert [code[pc]['operation'] for pc in sorted(code) if 0xD270 <= pc <= 0xD286] == [
        'AND A', 'LD A,(IX+#04)', 'LD (#DE0F),A', 'JR Z,#D2A3', 'AND A', 'JR Z,#D2A3',
        'OR B', 'LD B,A', 'CPL', 'AND #F0', 'JR NZ,#D2A3', 'LD A,B', 'AND #0F', 'JR NZ,#D2A8']
    cpu = Simulator(memory)
    memory.cpu = cpu
    initial = get_registers(dict(SP=0x7FFE, HL=0x993D, DE=0x9970, BC=0x36C9,
                                AF=0x5A5D, IX=0x2468, IY=0x5C3A,
                                **{'^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}), None, False)
    memory[0x7FFE:0x8000] = bytes.fromhex('FF 3F')
    cpu.registers[:] = initial
    cpu.registers[4] = cpu.registers[5] = 0
    cpu.run(start=0xC49B, stop=0x3FFF)
    assert memory[0xD44D] == memory[0xD468] == 255

    def prepare(points, order):
        payload = bytearray()
        for x, y in points:
            wx, wy = 0x4000 + x, 0x4000 + y
            payload.extend((wx >> 8, wy >> 8, wx & 255, wy & 255, 0xA7))
        memory[0x993D:0x996F] = payload + bytes(50 - len(payload))
        memory[0x9970:0x997B] = bytes([0x20 | len(points), *order]) + bytes(10 - len(order))
        memory[0x6300:0x6304] = bytes.fromhex('00 00 40 40')
        memory[0xF800:0xF900] = bytes([0xA7]) * 256
        memory[0x7FFE:0x8000] = bytes.fromhex('FF 3F')
        cpu.registers[:] = initial
        cpu.registers[PC] = 0xD1AC

    def until_call():
        for _ in range(10000):
            pc = cpu.registers[PC]
            if pc in (0xD2CE, 0x3FFF):
                return pc == 0xD2CE
            if pc in code:
                row = code[pc]
                raw = bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc + len(raw)]) == raw
            cpu.run()
        raise AssertionError('Цепочка не достигла вызова или внешнего возврата')

    classes = domain['per_point_CFG']['point_class_domain']
    encoded = {int(k): v for k, v in domain['class_to_encoded_byte'].items()}
    called, rejected, indices = [], [], set()
    for first in classes:
        for second in classes:
            points = [(-1 if code & 2 else 255 if code & 1 else 127,
                       -1 if code & 8 else 255 if code & 4 else 127) for code in (first, second)]
            prepare(points, [0, 5])
            reached = until_call()
            expected = not first & second and bool(first | second)
            assert reached == expected
            assert memory[0xF804] == encoded[first] and memory[0xF809] == encoded[second]
            if reached:
                assert (memory[0xDE33], memory[0xDE38]) == (encoded[first], encoded[second])
                left, right = (second, first) if first == 0 else (first, second)
                index = left * 16 + right
                indices.add(index)
                called.append(dict(first=first, second=second, index=index))
            else:
                rejected.append([first, second])
    assert len(called) == 48 and len(rejected) == 33 and len(indices) == 40 and 0x39 not in indices
    # Проверка существенности выравнивания, индексы 1 и 6 читают свежие координаты как коды.
    malformed_targets, first_reads = [], None
    for flags in range(256):
        prepare([(127, 127), (195, 127), (249, 127)], [1, 6, 0])
        memory[0xDE39] = flags
        assert until_call()
        assert [memory[0xF804 + 5 * k] for k in range(3)] == [0xF0] * 3
        assert (memory[0xDE33], memory[0xDE38]) == (0xC3, 0xF9)
        memory.table_reads, memory.recording = [], True
        for _ in range(100):
            if cpu.registers[PC] == 0xD4DC:
                break
            cpu.run()
        else:
            raise AssertionError('Граница непрямого перехода не достигнута')
        memory.recording = False
        assert memory.table_reads == [(0xD4D2, 0xDE39, flags), (0xD4D4, 0xDF39, 0)]
        assert cpu.registers[6:8] == [0, flags] and memory[0xDE39] == flags
        malformed_targets.append(flags)
        if first_reads is None:
            first_reads = memory.table_reads.copy()
    dependencies = ('Tools/Disasm/Research/InspectMapPointOutcodeDomain.py',
                    'Tools/Disasm/Research/CheckRowHighlight.py', 'Tools/Disasm/Research/CheckMusic.py',
                    'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py', 'Tools/Disasm/InspectZ80.py')
    report = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependencies_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest() for path in dependencies},
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_data).hexdigest(),
        source=fn['path'], source_sha256=sha256((ROOT / fn['path']).read_bytes()).hexdigest(),
        classifier_domain_proof=domain_path, classifier_domain_proof_sha256=domain_digest,
        original_caller_instructions_redecoded=len(code),
        registered_Map_direct_dispatch_callers=callers, byte_copy_links=copies,
        valid_class_pair_cases=81, dispatch_call_cases=called, non_call_pairs=rejected,
        dispatch_indices=sorted(indices), index_39_excluded_under_fresh_codes_and_valid_indices=True,
        valid_order_condition='offset=5*k, 0<=k<N, fresh generated code bytes retained',
        scope='byte-copy and class gates, CPU valid-pair profiles use N=2, no clipping handler execution',
        malformed_order_counterexample=dict(N=3, offsets=[1, 6, 0],
            source_points=[[127, 127], [195, 127], [249, 127]], generated_code_bytes=[0xF0] * 3,
            selected_coordinate_bytes_as_codes=[0xC3, 0xF9], computed_index=0x39,
            table_reads_at_flags_zero=first_reads, SeenFlags_cases=256,
            target_first=min(malformed_targets), target_last=max(malformed_targets),
            selected_bad_bytes_generated_as_coordinates=True,
            desired_bad_codes_not_injected_into_code_fields=True, invalid_JP_executed=False),
        original_game_reachability_of_malformed_order_proved=False,
        arbitrary_external_dispatch_entries_exhausted=False,
        conditions=['Исходные инструкции, обычный вход D1AC и исходный построитель кодов.',
                    'Каждый выбранный индекс равен 5*k при 0<=k<N, кодовые поля сохраняются между построением и копированием.',
                    'Договоры рабочих областей, стека, отсечения и рисования соблюдаются, внешние записи и IRQ исключены.'],
        CPU_IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MapPointChainClipCodesVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('81 пара классов, 48 вызовов, 40 индексов, невыровненный порядок достигает #39 до JP.')
    return report


if __name__ == '__main__':
    check()
