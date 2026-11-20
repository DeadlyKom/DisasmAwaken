"""Базовое время 88 кадров D3D и адреса возможного аппаратного PUSH PC.

Документация: ../../../Docs/PreviewFrame.md#время-кадра-и-потенциальные-наложения-аппаратного-push-pc
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from ProbePreviewPolygon import context, ROOT
from skoolkit.simutils import PC, SP, T, IFF


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_data = (reports / 'ControlFlow.json').read_bytes()
    flow = json.loads(flow_data)
    boot = next(group['instructions'] for group in flow if group['name'] == 'StationBoot')
    initialization = bytearray()
    for row in boot:
        if not 0x40E0 <= row['address'] < 0x4107:
            continue
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset'] + row['offset']
        assert disk[offset:offset + len(raw)] == raw
        assert row['address'] == 0x40E0 + len(initialization)
        initialization.extend(raw)
    assert len(initialization) == 0x27
    d3d = next(group['instructions'] for group in flow if group['name'] == 'D3D')
    assert [row['address'] for row in d3d if row['operation'] in ('DI', 'EI')] == [0xE0B0]
    assert next(row['operation'] for row in d3d if row['address'] == 0xE0B0) == 'EI'
    code_bytes, allowed = set(), {}
    for group in flow:
        if group['name'] not in ('D3D', 'Station'):
            continue
        for row in group['instructions']:
            if group['name'] == 'Station' and not 0x6364 <= row['address'] < 0x6396:
                continue
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            allowed[row['address']] = row['operation']
            if group['name'] == 'D3D':
                code_bytes.update(range(row['address'], row['address'] + len(raw)))
    allocated_end = 0xC000 + entries[6]['allocated_length']
    cases = []
    for width, height, origin in ((128, 96, (0, 0)), (111, 71, (56, 64))):
        for selector, model_count in ((0, 7), (1, 4)):
            for model in range(model_count):
                memory, cpu, initial = context()
                memory.recording = False
                # Исполнение исходного фрагмента матрицы, без ручного присвоения её девяти слов.
                memory[0x40E0:0x4107] = initialization
                cpu.run(start=0x40E0, stop=0x4107)
                assert [memory[0xC20D + 2 * index] for index in range(9)] == [127, 0, 0, 0, 127, 0, 0, 0, 127]
                memory[0xE146] = model
                memory[0x7FFE:0x8000] = [255, 63]
                cpu.registers[:] = initial
                registers = cpu.registers
                registers[0], registers[6], registers[7] = selector, height - 1, width - 1
                registers[4] = registers[5] = 0
                registers[20], registers[21] = (origin[0] - 16) & 255, (origin[1] - 8) & 255
                cpu.run(start=0xE13C, stop=0x3FFF)
                for ordinal, accumulator in enumerate((0, 1, 2, 255)):
                    memory[0x7FFE:0x8000] = [255, 63]
                    registers[SP], registers[PC], registers[0] = 0x7FFE, 0xE07F, accumulator
                    registers[T], registers[IFF] = 0, 1
                    counts, first, last = Counter(), {}, {}
                    for steps in range(200000):
                        pc = registers[PC]
                        if pc == 0x3FFF:
                            break
                        assert pc in allowed
                        # Классификация двух адресов аппаратной записи PC перед текущей инструкцией.
                        sp = registers[SP]
                        word = ((sp - 2) & 65535, (sp - 1) & 65535)
                        kinds = dict(ROM=any(address < 0x4000 for address in word),
                                     masks=any(0xC000 <= address < 0xC200 for address in word),
                                     D3D_code=any(address in code_bytes for address in word),
                                     allocated_D3D=any(0xC000 <= address < allocated_end for address in word))
                        if registers[IFF]:
                            for kind, hit in kinds.items():
                                if not hit:
                                    continue
                                counts[kind] += 1
                                event = dict(pc=pc, operation=allowed[pc], SP=sp,
                                             base_T=registers[T], hardware_PC_addresses=list(word))
                                first.setdefault(kind, event)
                                last[kind] = event
                        cpu.run()
                    else:
                        raise AssertionError(('Не завершён кадр', width, selector, model, accumulator))
                    assert registers[SP] == 0x8000 and registers[IFF] == 1
                    cases.append(dict(window=[width, height], origin=list(origin), selector=selector,
                        model=model, ordinal=ordinal, accumulator=accumulator, instructions=steps,
                        base_T=registers[T], hypothetical_PUSH_PC_states=dict(counts),
                        first_hypothetical_overlap=first, last_hypothetical_overlap=last))
    assert len(cases) == 88
    windows = []
    for width, height in ((128, 96), (111, 71)):
        selected = [row for row in cases if row['window'] == [width, height]]
        windows.append(dict(window=[width, height], cases=len(selected),
                            minimum_base_T=min(row['base_T'] for row in selected),
                            maximum_base_T=max(row['base_T'] for row in selected),
                            maximum_last_allocated_D3D_overlap_T=max(
                                row['last_hypothetical_overlap'].get('allocated_D3D', {}).get('base_T', 0)
                                for row in selected)))
    assert [(row['minimum_base_T'], row['maximum_base_T']) for row in windows] == [
        (124020, 333288), (123935, 352339)]
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_data).hexdigest(),
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_matrix_initialization_bytes=len(initialization), windows=windows, cases=cases,
        total_cases=len(cases), initial_IFF=1, IRQ_delivery=False, original_DI_in_D3D=False,
        CPU_executed=True, EI_delay_not_used_to_filter_hypothetical_address_inventory=True,
        ordinary_entry_SP=0x7FFE, input_accumulators=[0, 1, 2, 255],
        state_preserved_between_four_frames=True, additional_wait_states_or_contention=False,
        T_origin='Начало E07F, время предшествующего HALT и ISR не включено',
        observation_scope='Базовое время исходных команд и гипотетические адреса PUSH PC',
        excluded=['Назначенный момент IRQ и его фактическое принятие',
                  'Период и фаза выбранного аппаратного режима',
                  'Доставка IRQ во время заимствованного SP',
                  'Все ориентации, глубины, окна и входные состояния',
                  'Доказательство повреждения либо безопасности всех игровых запусков'],
        assembly_executed=False, native_execution=False)
    (reports / 'PreviewFrameStackTimingInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, cases=len(cases), windows=windows,
                potential_code_overlap_states=sum(row['hypothetical_PUSH_PC_states'].get('D3D_code', 0)
                                                  for row in cases), IRQ_delivered=False)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
