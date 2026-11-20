"""Прямые обращения к знаковому слову скорости в пяти полётных областях.

Документация: ../../../Docs/ActionPanelPhysicalData.md#реестр-прямых-обращений-к-слову-скорости
"""
from hashlib import sha256
import json
import re
from CheckIntro import ROOT


ROLES={
    ('Action',0x66A7):'модуль знакового слова для шестой шкалы',
    ('Action',0x6E77):'масштабирование компоненты движения C20',
    ('Action',0x6E8A):'масштабирование компоненты движения C21',
    ('Action',0x6E9D):'масштабирование компоненты движения C22',
    ('Action',0x6EB3):'исходное слово шага около нуля',
    ('Action',0x6ED5):'условная запись результата шага около нуля',
    ('Action',0x6F0A):'исходное слово разворота скорости',
    ('Action',0x6F19):'запись результата разворота скорости',
    ('Action',0x6F6E):'сброс скорости после завершения ускорения',
    ('Action',0x768B):'чтение для кандидата увеличения на 8',
    ('Action',0x769A):'условная запись увеличенного слова',
    ('Action',0x76AE):'чтение для кандидата уменьшения на 8',
    ('Action',0x76BE):'условная запись уменьшенного слова',
    ('Controls',0xE299):'арифметический сдвиг на 2 и младший байт приращения фона радара',
}


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes();flow=json.loads(flow_bytes)
    functions=json.loads((reports/'Functions.json').read_bytes())
    rows=[];checked=0
    for region in flow:
        if region['name'] not in {'Action','ActionBoot','Controls','ThreeD','Voxel'}:continue
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw;checked+=1
            if not re.search(r'\(#A78[EF]\)|\(#A790\)',row['operation']):continue
            key=(region['name'],row['address']);assert key in ROLES
            assert re.fullmatch(r'LD (?:HL|DE),\(#A78F\)|LD \(#A78F\),HL',row['operation'])
            function=next(item for item in functions if item['slot']==row['slot']
                and item['offset']<=row['offset']<item['end_offset'])
            rows.append(dict(region=region['name'],pc=row['address'],operation=row['operation'],
                direction='write' if row['operation'].startswith('LD (#') else 'read',
                role=ROLES[key],source=function['path']))
    assert {(row['region'],row['pc']) for row in rows}==set(ROLES)
    assert sum(row['direction']=='read' for row in rows)==9
    original=int.from_bytes(disk[entries[17]['offset']+0x478F:entries[17]['offset']+0x4791],'little')
    assert original==0x14
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_instructions_checked=checked,initial_word=original,physical_address=0xA78F,
        structure='FPanelSignedWord.Value',direct_accesses=rows,word_reads=9,word_writes=5,
        adjacent_literal_word_overlap_candidates_found=False,indirect_accesses_exhausted=False,
        known_indirect_high_byte_reader=dict(pc=0x6494,IX=0xA780,address=0xA790,
            role='старший байт как беззнаковый родительский масштаб выброса груза либо мины',
            proof='Tools/Disasm/Reports/ActionArchivedPlayerPanelVerification.json'),
        physical_speed_unit_proved=False,no_global_flag_byte_interpretation_assigned=True,
        code_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ActionSpeedWordRolesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Скорость: 9 прямых чтений, 5 записей, исходное слово #0014, физическая единица не установлена.')


if __name__=='__main__':main()
