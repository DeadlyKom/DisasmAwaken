"""Прямые входы в три процедуры ACTION и совпадения их адресов на исходном диске."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
REPORTS = BASE / 'Reports'
IMAGE_SHA = '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
FLIGHT = {'ActionBoot', 'Action', 'ThreeD', 'Voxel', 'Controls'}
# Начало, исключительная граница, смещение в ACTION, банк и имя после переноса.
RANGES = (
    (0x6010, 0x6029, 0x024D, 5, 'PrintByteAndScrollBank1'),
    (0x6029, 0x6040, 0x0266, 5, 'PrintByteBank1'),
    (0xAE15, 0xAE24, 0x4E15, 2, 'EncodeComponentDeltas'),
)


def destination(pc, raw):
    # Получение цели всех абсолютных CALL и JP, в том числе условных.
    op = raw[0]
    if op in (0xCD, 0xC3) or op & 0xC7 in (0xC4, 0xC2):
        assert len(raw) == 3
        return int.from_bytes(raw[1:], 'little')
    # Расчёт относительной цели JR и DJNZ от следующей команды, включая отрицательный шаг.
    if op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38):
        assert len(raw) == 2
        return (pc + 2 + int.from_bytes(raw[1:], 'little', signed=True)) & 0xFFFF
    return None


def code_map(image, starts):
    # Сверка размещений всех инструкций, в том числе альтернативных копий в других банках.
    groups = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
    for group in groups:
        for item in group['instructions']:
            pc, slot, offset = item['address'], item['slot'], item['offset']
            assert any(b['slot'] == slot and b['offset'] <= offset < b['offset'] + b['length']
                       and b['origin'] + offset - b['offset'] == pc for b in group['blocks'])
            pos = starts[slot] + offset
            raw = image[pos:pos + len(item['hex']) // 2]
            assert raw.hex() == item['hex']
            target = destination(pc, raw)
            # Независимая проверка покрытия декодера, включая отсутствие пропущенных префиксных форм.
            absolute_or_relative = item['operation'].startswith(('CALL ', 'JR ', 'JP ', 'DJNZ '))
            indirect = raw in (b'\xe9', b'\xdd\xe9', b'\xfd\xe9')
            assert absolute_or_relative == (target is not None or indirect)
            yield group['name'], pc, offset, raw, target


def code_check(image, starts):
    entries = json.loads((REPORTS / 'Symbols.json').read_bytes())
    action = image[starts[17]:starts[17] + 0xA000]
    # Первый LDIR оставляет HL=#623D, второй переносит оттуда #1F8F байтов в #6000.
    assert action[0x36:0x43] == bytes.fromhex('214360 110042 d5 01fa01 edb0 c9')
    assert action[0x43:0x4F] == bytes.fromhex('3100c0 e5 110060 018f1f edb0')
    counts, calls, jumps, bounds, fallthrough = Counter(), {}, [], {}, []
    station_alias = None
    local = {}
    for name, pc, offset, raw, target in code_map(image, starts):
        counts[name] += 1
        # Проверка прямых целей даже внутри многобайтовой инструкции каждой процедуры.
        if target is not None:
            assert not any(lo <= target < hi for lo, hi, *_ in RANGES), (name, pc, target)
            if target in (0x6000, 0x6040, 0xAE24):
                if raw[0] == 0xCD:
                    assert name == 'Action'
                    calls.setdefault(target, []).append(pc)
                else:
                    assert raw[0] == 0xC3
                    jumps.append((name, pc, target))
        if name == 'Action':
            assert pc not in local
            local[pc] = offset, raw
        # Проверка всех соседей слева, включая возможный адрес возврата из CALL в другой программе.
        if pc + len(raw) in (0x6010, 0x6029, 0xAE15, 0xAE24):
            fallthrough.append((name, pc, raw.hex()))
        if name == 'Station' and pc == 0xAE15:
            station_alias = (offset, raw.hex())
    assert sum(counts.values()) == 50959 and sum(counts[g] for g in FLIGHT) == 25702
    assert sorted(fallthrough) == [('Action', 0x600F, 'c9'), ('Action', 0x6028, 'c9'),
                                   ('Action', 0xAE14, 'c9'), ('Action', 0xAE22, 'ed42'),
                                   ('Station', 0xAE12, 'cd2aae')]
    assert station_alias == (0x4E15, 'c8')
    assert local[0x603F] == (0x027C, b'\xc9')
    assert local[0xAE24] == (0x4E24, b'\x7a')
    # Сверка физического начала и непрерывности каждого участка до RET или общего продолжения.
    for lo, hi, pos, bank, name in RANGES:
        assert entries[f'Action.{name}.Entry'] == lo
        pc = lo
        while pc < hi:
            offset, raw = local[pc]
            assert offset == pos + pc - lo
            assert offset == pc - 0x6000 + (0x23D if bank == 5 else 0)
            pc += len(raw)
        assert pc == hi
        bounds[name] = dict(start=lo, end_exclusive=hi, slot=17, bank=bank, offset=pos,
                            preceding_ret=lo - 1, direct_targets_in_range=[])
    # Положительные контроли на соседних функциях без смешения CALL и JP в разные загрузки #6000.
    assert sorted(calls[0x6000]) == [0x70E1, 0xACB6, 0xACC4, 0xACCA]
    assert len(calls[0x6040]) == 36
    assert sorted(calls[0xAE24]) == [0xADA1, 0xADAF]
    assert sorted(jumps) == [('Action', 0x4257, 0x6000), ('Controls', 0xDB5A, 0x6000),
                             ('StationExit', 0x4245, 0x6000)]
    return dict(instructions=sum(counts.values()), flight_instructions=sum(counts[g] for g in FLIGHT),
                by_region=counts, ranges=bounds, neighbouring_instructions=sorted(fallthrough),
                station_alias=dict(slot=4, address=0xAE15, offset=station_alias[0], opcode=station_alias[1]),
                continuation_from_ae22=0xAE24, calls=calls, context_dependent_jumps=jumps)

def disk_check(image, starts, lengths):
    resources = json.loads((REPORTS / 'SourceMap.json').read_bytes())
    hits = []
    for lo, *_ in RANGES:
        # Поиск по всему диску со сдвигом в один байт, включая границы секторов и свободное место.
        word = lo.to_bytes(2, 'little')
        pos = image.find(word)
        while pos >= 0:
            record = dict(value=lo, disk_offset=pos)
            slot = next((s for s, start in enumerate(starts) if start <= pos < start + lengths[s]), None)
            if slot is None:
                assert pos == 0x93FFF and lo == 0x6010 and pos >= starts[-1] + lengths[-1]
                record.update(region='unallocated')
            else:
                offset = pos - starts[slot]
                assert offset + 2 <= lengths[slot]
                record.update(slot=slot, offset=offset)
                if slot == 0:
                    assert image[0] == 1
                    record.update(region='deleted')
                else:
                    item, = [r for r in resources if r['slot'] == slot
                             and r['offset'] <= offset and offset + 2 <= r['offset'] + r['length']]
                    assert item['kind'] != 'code'
                    record.update(region=item['path'])
                    if slot in (9, 26, 27):
                        # Размер HR включает заголовок и шесть сохранённых последних байтов экрана.
                        start, screen = starts[slot], 0
                        while True:
                            assert image[start:start + 4] == bytes.fromhex('4852001b')
                            size = int.from_bytes(image[start + 4:start + 6], 'little')
                            assert 12 < size <= starts[slot] + lengths[slot] - start
                            if pos < start + size:
                                break
                            start += (size + 255) & ~255
                            screen += 1
                        assert start + 12 <= pos and pos + 2 <= start + size
                        stream = Path(item['path']).with_name(f'Screen{screen:02d}.Bitstream.bin')
                        assert (BASE.parents[1] / stream).read_bytes() == image[start + 12:start + size]
                        record.update(region=stream.as_posix(), bitstream_offset=pos - start - 12)
            hits.append(record)
            pos = image.find(word, pos + 1)
    assert Counter(r['value'] for r in hits) == {0x6010: 19, 0x6029: 5, 0xAE15: 2}
    assert not [r for r in hits if 17 <= r.get('slot', -1) <= 25]
    assert [(r['slot'], r['offset'], r['bitstream_offset']) for r in hits if r['value'] == 0xAE15] == [
        (9, 0x3914, 0x0208), (9, 0x6505, 0x0CF9)]
    assert [(r['slot'], r['offset'], r['value']) for r in hits if 26 <= r.get('slot', -1) <= 28] == [
        (26, 0x35F, 0x6010), (27, 0x35F, 0x6010)]
    return hits


def indirect_check(image, starts):
    """Проверка диспетчеров на исходных таблицах и наблюдаемых возвратов без изменения TRD."""
    from CheckActionClipTableAlias import (Simulator, flat_action, check_indirect_sources,
        check_object_dispatch_targets, check_dispatch_targets)
    from skoolkit.simutils import PC, SP
    flat = flat_action()
    flow = json.loads((REPORTS / 'ControlFlow.json').read_bytes())
    # Смещение #023D относится к перемещённому ядру. В верхнем окне остаются исходные байты ACTION.
    start = starts[17]
    assert bytes(flat[0x6000:0x7F8F]) == image[start+0x23D:start+0x21CC]
    assert bytes(flat[0x8000:]) == image[start+0x2000:start+0xA000]
    assert (BASE/'Extracted/Active/19_3DPART.C.bin').read_bytes() == image[starts[19]:starts[19]+0x2020]
    sources = check_indirect_sources(flow, flat)
    sites = sources['indirect_jump_sites']
    # Проверяем оба банка отдельно, даже когда байты команд совпадают.
    for group in flow:
        if group['name'] in FLIGHT:
            assert sorted(i['address'] for i in group['instructions'] if i['hex'] in ('e9','dde9','fde9')) == sites.get(group['name'],[])
    count, high, clip = check_dispatch_targets(flat)
    assert count == 1024 and not {0x60,0xAE}.intersection(high)
    by_code, targets = check_object_dispatch_targets(flat)
    assert sum(row['profiles'] for row in by_code) == 1024
    targets['clip'] = clip
    for family, rows in sources.items():
        if family.startswith('known_'):
            targets[family] = {row['target'] for row in rows}
    # На каждом шаге даём нулевой ответ только в выбранном чтении клавиатуры.
    # Двадцать седьмая пара физических байтов повторяет первую, поэтому момент ответа существенен.
    class Ports:
        def read_port(self, registers, port):
            step = len(self.ports)
            assert port == 256*flat[0x9D4C+2*step]+0xFE
            self.ports.append(port)
            return 0 if step == self.index else 255

    keys = sources['original_keyboard_targets']
    assert len(keys) == 27 and flat[0x9D4C:0x9D4E] == flat[0x9D80:0x9D82]
    for n, target in enumerate(keys):
        cpu = Simulator(flat.copy(),dict(PC=0x6F1D,SP=0xBFFE))
        ports = Ports()
        ports.index, ports.ports = n, []
        cpu.set_tracer(ports)
        for _ in range(370):
            if cpu.registers[PC] == 0x6F4D:
                break
            cpu.run()
        assert cpu.registers[PC] == 0x6F4D and len(ports.ports) == n+1
        cpu.run()
        assert cpu.registers[PC] == target and cpu.registers[SP] == 0xBFF4
        assert bytes(cpu.memory[0xBFF4:0xBFF6]) == bytes.fromhex('4e6f')
    targets['keyboard'] = set(keys)
    # Сверка разрешённых адресов изменяемых операндов при сохранении опкода и входа с начала команды.
    dependencies = {}
    def evidence(name):
        data = (REPORTS/(name+'.json')).read_bytes()
        dependencies[name] = sha256(data).hexdigest()
        return json.loads(data)

    mutations = evidence('ModifiedBranchOperandDomainsInspection')
    assert mutations['passed'] and mutations['original_disk_sha256'] == IMAGE_SHA
    for key, filename in [('control_flow_sha256','ControlFlow.json'), ('modified_code_sha256','ModifiedCode.json')]:
        assert mutations[key] == sha256((REPORTS/filename).read_bytes()).hexdigest()
    changed = []
    for row in mutations['sites']:
        if row['target_region'] not in FLIGHT:
            continue
        pc = row['instruction']
        if row['kind'] == 'JR':
            domain = range(pc+2-128,pc+2+128)
            assert [domain.start,domain.stop-1] == [row['all_byte_offset_target_min'],row['all_byte_offset_target_max']]
        else:
            assert row['actual_absolute_destination_domain_proved_here']
            field = {0xEE77:'geometry_conditioned_destination_domain',0xD243:'byte_only_destination_domain',
                     0xCD30:'conditional_destination_domain',0xCDFB:'conditional_destination_domain'}[pc]
            domain = row[field]
        assert all(not any(lo<=t<hi for lo,hi,*_ in RANGES) for t in domain)
        changed.append(dict(region=row['target_region'],pc=pc,writer=row['writer'],targets=len(domain)))
    assert len(changed)==33
    # Возвраты проверяются только в тех траекториях, где действительно прочитаны слова стека.
    render = evidence('ActionNonemptyRenderFrameVerification')
    assert render['passed'] and render['ret_targets_and_last_writers_of_both_stack_bytes_observed']
    assert sum(row['count'] for row in render['ret_paths']) == render['taken_ret_count']
    targets['observed_render_returns'] = {row['target'] for row in render['ret_paths']}
    assert all(not any(lo<=t<hi for lo,hi,*_ in RANGES) for group in targets.values() for t in group)
    return dict(jump_sites=sites, checked_targets={k:sorted(v) for k,v in targets.items()},
                original_clip_high_bytes=high, clip_cases=count, object_cases=by_code, keyboard_steps=len(keys),
                branch_operands=changed, observed_render_returns=render['taken_ret_count'], inputs=dependencies,
                matches=[], all_register_values_and_returns_exhausted=False)


def main():
    image = (BASE / 'Disk/original.trd').read_bytes()
    assert len(image) == 655360 and sha256(image).hexdigest() == IMAGE_SHA
    # Физические начала и размеры по всем 44 элементам каталога, включая удалённые.
    slots = range(image[0x8E4])
    assert len(slots) == 44
    starts = [(image[16*s + 15] * 16 + image[16*s + 14]) * 256 for s in slots]
    lengths = [image[16*s + 13] * 256 for s in slots]
    assert starts[0] == 4096 and starts[1:] == [a + b for a, b in zip(starts, lengths)][:-1]
    result = code_check(image, starts)
    result["indirect"] = indirect_check(image, starts)
    result["producer_sha256"] = sha256(Path(__file__).read_bytes()).hexdigest()
    result.update(word_hits=disk_check(image, starts, lengths), passed=True, image_sha256=IMAGE_SHA,
                  indirect_targets_proved=False, runtime_code_changes_checked=False,
                  unused_proved=False, assembly_executed=False, native_execution=False)
    (REPORTS / 'ActionEntryReferences.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print('instructions:', result['instructions'], 'flight:', result['flight_instructions'],
          'word hits:', len(result['word_hits']), 'direct targets in three ranges: 0')


if __name__ == '__main__':
    main()
