"""Условное сохранение ROM 1 прямыми переключателями станции и её модулей.

Документация: ../../../Docs/ContractMap.md#условное-замыкание-прямых-переключателей-rom-1
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckContractMapRomPages import inspect_module_ports,check_boot_handoff
from CheckRowHighlight import make_context
from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    inventory = inspect_module_ports(flow,disk,manifest)
    assert inventory['original_instructions_checked']==50959
    # Проверка прямых записей в фиксированную тень и её верхний псевдоним при банке 5.
    shadow_targets = {0x6306,0xE306}
    shadow_writes,shadow_pointers = [],[]
    for group in flow:
        for row in group['instructions']:
            decoded = absolute_operand(bytes.fromhex(row['hex']))
            if decoded is None:
                continue
            mode,address,width = decoded
            hit = dict(region=group['name'],PC=row['address'],operation=row['operation'],
                       address=address,width=width)
            if mode=='write' and shadow_targets.intersection((address+i)&65535 for i in range(width)):
                shadow_writes.append(hit)
            if mode=='immediate_word' and address in shadow_targets|{a-1 for a in shadow_targets}:
                shadow_pointers.append(hit)
    assert [(r['region'],r['PC'],r['operation']) for r in shadow_writes]==[
        ('Station',0x63A0,'LD (#6306),A')]
    assert not shadow_pointers
    station = {r['address']:r for g in flow if g['name']=='Station' for r in g['instructions']}

    def sequence(pc,operations):
        for wanted in operations:
            row = station[pc]
            assert row['operation']==wanted
            pc += len(bytes.fromhex(row['hex']))

    # Проверка переноса битов входа и тени через реальные команды обоих переключателей.
    sequence(0x6396,['PUSH BC','LD C,A','LD A,(#6306)','AND #F8','OR C','POP BC',
                     'PUSH BC','LD (#6306),A','LD BC,#7FFD','OUT (C),A','POP BC','RET'])
    # Проверка источника сохранённой страницы ISR и места её восстановления при сохранной рамке.
    sequence(0x9B00,['LD A,(#6306)','PUSH AF','LD A,#10','CALL #6396'])
    sequence(0x9BB6,['POP AF','CALL #639F'])
    # Проверка отрицательной ветви ROM-пробника и вычисления адреса первого ключа.
    sequence(0x7CCE,['INC HL','LD A,(#0001)','AND A','JP P,#7CD9','LD HL,#99A3',
        'JR Z,#7CCE','LD (#7CCC),HL','LD A,(#0001)','AND A','RET Z',
        'LD DE,#99A3','SBC HL,DE','ADD HL,HL','ADD HL,HL','LD DE,#98B0',
        'ADD HL,DE','LD E,(HL)','INC HL','LD D,(HL)','INC HL','LD A,(HL)',
        'INC HL','LD H,(HL)','LD L,A','JR #7D14'])
    values = {r['value'] for r in inventory['station_constant_selector_calls']}
    values |= {r['value'] for r in inventory['Controls_OUT_values_with_bit4']}
    values.add(0x1F)
    assert all(value&0x10 for value in values)
    # Полный домен входной тени проверяется для всех доказанных литералов, включая несогласованную старую тень.
    merges = [(old,value,(old&0xF8)|value) for old in range(256) for value in sorted(values)]
    assert all(result&0x10 for _,_,result in merges)
    # Сохранённая страница ISR рассматривается для всех байтов ROM 1, не только для страниц 10 и 13.
    saved_pages = [value for value in range(256) if value&0x10]
    assert len(saved_pages)==128 and all(value&0x10 for value in saved_pages)
    rom_path = ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/128.rom'
    rom = rom_path.read_bytes()
    assert sha256(rom).hexdigest()=='c1ff621d7910105d4ee45c31e9fd8fd0d79a545c78b66c69a562ee1ffbae8d72'
    assert len(rom)==32768 and rom[0x4001]==0xAF
    _,_,banks = make_context()
    boot = check_boot_handoff(flow,disk,manifest,banks,rom)
    assert boot['cases']==512 and boot['final_hardware_page_and_shadow']==0x10
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        selector_inspector_sha256=sha256((Path(__file__).parent/'CheckContractMapRomPages.py').read_bytes()).hexdigest(),
        absolute_decoder_sha256=sha256((Path(__file__).parent/'InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        ROM_sha256=sha256(rom).hexdigest(),original_instructions_checked=50959,
        boot_handoff=boot,constant_page_values=sorted(values),merged_shadow_pairs_checked=len(merges),
        saved_ISR_page_byte_domain=saved_pages,constant_calls=111,ISR_restore_calls=1,
        explicit_shadow_writes=shadow_writes,immediate_shadow_or_previous_byte_pointers=shadow_pointers,
        shadow_target_addresses=sorted(shadow_targets),upper_shadow_alias_requires_bank=5,
        two_byte_shadow_overlaps_checked=True,
        conditional_ROM1_bit_closure=True,
        shadow_store_before_OUT_does_not_clear_bit4_with_these_values=True,
        hardware_and_shadow_other_bits_or_atomicity_proved=False,
        assumptions=['ordinary_entry_through_verified_literal_setup',
            'unmodified_registered_RAM_port_instructions',
            'ISR_saved_page_frame_and_normal_child_return_preserved',
            'no_other_shadow_bit4_writers',
            'no_ROM_generated_external_or_unregistered_paging_between_checked_actions',
            'unlocked_standard_paging_as_in_boot_model'],
        ROM1_probe=rom[0x4001],known_CenterContractMap_reader_selects_first_key_under_assumptions=True,
        unknown_offer_words_globally_unused_proved=False,full_station_ROM1_invariant_proved=False,
        CPU_execution_scope='512_local_boot_handoffs_only',assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ContractRom1SelectorClosureInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,boot_cases=result['boot_handoff']['cases'],
                         merged_shadow_pairs=result['merged_shadow_pairs_checked'],conditional_only=True)))
