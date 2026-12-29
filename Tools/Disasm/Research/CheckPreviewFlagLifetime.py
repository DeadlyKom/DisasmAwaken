"""Судьба средних битов Flags от создания узла до возврата из D3D.

Документация: ../../../Docs/PreviewQueue.md#средние-биты-от-формирования-до-возврата
"""
from array import array
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import ROOT, context
from skoolkit import CSimulator
from skoolkit.simulator import Simulator
from skoolkit.simutils import PC, SP, T, IFF

REPORTS = ROOT / 'Tools/Disasm/Reports'
WORK, NODE = 0xCEFA, 0xC701
START, STOP = 0xE0AD, 0xE0B0
CHECKS = (0xED0A, 0xED4A, 0xEEEB, 0xEF03, STOP)


def original():
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {e['slot']: e for e in manifest['entries']}
    table = bytearray()
    flow = json.loads((REPORTS/'ControlFlow.json').read_bytes())
    count = 0
    for group in flow:
        for row in group['instructions']:
            pc = row['address']
            seed = group['name'] == 'StationBoot' and 0x40E0 <= pc < 0x4107
            if not seed and group['name'] != 'D3D':
                continue
            offset = slots[row['slot']]['offset'] + row['offset']
            raw = bytes.fromhex(row['hex'])
            assert disk[offset:offset+len(raw)] == raw
            if seed:
                assert pc == 0x40E0+len(table)
                table.extend(raw)
            else:
                count += 1
    assert len(table) == 39 and count == 4086
    return manifest['sha256'], table


def setup(table, selector, model, rect):
    memory, preparation, initial = context()
    memory.recording = False
    memory[0x40E0:0x4107] = table
    preparation.run(start=0x40E0, stop=0x4107)
    memory[0xE146] = model
    preparation.registers[:] = initial
    width, height, x, y = rect
    r = preparation.registers
    r[0], r[6], r[7], r[4], r[5] = selector, height-1, width-1, 0, 0
    r[20], r[21] = (x-16) & 255, (y-8) & 255
    preparation.run(start=0xE13C, stop=0x3FFF)
    state = preparation.registers.copy()
    state[SP], state[PC], state[T], state[IFF] = 0x7FFE, START, 0, 1
    return bytearray(memory), state


def trace_slow(memory, state):
    cpu = Simulator(list(memory))
    cpu.registers[:] = state
    stages = []
    for _ in range(250000):
        pc = cpu.registers[PC]
        if pc in CHECKS:
            stages.append((pc, list(cpu.registers), bytes(cpu.memory)))
            if pc == STOP:
                break
        cpu.run()
    assert [x[0] for x in stages] == list(CHECKS)
    return stages

def compare(seed, state, orientation):
    # До запуска проверяются адреса всех остановок, ускоренный проход сверяется с пошаговым.
    reference = trace_slow(seed, state)
    assert all(mem[WORK] == orientation for _, _, mem in reference)
    assert reference[2][1][SP] == NODE and reference[-1][1][SP] == state[SP]
    cpu = CSimulator(list(seed), config={'fast_ldir': False, 'fast_djnz': False})
    ram, r = cpu.memory, cpu.registers
    first = array(r.typecode, state)
    for pc, registers, expected in reference:
        if pc == CHECKS[0]:
            r[:] = first
        cpu.run(r[PC], pc)
        assert list(r) == registers and ram == expected
    totals = Counter()
    # Все пары старых значений средних битов. Уже после первого PUSH флагов
    # сравниваются регистры, такты и вся память без исключения проверяемых байтов.
    pc, regs, expected = reference[2]
    for prior_work in range(0, 128, 2):
        for prior_node in range(0, 128, 2):
            ram[:] = seed
            r[:] = first
            ram[WORK], ram[NODE] = prior_work, prior_node
            cpu.run(START, pc)
            assert list(r) == regs and ram == expected
            totals['prior_pairs'] += 1
    # Меняется только средняя часть рабочей копии после настоящего LD (#CEFA),A.
    for middle in range(0, 128, 2):
        ram[:] = reference[0][2]
        r[:] = array(r.typecode, reference[0][1])
        ram[WORK] |= middle
        for pc, regs, expected in reference[1:]:
            cpu.run(r[PC], pc)
            assert r[T] == regs[T] and r[SP] == regs[SP]
            assert ram[WORK] == (orientation | middle)
            if pc != 0xED4A:
                assert ram[NODE] == ram[WORK]
        assert list(r) == reference[-1][1]
        # Обе копии уже проверены, остальные 65534 байта должны точно совпасть.
        ram[NODE] = ram[WORK] = orientation
        assert ram == reference[-1][2]
        totals['post_seed'] += 1
    # Положительный контроль, смена бита 0 должна изменить работу матрицы с теми же углами.
    ram[:] = reference[0][2]
    r[:] = array(r.typecode, reference[0][1])
    ram[WORK] ^= 1
    cpu.run(CHECKS[0], STOP)
    assert ram[NODE] == ram[WORK] == 1-orientation
    ram[NODE] = ram[WORK] = orientation
    assert ram != reference[-1][2] and r[T] != reference[-1][1][T]
    return dict(checked=dict(totals), expected_flags=orientation, model_offset=reference[-1][2][WORK+1],
                comparison_ticks=reference[-1][1][T], alternate_orientation_ticks=r[T])

def evidence(disk_hash):
    """Связывает результаты по обеим копиям с одними и теми же инструкциями и исходниками."""
    hashes = {}

    def verify(path, expected):
        assert sha256(path.read_bytes()).hexdigest() == expected, path

    def read(stem):
        name = 'Preview' + stem + 'Inspection'
        data = (REPORTS/(name+'.json')).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        doc = json.loads(data)
        assert doc['passed'] and doc['original_disk_sha256'] == disk_hash
        verify(Path(__file__).with_name('InspectPreview'+stem+'.py'), doc['producer_sha256'])
        for key, file in (('control_flow_sha256', 'ControlFlow'), ('functions_sha256', 'Functions')):
            if key in doc:
                verify(REPORTS/(file+'.json'), doc[key])
        for path, expected in doc.get('dependency_report_sha256', {}).items():
            verify((ROOT if path.startswith('Tools/') else REPORTS)/path, expected)
        return doc

    explicit = read('FlagAccesses')
    for path, expected in explicit['source_sha256'].items():
        verify(ROOT/path, expected)
    for path, expected in explicit['input_sha256'].items():
        verify(REPORTS/path, expected)
    direct = [r['PC'] for r in explicit['references'] if r['mode'] == 'read']
    assert direct == [0xEE38, 0xEE66, 0xEEE7]
    effects = read('FlagConsumers')
    assert effects['input_report_sha256'] == hashes['PreviewFlagAccessesInspection']
    assert effects['inspected_low_source_bits'] == [6, 5, 4, 3, 2, 1]
    assert effects['branch_conditions_never_read_tainted_F'] and effects['negative_controls_rejected'] == 2
    reads, writes, stack = read('FlagReadDomains'), read('FlagWriteDomains'), read('FlagStackDomains')
    verify(REPORTS/'PreviewReadSitesInspection.json', reads['inventory_sha256'])
    verify(REPORTS/'PreviewStackCoverageSummary.json', stack['coverage_summary_sha256'])
    for path, expected in writes['indirect_domain_source_report_sha256'].items():
        verify(ROOT/path, expected)
    assert reads['conditionally_excluded_positions'] == 373 and reads['registered_read_positions'] == 383
    indirect = [r['PC'] for r in reads['remaining']]
    tests = [0xD552, 0xD56D, 0xD59F, 0xD5D1, 0xD60A, 0xD63F, 0xD674, 0xD6A1, 0xEF61]
    assert sorted(indirect) == sorted(tests+[0xED48])
    assert [r['PC'] for r in writes['original_absolute_Flags_writers']] == [0xED07, 0xEEFF]
    assert writes['conditional_Flags_indirect_writer']['pc'] == 0xED49
    assert writes['conditionally_excluded_indirect_positions'] == 96
    assert stack['conditionally_excluded_positions'] == stack['registered_stack_write_positions'] == 340
    built, queue = read('BuiltFlagDomain'), read('QueueClosure')
    verify(ROOT/queue['structure_source'], queue['structure_source_sha256'])
    verify(ROOT/queue['source'], queue['source_sha256'])
    assert queue['built_flag_proof_sha256'] == hashes['PreviewBuiltFlagDomainInspection']
    assert built['every_reached_new_node_pack_requires_seed_then_header_join']
    assert built['permitted_built_Flags'] == [0, 1, 128, 129]
    fields, scene = queue['node_fields'], queue['original_scene']
    for name, expected in fields['inherited_reports_sha256'].items():
        verify(REPORTS/(name+'.json'), expected)
    assert fields['indirect_reads'] == 383 and fields['flag_writer'] == 0xEEEA
    assert fields['flag_readers'] == [0xEE3B, 0xEE69, 0xEEFB]
    assert scene['possible_counts'] == [0, 1] and scene['catalog_Flags'] == [0, 1]
    assert not scene['insertion_comparisons_executed'] and scene['single_node_Flags_reader'] == 0xEEFB
    # Обе копии участвуют в двух сравнениях. JP M зависит только от знака результата OR.
    for new in range(256):
        for old in range(256):
            assert ((old | new) >= 128) == bool((old & 128) or (new & 128))
    return dict(hashes=hashes, orient_tests=tests, comparison_OR=[0xEE3B, 0xEE69], comparison_pairs=65536,
                transfers=[0xED48, 0xED49, 0xEEE7, 0xEEEA, 0xEEFB, 0xEEFF],
                normal_catalog_flags=scene['catalog_Flags'], conditional_domains_required=True)


def inspect():
    disk, table = original()
    audits = evidence(disk)
    profiles = []
    totals = Counter()
    for selector, count in ((0, 7), (1, 4)):
        for model in range(count):
            for rect in ((128, 96, 0, 0), (111, 71, 56, 64)):
                memory, state = setup(table, selector, model, rect)
                for angles, bit in (((0, 39, 0), 1), ((19, 39, 57), 0)):
                    memory[0xCDC7:0xCDCA] = bytes(angles)
                    row = compare(memory, state, bit)
                    totals.update(row['checked'])
                    profiles.append(dict(selector=selector, index=model, window=rect, angles=angles, **row))
    assert len(profiles) == 44 and totals == {'prior_pairs': 180224, 'post_seed': 2816}
    report = dict(passed=True, original_disk_sha256=disk, source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  proofs=audits, profiles=profiles, total_cases=dict(totals), control_bit0_changes=len(profiles),
                  prior_pairs_stop=0xEEEB, changed_middle_bits_after=0xED07, return_before=STOP,
                  register_and_tick_match=True, compared_memory_except_verified_copies=[WORK, NODE],
                  CPU_execution=True, IRQ_execution=False, assembly_executed=False, native_execution=False,
                  original_D3D_protocol_only=True, unrelated_banks_and_arbitrary_external_writes_covered=False)
    (REPORTS/'PreviewFlagLifetimeVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('D3D, 44 режима, независимые пары прежних флагов и изменения после ED07', dict(totals))


if __name__ == '__main__':
    inspect()
