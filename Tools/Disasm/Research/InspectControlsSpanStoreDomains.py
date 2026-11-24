"""Адресные условия заливщиков Controls, отдельно от произвольного прямого входа.

Документация: ../../../Docs/ActionObjectRecords.md#писатели-заливки-строк-controls
"""
from hashlib import sha256
import json
from pathlib import Path
from CheckIntro import ROOT
from CheckControlsInteriorWriteBounds import derive_report


def inspect():
    folder=ROOT/'Tools/Disasm/Reports'
    flow_bytes=(folder/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    code={r['address']:r for g in flow if g['name']=='Controls' for r in g['instructions']}
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={r['slot']:r for r in manifest['entries']}
    for pc,r in code.items():
        if not 0xCEB5<=pc<0xCEF9:continue
        raw=bytes.fromhex(r['hex']);offset=entries[r['slot']]['offset']+r['offset']
        assert disk[offset:offset+len(raw)]==raw
    stores=[]
    for n in range(31):
        pc=0xCEB5+2*n
        assert code[pc]['operation']=='DEC L'
        assert code[pc+1]['operation']=='LD (HL),A'
        stores.append(pc+1)
    assert code[0xCEF3]['operation']=='POP HL'
    assert code[0xCEF4]['operation']=='LD A,(#D18B)'
    assert code[0xCEF7]['operation']=='AND A' and code[0xCEF8]['operation']=='RET'
    # До POP HL старший адрес не меняется, проверяем всю младшую часть и все допустимые страницы.
    checks=0;union=set()
    for high in range(0x80,0x8C):
        for low in range(256):
            for step in range(1,32):
                address=(high<<8)|((low-step)&255)
                assert 0x8000<=address<0x8C00
                union.add(address);checks+=1
    assert checks==95232 and union==set(range(0x8000,0x8C00))
    # Прямой произвольный вход не исключён, первый DEC/LD может записать настоящее поле массива.
    assert (0xA119&0xFF00)|((0xA119-1)&255)==0xA118
    interior=derive_report()
    assert interior['passed'] and interior['all_start_row_and_count_pairs_both_directions']==49152
    assert len(interior['domains']['own_raster_store_pcs'])==30
    assert interior['raster_address_minimum']==0x8001 and interior['raster_address_maximum']==0x8BFE
    domains={pc:dict(range_end_exclusive=[0x8000,0x8C00],
        proof_family='fixed_H_backward_byte_fill',initial_H_between_80_and_8B_required=True,
        original_selected_pair_entry_and_unmodified_code_required=True,
        disjoint_saved_HL_and_return_frame_and_no_IRQ_required=True,
        all_callers_produce_raster_H_proved=False,arbitrary_direct_HL_excluded=False)
        for pc in stores}
    domains.update({pc:dict(range_end_exclusive=[0x8000,0x8C00],
        proof_family='prepared_interior_rows',valid_wrapper_or_direction_entry_required=True,
        initial_y_between_0_and_95_required=True,count_is_byte_including_zero=True,
        original_code_and_disjoint_six_byte_stack_frame_and_no_IRQ_required=True,
        all_game_callers_satisfy_preconditions_proved=False)
        for pc in interior['domains']['own_raster_store_pcs']})
    assert len(domains)==61
    return dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        helper_source_sha256=sha256((Path(__file__).parent/'CheckControlsInteriorWriteBounds.py').read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),store_domains=domains,
        backward_fill_store_sites=31,interior_row_store_sites=30,
        backward_fill_byte_address_cases=checks,backward_fill_distinct_addresses=len(union),
        backward_fill_even_entry_addresses=list(range(0xCEB7,0xCEF3,4)),
        backward_fill31_conditional_direct_entry=0xCEB5,
        arbitrary_H_counterexample=dict(entry=0xCEB5,HL=0xA119,A=0x80,first_write_PC=0xCEB6,
            destination=0xA118,value=0x80,mathematical_prefix_control_not_CPU_execution=True),
        interior_rows_proof=interior,
        CPU_executed=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    r=inspect()
    (ROOT/'Tools/Disasm/Reports/ControlsSpanStoreDomainsInspection.json').write_text(
        json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:r[k] for k in ('backward_fill_store_sites','interior_row_store_sites','backward_fill_byte_address_cases')}))
