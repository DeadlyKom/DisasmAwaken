"""Прямые LD и сводка косвенных писателей состояния D3D, без сборки.

Документация и ограничения: Docs/PreviewThird.md.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import re

ROOT = Path(__file__).resolve().parents[3]
TARGETS = set(range(0xCDC0,0xCDC6)) | set(range(0xC20C,0xC21E))


def absolute_store(data):
    # Поиск основного опкода после префиксов, включая игнорируемые DD/FD.
    while data and data[0] in (0xDD,0xFD):
        data = data[1:]
    if len(data) == 3 and data[0] in (0x22,0x32):
        return int.from_bytes(data[1:], 'little'), 2 if data[0] == 0x22 else 1
    if len(data) == 4 and data[0] == 0xED and data[1] in (0x43,0x53,0x63,0x73):
        return int.from_bytes(data[2:], 'little'), 2
    return None


def inspect(flow=None):
    # Проверка всего диска до получения физических инструкций из каталожных областей.
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert len(disk) == 655360
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    if flow is None:
        flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text(encoding='utf-8'))
    functions = json.loads((ROOT/'Tools/Disasm/Reports/Functions.json').read_text(encoding='utf-8'))
    stores, instructions, direct = [], 0, 0
    # Проверка каждого зарегистрированного опкода по физическим байтам оригинала.
    for region in flow:
        for row in region['instructions']:
            header = disk[row['slot']*16:(row['slot']+1)*16]
            base = (header[15]*16+header[14])*256
            data = bytes.fromhex(row['hex'])
            assert 0 <= row['offset'] and row['offset']+len(data) <= header[13]*256
            offset = base+row['offset']
            assert disk[offset:offset+len(data)] == data
            decoded = absolute_store(data)
            # Проверка полноты декодирования прямых LD независимо по тексту инструкции.
            match = re.fullmatch(r'LD\(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)', row['operation'].replace(' ',''))
            textual = (int(match[1],16), 1 if match[2] == 'A' else 2) if match else None
            assert decoded == textual, (row, decoded, textual)
            instructions += 1
            if decoded is None:
                continue
            direct += 1
            target, size = decoded
            overlap = sorted({(target+i) & 65535 for i in range(size)} & TARGETS)
            if not overlap:
                continue
            owners = [f for f in functions if f['region'] == region['name'] and
                      f['slot'] == row['slot'] and f['offset'] <= row['offset'] < f['end_offset']]
            assert len(owners) == 1
            stores.append(dict(region=region['name'], writer=row['address'],
                               slot=row['slot'], offset=row['offset'], hex=row['hex'],
                               operation=row['operation'], target=target, size=size,
                               overlapped_bytes=overlap, source=owners[0]['path']))
    assert Counter(row['region'] for row in stores) == {'StationBoot':9,'Map':1,'Action':1,'D3D':1}
    assert {(r['writer'],r['target']) for r in stores if r['region'] == 'D3D'} == {(0xE0C1,0xCDC4)}

    # Проверка контекста полётной записи по ранее доказанному восьмидесятибайтовому блоку.
    action = json.loads((ROOT/'Tools/Disasm/Reports/ActionBank4DataWrites.json').read_text(encoding='utf-8'))
    evidence = [r for r in action if r['writer'] == 0xA9F9]
    assert len(evidence) == 1 and evidence[0]['target'] == 0xCDC3
    assert evidence[0]['target_bank'] == 4 and evidence[0]['target_slot'] == 24
    return dict(original_disk_sha256=digest, registered_instructions_checked=instructions,
                absolute_stores_checked=direct, target_bytes=sorted(TARGETS), stores=stores,
                contexts={'StationBoot':'Инициализация матрицы банка 4 после загрузки D3D',
                          'D3D':'Изменение третьего слова через AdjustPreviewThird',
                          'Map':'KARTA исполняется в окне банка 1, CPU-адрес совпадает с полем D3D',
                          'Action':'Тот же физический банк 4, но загрузчик уже заменил D3D ресурсом OBJECT3D слота 24'},
                action_context_evidence='Tools/Disasm/Reports/ActionBank4DataWrites.json',
                limitations=['Реестр охватывает только зарегистрированные исходные инструкции',
                             'Косвенные LD, INC/DEC, битовые записи, блоковые команды и стек не исключены',
                             'Сгенерированные инструкции и изменённые во время игры адреса не охвачены',
                             'Контексты банка не означают доказательства всех игровых переходов',
                             'Проверка статическая, сборка, IRQ и нативная игра не выполнялись'])


def inspect_indirect_domains():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    digest = hashlib.sha256(disk).hexdigest()
    assert digest == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    region = next(r for r in json.loads(flow_bytes) if r['name'] == 'D3D')
    from StationLegacyReturnPublication import inspect_delta
    publication = inspect_delta()
    inventory, evidence = {}, {}
    # Проверка текущего исходного кода перед повторным использованием локальных доказательств.
    header = disk[6*16:7*16]
    base = (header[15]*16+header[14])*256
    for row in region['instructions']:
        raw = bytes.fromhex(row['hex'])
        assert row['slot'] == 6
        assert disk[base+row['offset']:base+row['offset']+len(raw)] == raw
        op = row['operation']
        writes = (re.match(r'LD \((?:HL|DE|BC|I[XY])',op)
                  or re.match(r'(?:SET|RES) .*,\(',op)
                  or re.match(r'(?:INC|DEC|RL|RLC|RR|RRC|SLA|SRA|SLL|SRL) \(',op)
                  or op in ('LDI','LDIR','LDD','LDDR','RLD','RRD','INI','INIR','IND','INDR'))
        if writes:
            assert row['address'] not in inventory
            inventory[row['address']] = op
    assert len(region['instructions']) == 4086 and len(inventory) == 97
    coverage = {}

    def report(name):
        relative = 'Tools/Disasm/Reports/'+name+'.json'
        raw = (ROOT/relative).read_bytes()
        value = json.loads(raw)
        assert value['original_disk_sha256'] == digest and value['passed']
        evidence[relative] = hashlib.sha256(raw).hexdigest()
        return value, relative

    def assign(pc, domain, source, status='conditional_domain', conditions=None):
        assert pc in inventory and pc not in coverage, hex(pc)
        if status.startswith('conditional_'):
            assert not any(domain[0] <= target <= domain[1] for target in TARGETS)
        coverage[pc] = dict(pc=pc, operation=inventory[pc], status=status,
                            domain_inclusive=domain, evidence=source, conditions=conditions)

    # Сопоставление каждой локально доказанной команды с полным текущим перечнем.
    seen, source = report('PreviewClipSeenFlagStoreDomainInspection')
    for row in seen['seen_flag_stores']:
        assign(row['pc'], [row['target']]*2, source,
               conditions='Штатные входы и неизменённая таблица, без входа после LD HL')
    appenders, source = report('PreviewClipAppenderWritePagesInspection')
    for function in appenders['functions']:
        for row in function['stores']:
            assert inventory[row['address']] == row['operation']
            assign(row['address'], appenders['own_indirect_store_domain_inclusive'], source,
                   conditions='Начало процедуры и обычные возвраты помощников')
    faces, source = report('PreviewFaceAndClassifierWritePagesInspection')
    for function in faces['functions']:
        for row in function['stores']:
            assert inventory[row['address']] == row['operation']
            assign(row['address'], function['own_store_domain_inclusive'], source,
                   conditions='Неизменённый локальный граф, обычные возвраты помощников')
    queue, source = report('PreviewQueueAllChainWriteDomainsInspection')
    for row in queue['stores']:
        if row['kind'] in ('HL','IX'):
            assert inventory[row['address']] == row['operation']
            assign(row['address'], row['domain_inclusive'], source,
                   conditions='Вход с начала вставщика, произвольное содержимое цепочки')
    build, source = report('PreviewQueueBuildSavedStackDomainsInspection')
    row = build['own_nonstack_indirect_store']
    assert inventory[row['address']] == row['operation']
    assign(row['address'], [row['target']]*2, source,
           conditions='Вход с начала построителя, без входа внутрь последовательности')
    edge, source = report('PreviewEdgeRasterWriteDomainInspection')
    assert edge['control_flow_sha256'] in (
        hashlib.sha256(flow_bytes).hexdigest(), publication['previous_control_flow_sha256'])
    for pc in edge['pixel_store_sites']:
        assign(pc, edge['conservative_store_addresses_inclusive'], source,
               conditions=edge['preconditions'])

    # Добавление условного доказательства ценовых адресов, не зависящего от геометрии печати.
    prices, source = report('PreviewPriceSeparatorDomainInspection')
    addresses = prices['distinct_target_addresses']
    assert not set(addresses) & TARGETS
    for pc in prices['own_store_sites']:
        assign(pc, [min(addresses),max(addresses)], source,
               conditions=prices['assumptions'])
        coverage[pc]['conditional_target_addresses'] = addresses
    remaining = set(inventory)-set(coverage)
    known = seen['explicit_indirect_or_block_write_inventory']
    polygon_owners = {r['pc']:name for name in ('WritePreviewPolygonSpan','StepPreviewPolygonRow') for r in known[name]}
    assert remaining == set(polygon_owners)
    polygon, source = report('PreviewPolygonWindowDomainInspection')
    assert remaining == set(polygon['pixel_store_sites'])
    for pc in remaining:
        assign(pc, polygon['pixel_address_domain_inclusive'], source,
               'conditional_window_domain', polygon['assumptions'])
        coverage[pc]['source'] = 'Source/D3D/'+polygon_owners[pc]+'.asm'
        coverage[pc]['not_excluded_outside_window_assumptions'] = True
    counts = dict(Counter(row['status'] for row in coverage.values()))
    assert counts == {'conditional_domain':63,'conditional_window_domain':34}
    return dict(passed=True, original_disk_sha256=digest, original_D3D_instructions_checked=4086,
                explicit_indirect_store_sites=97, coverage_counts=counts,
                target_bytes=sorted(TARGETS), sites=[coverage[pc] for pc in sorted(coverage)],
                reused_report_sha256=evidence, legacy_return_publication=publication,
                saved_proofs_reused_without_reexecuting_their_CPU_series=True,
                limitations=['Сводка локальных доказательств, не глобальное доказательство сохранности состояния',
                             'Условия каждого локального доказательства обязательны',
                             'Неявные записи стека, внешние помощники, IRQ и изменённый код не охвачены',
                             'Ценовые адреса ограничены допустимыми индексами и контрактами печати',
                             'Для 34 пиксельных записей требуется дополнительный контракт окна, вне него общий запрет не установлен',
                             'CPU, сборка и нативная игра в этой сводной проверке не исполняются'])


if __name__ == '__main__':
    result = inspect()
    path = ROOT/'Tools/Disasm/Reports/PreviewStateDirectWritersInspection.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({key:value for key,value in result.items() if key not in ('target_bytes','stores')}, ensure_ascii=False))
    indirect = inspect_indirect_domains()
    path = ROOT/'Tools/Disasm/Reports/PreviewStateIndirectWritersInspection.json'
    path.write_text(json.dumps(indirect, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(indirect['coverage_counts'], ensure_ascii=False))
