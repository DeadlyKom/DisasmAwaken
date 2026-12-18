"""Переход от архивного флага очереди к полю режима в ACTION.

Документация: ../../../Docs/ActionRenderHeaderPhysicalData.md#формирование-режима-и-бит-7-в-машинных-редакциях
"""
from hashlib import sha256
from itertools import product
import json
from zipfile import ZipFile

from CheckActionArchivedFileEnd import read_space_file
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckMusic import PC, SP, Simulator, get_registers
from CheckStationFlightCycle import DISK, ROOT, payload
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates
from InspectFlightIndexedAccesses import indexed_access
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.simutils import A, B, F


def inspect_index_displacements(flow, functions, fixed_header, upper_header):
    targets = fixed_header|upper_header
    bases = {(address-displacement)&0xFFFF for address in targets for displacement in range(-128,128)}
    code = {(group['name'],row['address']):row for group in flow for row in group['instructions']}
    expected = {
        'IX': [('Help',0xDB0F,0xDB7C),('Controls',0xD966,0x9B24),('Controls',0xDE39,0x9BA4)],
        'IY': [('Action',0x68C9,0x9B27),('Action',0x69C8,0x9B27),('Action',0x6B35,0x9B27),
               ('Action',0x7DC4,0x9B1B),('Action',0x7E9D,0x9B27),('Action',0x7EB3,0x9B27),
               ('Action',0xCB25,0x9B8D),('Action',0xF0C2,0x9B1B),('ThreeD',0xCB25,0x9B8D),
               ('Controls',0xD96C,0x9B1B)],
    }
    candidates = []
    for pair,wanted in expected.items():
        analysis = constant_HL_candidates(flow,functions,bases,observed_pair=pair)
        found = [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value']) for hit in analysis['candidates']]
        assert found==wanted
        for region,pc,base in found:
            row = code[region,pc]
            owner = next(f for f in functions if f['region']==region and f['slot']==row['slot']
                         and f['offset']<=row['offset']<f['end_offset'])
            candidates.append(dict(region=region,PC=pc,pair=pair,base=base,owner=owner['name'],path=owner['path'],
                required_displacements=sorted(address-base for address in targets if -128<=address-base<=127)))

    # Соединяем исходный шаг вектора с двумя чтениями второй компоненты в общем предикате.
    assert 0x9B27+8*12==0x9B87
    near_reads = []
    for pc,address in ((0x6A40,0x9B8E),(0x6A43,0x9B8D)):
        operand = indexed_access(bytes.fromhex(code['Action',pc]['hex']))
        assert operand[0]=='IY' and operand[3]=='read' and 0x9B87+operand[1]==address
        near_reads.append(dict(PC=pc,displacement=operand[1],address=address))
    calls = sorted(pc for (region,pc),row in code.items()
                   if region=='Action' and row['operation']=='CALL #6A29')
    assert calls==[0x69CF,0x6B3C,0x7EAA]
    # Оба слова HELP попадают в те же верхние числовые адреса, но только в банке справки.
    assert code['Help',0xDB13]['operation']=='LD (IX+#00),L'
    assert code['Help',0xDB16]['operation']=='LD (IX+#01),H'
    assert 0xDB7C+2*8+1==0xDB8D and 0xDB7C+2*9==0xDB8E
    return dict(signed_displacement_limits=[-128,127], candidate_base_count=len(bases),
        constant_index_base_candidates=candidates,
        wide_predicate_overlap=dict(calls=calls,row_index=8,vector_base=0x9B87,reads=near_reads,
            requires_the_iteration_and_acceptance_of_first_component=True,
            global_gameplay_reach_proved=False),
        help_cache_overlap=dict(original_bank=7,line_indices=[8,9],writes=[0xDB13,0xDB16]),
        runtime_derived_index_bases_exhausted=False)


def inspect_current_header_addresses():
    reports = ROOT/'Tools/Disasm/Reports'
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(DISK).hexdigest()==manifest['sha256']
    entries = {entry['slot']:entry for entry in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    functions_bytes = (reports/'Functions.json').read_bytes()
    flow,functions = json.loads(flow_bytes),json.loads(functions_bytes)
    fixed_header = {0x9B8D,0x9B8E}
    upper_header = {address+0x4000 for address in fixed_header}
    candidates = []
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert DISK[offset:offset+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            if upper_header.intersection((address+i)&0xFFFF for i in range(width or 2)):
                candidates.append(dict(region=group['name'],PC=row['address'],operation=row['operation'],mode=mode))
    assert not candidates
    targets = fixed_header|upper_header|{min(fixed_header)-1,min(upper_header)-1}
    prefixes = {pair:constant_HL_candidates(flow,functions,targets,observed_pair=pair)
                for pair in ('HL','IX','IY')}
    prefixes.update({pair:constant_pair_candidates(flow,functions,targets,pair) for pair in ('DE','BC')})
    for pair,analysis in prefixes.items():
        expected = [(phase,pc,0x9B8D) for phase in ('Action','ThreeD')
                    for pc in {'HL':(0xC99B,),'IY':(0xCB25,)}.get(pair,())]
        assert [(hit['region'],hit['instruction_prefix'][-1]['address'],hit['value'])
                for hit in analysis['candidates']] == expected
    return dict(control_flow_sha256=sha256(flow_bytes).hexdigest(),functions_sha256=sha256(functions_bytes).hexdigest(),
                original_instructions_checked=checked,upper_alias_physical_bank=2,
                upper_alias_explicit_candidates=candidates,constant_prefix_targets=sorted(targets),
                exact_constant_prefixes=prefixes,
                indexed_displacement_domain=inspect_index_displacements(flow,functions,fixed_header,upper_header),
                index_displacements_and_runtime_pointers_exhausted=False)


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    space, _ = read_space_file(archives / 'ArchiveAwakenSpace.zip')
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        demo = unpack(archive.read('AWAKEN_D.SCL'), MAIN)
    with ZipFile(archives / 'ArchiveAwakenSources.zip') as archive:
        origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    cases = (
        ('SPACE.C', space, 0xD0F2, 0x9AA0, 0x9AA2, 0x9A9E),
        ('AWAKEN_D', demo, 0xD0EC, 0x921E, 0x9220, 0xA52D),
        ('SP.C', sp, 0xE13D, 0x9B12, 0x9B14, 0x9B8C),
        ('ACTION', payload(17), 0xE135, 0x9B12, 0x9B14, 0x9B8D),
    )

    def word(value):
        return value.to_bytes(2, 'little')

    initial = get_registers(dict(SP=0xBFFE, BC=0x1234), None, False)
    results = []
    for name, image, producer, p0, p2, mode in cases:
        memory = [0] * 65536
        memory[0x6000:0x6000 + len(image)] = image
        cpu = Simulator(memory)
        body = b'\x3A' + word(p2) + b'\x47\x3A' + word(p0) + b'\xB0\x3E\x01\x28\x01\xAF\x32' + word(mode)
        assert bytes(memory[producer:producer + len(body)]) == body
        assert memory[mode] == 0
        for phase0, phase2 in product(range(256), repeat=2):
            old_mode = (phase0 * 17 + phase2 * 29) & 255
            memory[p0], memory[p2], memory[mode] = phase0, phase2, old_mode
            cpu.registers[:] = initial
            cpu.run(start=producer, stop=producer + len(body))
            expected = int(not (phase0 | phase2))
            assert (memory[mode], cpu.registers[A], cpu.registers[B], cpu.registers[F], cpu.registers[SP]) == (
                expected, expected, phase2, 0x44, 0xBFFE)
        results.append(dict(file=name, sha256=sha256(image).hexdigest(), phase_producer=producer,
                            phase_addresses=[p0, p2], header=mode, producer_body=body.hex(),
                            phase_pairs_checked=65536, producer_results=[0, 1]))

    cases_with_queue_bit = (
        (results[0], space, 0x6000, 0xD1F8, 0x9A9E, ((0xD613, 'IX', 0xD62A), (0xD641, 'IY', 0xD65C))),
        (results[1], demo, 0x6000, 0xD1F9, 0xA52D, ((0xD468, 'IX', 0xD47F), (0xD496, 'IY', 0xD4B1))),
    )
    preview = payload(6)
    preview_result = dict(file='D3D', slot=6, sha256=sha256(preview).hexdigest(),
                          physical_bank=4, header=0xCEFA)
    cases_with_queue_bit += (
        (preview_result, preview, 0xC000, 0xED42, 0xCEFA, ((0xEE38, 'IX', 0xEE4F), (0xEE66, 'IY', 0xEE81))),
    )
    preview_key_comparisons = {
        0xEE41: 'DD6E0A DD660B ED42', 0xEE4F: 'DD6E0C DD660D ED52',
        0xEE6F: 'FD6E0A FD660B ED42', 0xEE81: 'FD6E0C FD660D ED52',
    }
    for pc, encoded in preview_key_comparisons.items():
        expected = bytes.fromhex(encoded)
        assert preview[pc - 0xC000:pc - 0xC000 + len(expected)] == expected
    preview_result['second_key_offset_in_node'] = 0x0C
    preview_result['first_key_offset_in_node'] = 0x0A
    preview_result['key_comparisons'] = preview_key_comparisons
    for result, image, origin, writer, mode, readers in cases_with_queue_bit:
        memory = [0] * 65536
        memory[origin:origin + len(image)] = image
        cpu = Simulator(memory)
        body = b'\x78\xE6\x80\x21' + word(mode) + b'\xB6\x77\xCB\xB8'
        assert memory[writer - 1] == 0xC1
        assert bytes(memory[writer:writer + len(body)]) == body
        for value, header_high in product(range(256), (0x06, 0x86)):
            memory[mode] = value
            cpu.registers[:] = initial
            cpu.registers[B] = header_high
            cpu.run(start=writer, stop=writer + len(body))
            assert memory[mode] == value | (header_high & 0x80)
            assert cpu.registers[B] == 6 and cpu.registers[SP] == 0xBFFE
        reader_results = []
        for pc, register, target in readers:
            prefix = 0xDD if register == 'IX' else 0xFD
            body = b'\x3A' + word(mode) + bytes((prefix, 0xB6, 1, 0xFA)) + word(target)
            assert bytes(memory[pc:pc + len(body)]) == body
            counts = {False: 0, True: 0}
            for value, node in product(range(256), repeat=2):
                memory[mode], memory[0x8F01] = value, node
                cpu.registers[:] = initial
                cpu.registers[8:12] = [0x8F, 0, 0x8F, 0]
                cpu.registers[PC] = pc
                for _ in range(3):
                    cpu.run()
                bypass = bool((value | node) & 0x80)
                assert (cpu.registers[A], cpu.registers[PC], cpu.registers[SP]) == (
                    value | node, target if bypass else pc + len(body), 0xBFFE)
                counts[bypass] += 1
            assert counts == {False: 16384, True: 49152}
            reader_results.append(dict(PC=pc, index_register=register, skip_depth_comparison=target,
                                       tested_byte_pairs=sum(counts.values()), taken=counts[True]))
        result.update(bit7_writer=writer, tested_bit7_writer_cases=512, queue_readers=reader_results)
        if result is not preview_result:
            result['early_bit7_writer'] = writer
    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), editions=results,
                current_D3D_queue=preview_result,
                current_header_address_scope=inspect_current_header_addresses(),
                ordinary_phase_producer_shared=True, early_flag_from_model_header=True,
                current_upper_bits_global_semantics_proved=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/ArchivedRenderHeaderModeVerification.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверены четыре производителя ModeBits и раннее использование бита 7 в очереди')
