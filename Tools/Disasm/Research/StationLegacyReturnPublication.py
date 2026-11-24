"""Публикация двух сохранённых RET и проверка неизменности прежних реестров.

Документация: ../../../Docs/PassivePanelHovers.md#подключение-двух-сохранённых-ret
"""
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[3]
PREVIOUS_FLOW_SHA256='284cf26f8481221dec118021dabf8fa0292cfcac9f9a95365f375b811fe574a3'
PREVIOUS_FUNCTIONS_SHA256='4910a0ac342484ed22106b95584364e0a7b3af9018f79c762f53bcdc2ff66f24'
FUNCTIONS = [{'region': 'Station',
  'name': 'ReturnLegacyMissionAction',
  'address': 43650,
  'slot': 4,
  'offset': 19074,
  'end_offset': 19075,
  'description': 'Сохранённый обычный возврат после действия панели контракта',
  'semantic_status': 'described',
  'path': 'Source/Station/ReturnLegacyMissionAction.asm'},
 {'region': 'Station',
  'name': 'ReturnLegacyMissionSelection',
  'address': 43651,
  'slot': 4,
  'offset': 19075,
  'end_offset': 19076,
  'description': 'Сохранённый возврат архивной проверки селектора панели контракта',
  'semantic_status': 'described',
  'path': 'Source/Station/ReturnLegacyMissionSelection.asm'}]
CONTRACTS = {('Station', 43650): (['нет регистровых параметров, исходный RET и два байта обычного CPU-возврата доступны',
                       'стек содержит требуемую цель, IRQ и NMI не вмешиваются в проверяемый возврат'],
                      ["HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, I, IFF и IM сохраняются",
                       'PC получает исходное слово со стека, SP равен входному SP+2 по модулю 65536',
                       'память, экран, страницы и порты не меняются'],
                      ['R, SP и PC по обычному возврату'],
                      ['архивный WMISS2 содержит этот RET перед выходом F_S5',
                       'штатный вход текущей игры не установлен, отсутствие всех косвенных входов не '
                       'доказано',
                       'инструкция даёт один M1, младшие семь битов R увеличиваются на 1 по модулю 128, бит '
                       '7 сохраняется',
                       'исходные адреса и байты сохранены, штатная достижимость не заявляется']),
 ('Station', 43651): (['нет регистровых параметров, исходный RET и два байта обычного CPU-возврата доступны',
                       'стек содержит требуемую цель, IRQ и NMI не вмешиваются в проверяемый возврат'],
                      ["HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, I, IFF и IM сохраняются",
                       'PC получает исходное слово со стека, SP равен входному SP+2 по модулю 65536',
                       'память, экран, страницы и порты не меняются'],
                      ['R, SP и PC по обычному возврату'],
                      ['архивное имя F_S5 относится к этому второму RET, текущая проверка направлена на AA81',
                       'штатный вход текущей игры не установлен, отсутствие всех косвенных входов не '
                       'доказано',
                       'инструкция даёт один M1, младшие семь битов R увеличиваются на 1 по модулю 128, бит '
                       '7 сохраняется',
                       'исходные адреса и байты сохранены, штатная достижимость не заявляется'])}

def digest(value):
    return sha256((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8')).hexdigest()


def inspect_delta():
    reports=ROOT/'Tools/Disasm/Reports'
    functions_bytes=(reports/'Functions.json').read_bytes()
    functions=json.loads(functions_bytes)
    for function in FUNCTIONS:
        assert functions.count(function)==1
    old_functions=[row for row in functions if row not in FUNCTIONS]
    assert digest(old_functions)==PREVIOUS_FUNCTIONS_SHA256
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    old_flow=json.loads(flow_bytes)
    station=next(row for row in old_flow if row['name']=='Station')
    addresses={row['address'] for row in FUNCTIONS}
    decoded=[row for row in station['instructions'] if row['address'] in addresses]
    assert decoded==[dict(address=row['address'],operation='RET',hex='c9',slot=4,offset=row['offset']) for row in FUNCTIONS]
    assert all(station['roots'].count(address)==1 for address in addresses)
    station['instructions']=[row for row in station['instructions'] if row not in decoded]
    station['roots']=[address for address in station['roots'] if address not in addresses]
    station['instruction_count']-=2
    station['code_bytes']-=2
    station['classified_fraction']=station['code_bytes']/station['total_bytes']
    assert digest(old_flow)==PREVIOUS_FLOW_SHA256
    # Удаление только объявленной дельты восстанавливает прежний реестр байт в байт.
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry=next(row for row in manifest['entries'] if row['slot']==4)
    original=disk[entry['offset']+0x4A82:entry['offset']+0x4A84]
    assert original==b'\xC9\xC9'
    sources={}
    for function in FUNCTIONS:
        path=ROOT/function['path']
        lines=[line.split(';',1)[0].strip() for line in path.read_text('utf-8').splitlines()]
        instructions=[line for line in lines if line and not line.lower().startswith(('module ','endmodule'))]
        assert instructions==['Entry:          RET']
        sources[function['path']]=sha256(path.read_bytes()).hexdigest()
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        functions_sha256=sha256(functions_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        previous_functions_sha256=PREVIOUS_FUNCTIONS_SHA256,
        previous_control_flow_sha256=PREVIOUS_FLOW_SHA256,
        previous_full_registries_reconstructed_byte_identically=True,
        only_added_two_Station_RET_rows_and_analysis_roots=True,
        previous_D3D_region_unchanged=True,source_sha256=sources,
        original_disk_sha256=sha256(disk).hexdigest(),
        source_map_sha256=sha256((reports/'SourceMap.json').read_bytes()).hexdigest(),
        original_pair_hex=original.hex(),normal_game_entry_proved=False,
        assembly_executed=False)


def verify_refresh_counter():
    from ProbeShipPreviewCallbacks import Fixture, make_context
    from skoolkit.simutils import R, SP
    _,_,base=make_context()
    fixture=Fixture(base)
    banks=[bytes(bank) for bank in fixture.memory.banks]
    cases=0
    for function in FUNCTIONS:
        for refresh in range(256):
            for af in (0,65535):
                registers=fixture.sim.registers
                registers[:]=fixture.initial
                registers[0],registers[1]=af>>8,af&255
                registers[R]=refresh
                fixture.sim.run(function['address'],0x3FFF)
                assert registers[R]==(refresh&128)|((refresh+1)&127)
                assert registers[:2]==[af>>8,af&255]
                assert registers[SP]==0x8000
                assert registers[2:12]==fixture.initial[2:12]
                assert registers[16:24]==fixture.initial[16:24]
                cases+=1
    assert [bytes(bank) for bank in fixture.memory.banks]==banks
    assert not fixture.trace.writes
    return dict(cases=cases,all_256_initial_R_values=True,
        AF_profiles=[0,65535],bit7_preserved=True,low7_increment_one_mod128=True,
        full_AF_R_cartesian_product_tested=False,IRQ_or_NMI_executed=False)
