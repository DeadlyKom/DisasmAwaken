"""Назначение байтов EYE/STP в двух наблюдённых итерациях проекции ACTION.

Документация: ../../../Docs/ActionInputContextData.md#передача-eye-и-stp-в-матричный-вычислитель
"""
import json
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from CheckActionParameterActivation import flat_action
from CheckSpawnCounterEyeContinuation import inspect as trace_frame
from CheckStationFlightCycle import DISK, ROOT, payload


def inspect(reports):
    # Повторный прогон не перезаписывает два отчёта, на которые ссылаются прежние проверки.
    parent_path = reports / 'SpawnGateOpcodeVerification.json'
    trace_path = reports / 'SpawnCounterEyeFrameContinuationVerification.json'
    read_bytes = Path.read_bytes
    captured = {}

    def capture(path, value, encoding=None, **_):
        assert path in (parent_path, trace_path) and encoding == 'utf-8'
        captured[path] = value.encode(encoding)
        return len(value)

    def read(path):
        return captured[path] if path in captured else read_bytes(path)

    with patch.object(Path, 'write_text', capture), patch.object(Path, 'read_bytes', read):
        with redirect_stdout(StringIO()):
            trace = trace_frame(until_frame_return=True)
    trace_bytes = captured[trace_path]
    disk_hash = sha256(DISK).hexdigest()
    assert trace['passed'] and trace['full_frame_return_proved'] and trace['CPU_execution']
    assert trace['original_disk_sha256'] == disk_hash
    for name, digest in (('ControlFlow.json', 'control_flow_sha256'),
                         ('ModifiedCode.json', 'modified_code_sha256'),
                         (trace['parent_report'], 'parent_report_sha256')):
        assert sha256(read(reports / name)).hexdigest() == trace[digest]

    action = bytes(flat_action())
    code = payload(17)
    instructions = (
        (0x6A40, 'FD 66 07 FD 6E 06'),
        (0x6A57, 'FD 66 0B FD 6E 0A'),
        (0x6B3C, 'CD 29 6A 30 2A D5 FD E5 C5 CD FF 6B CD 7E 6C'),
        (0x6BFF, 'FD E5 E1 11 1E 9B ED A0 ED A0 ED A0 23 ED A0 ED A0 ED A0 23 ED A0 ED A0 ED A0'),
        (0x6C19, '2A 1F 9B 22 48 AF 2A 22 9B 22 56 AF 2A 25 9B 22 69 AF'),
        (0x6C2B, 'ED 73 41 6C AF 32 1E 9B 32 21 9B 32 24 9B FD 21 40 6C C3 43 AF'),
    )
    for address, hex_code in instructions:
        expected = bytes.fromhex(hex_code)
        offset = 0x23D + address - 0x6000
        assert action[address:address + len(expected)] == code[offset:offset + len(expected)] == expected

    reads = trace['continuation']['EYE_reads']
    expected_prefix = (
        (0x6A40, 0x9B9A), (0x6A43, 0x9B99), (0x6A57, 0x9B9E), (0x6A5A, 0x9B9D),
        (0x6C0E, 0x9B98), (0x6C10, 0x9B99), (0x6C13, 0x9B9B), (0x6C15, 0x9B9C),
        (0x6C17, 0x9B9D), (0x6C05, 0x9B9F), (0x6C07, 0x9BA0),
    )
    assert [(row['pc'], row['address']) for row in reads[:11]] == list(expected_prefix)
    assert all(row['bank'] == 2 and row['value'] == 0 for row in reads[:11])
    assert trace['continuation']['original_instructions_checked_before_execution']
    assert not any(region['region'] == 'Action' and
                   any(address <= region['address'] < address + len(bytes.fromhex(raw))
                       for address, raw in instructions)
                   for region in trace['continuation']['executed_modified_byte_positions'])

    copies = ((0x6C05, 0x6C07, 0x6C09), (0x6C0C, 0x6C0E, 0x6C10), (0x6C13, 0x6C15, 0x6C17))
    inputs = (0xAF48, 0xAF56, 0xAF69)
    routing = []
    for index, base, observed in ((9, 0x9B93, reads[4:9]), (10, 0x9B9F, reads[9:11])):
        destinations = {}
        for component, (copy_pcs, operand) in enumerate(zip(copies, inputs)):
            for byte, copy_pc in enumerate(copy_pcs):
                source = base + 4 * component + byte
                work = 0x9B1E + 3 * component + byte
                if 0x9B98 <= source < 0x9BA1:
                    destinations[source] = dict(copy_pc=copy_pc, work_address=work,
                        matrix_operand_byte=operand + byte - 1 if byte else None,
                        work_byte_zeroed_before_matrix=byte == 0)
        assert {(r['address'], r['pc']) for r in observed} == {
            (source, row['copy_pc']) for source, row in destinations.items()}
        routing.append(dict(row_index=index, row_address=base, EYE_STP_destinations=destinations))
    result = dict(passed=True, original_disk_sha256=disk_hash, trace_model='CheckSpawnCounterEyeContinuation.py',
        reproduced_trace_sha256=sha256(trace_bytes).hexdigest(),
        control_flow_sha256=trace['control_flow_sha256'], modified_code_sha256=trace['modified_code_sha256'],
        near_guard_reads=reads[:4], near_copy_routing=routing,
        matrix_entry=0xAF43, evidence='reproduced CPU reads and straight-line original instructions',
        CPU_execution=True, current_standalone_field_purpose_proved=False,
        normal_reachability_proved=False, assembly_executed=False, native_execution=False)
    (reports / 'ActionEyeProjectionOperandsVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    inspect(ROOT / 'Tools/Disasm/Reports')
    print('Сверены два ближних копирования EYE/STP и три входных слова матрицы.')
