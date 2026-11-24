"""Условные локальные стековые области относительно тени страницы и один CALL-контрпример.

Документация: ../../../Docs/ContractMap.md#локальные-области-cpu-стека-и-тень-страницы
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectStationImplicitStackDomains import scope_digest
from CheckMusic import Simulator,get_registers,PC,SP

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_bytes = (reports/'StationImplicitStackDomainsInspection.json').read_bytes()
    parent = json.loads(parent_bytes)
    producer = Path(__file__).parent/'InspectStationImplicitStackDomains.py'
    assert parent['producer_sha256']==sha256(producer.read_bytes()).hexdigest()
    for filename,key in (('ControlFlow.json','control_flow_sha256'),('Functions.json','functions_sha256')):
        assert sha256((reports/filename).read_bytes()).hexdigest()==parent[key]
    coverage = json.loads((reports/'InterfaceFlagCoverageSummary.json').read_bytes())
    assert scope_digest(coverage)==parent['input_coverage_inventory_sha256']
    universe = {(g['region'],pc) for g in coverage['current_stack_positions_without_global_Flags_destination_exclusion']
                if g['kind']=='implicit_stack' for pc in g['PCs']}
    assert len(universe)==parent['implicit_stack_positions']==1195
    assert not parent['pending_function_scopes'] and parent['pending_positions']==0
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']==parent['original_disk_sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    flow = json.loads((reports/'ControlFlow.json').read_bytes())
    code = {(g['name'],r['address']):r for g in flow for r in g['instructions']}
    for key in universe:
        row = code[key]
        offset = entries[row['slot']]['offset']+row['offset']
        raw = bytes.fromhex(row['hex'])
        assert disk[offset:offset+len(raw)]==raw
    seen,relative_offsets,absolute_addresses = set(),set(),set()
    for scope in parent['complete_function_scopes']:
        for profile in scope['profiles']:
            for write in profile['own_write_sites']:
                seen.add((scope['region'],write['PC']))
                for domain in write['domains']:
                    assert domain['first']<=domain['last']
                    if domain['base']=='S':
                        relative_offsets.update(range(domain['first'],domain['last']+1))
                    else:
                        assert domain['base']=='absolute'
                        absolute_addresses.update(range(domain['first'],domain['last']+1))
    assert seen==universe
    assert (min(relative_offsets),max(relative_offsets))==(-24,11)
    assert (min(absolute_addresses),max(absolute_addresses))==(0x9C2B,0x9C42)
    assert not {0x6306,0xE306}&absolute_addresses
    # Консервативное условие на каждый независимый S исключает также верхний псевдоним при банке 5.
    lower,upper = 0x4000-min(relative_offsets),0xFFFF-max(relative_offsets)
    forbidden = {target-offset for target in (0x6306,0xE306) for offset in relative_offsets}
    safe = []
    first = None
    for value in range(lower,upper+2):
        good = value<=upper and value not in forbidden
        if good and first is None:
            first = value
        elif not good and first is not None:
            safe.append([first,value-1])
            first = None
    assert all(any(a<=value<=b for a,b in safe) for value in (0x5FFF,0x9C2B))
    assert not any(a<=0x6308<=b for a,b in safe)
    conservative = [[lower,0x6306-max(relative_offsets)-1],
        [0x6306-min(relative_offsets)+1,0xE306-max(relative_offsets)-1],
        [0xE306-min(relative_offsets)+1,upper]]
    assert all(any(a<=first<=last<=b for a,b in safe) for first,last in conservative)

    class Memory(list):
        recording = False

        def __setitem__(self,address,value):
            if self.recording:
                self.writes.append((address,value))
            return super().__setitem__(address,value)

    # Одиночный исходный CALL с подготовленным SP, тело получателя не исполняется.
    call = code['Station',0x7544]
    assert call['operation']=='CALL #C85E' and call['hex']=='cd5ec8'
    controls = []
    for initial_sp in (0x5FFF,0x9C2B,0x6308):
        memory = Memory([0]*65536)
        memory[0x7544:0x7547] = bytes.fromhex(call['hex'])
        memory[0x6306] = 0x13
        cpu = Simulator(memory)
        cpu.registers[:] = get_registers(dict(PC=0x7544,SP=initial_sp),None,False)
        memory.writes = []
        memory.recording = True
        cpu.run()
        memory.recording = False
        assert cpu.registers[PC]==0xC85E and cpu.registers[SP]==initial_sp-2
        assert sorted(memory.writes)==[(initial_sp-2,0x47),(initial_sp-1,0x75)]
        assert memory[0x6306]==(0x47 if initial_sp==0x6308 else 0x13)
        controls.append(dict(prepared_SP=initial_sp,PC_after=0xC85E,SP_after=initial_sp-2,
            writes_sorted=sorted(memory.writes),shadow_before=0x13,shadow_after=memory[0x6306]))
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_report_sha256=sha256(parent_bytes).hexdigest(),parent_producer_sha256=parent['producer_sha256'],
        original_disk_sha256=manifest['sha256'],control_flow_sha256=parent['control_flow_sha256'],
        functions_sha256=parent['functions_sha256'],own_implicit_stack_sites=1195,
        complete_function_scopes=len(parent['complete_function_scopes']),
        symbolic_relative_offset_envelope=[-24,11],absolute_address_envelope=[0x9C2B,0x9C42],
        sufficient_independent_entry_S_intervals=safe,upper_alias_requires_bank=5,
        relative_offset_union=sorted(relative_offsets),conservative_envelope_S_intervals=conservative,
        no_wrap_and_only_RAM_addresses_required=True,
        original_local_profile_preconditions_and_independent_roots_preserved=True,
        single_CALL_controls=controls,callee_or_entire_context_menu_not_executed=True,
        actual_game_entry_SP_values_or_call_depth_not_proved=True,
        global_page_shadow_stack_exclusion_proved=False,hardware_IRQ_pushes_not_proved=True,
        CPU_execution_scope='three_isolated_original_CALL_opcodes_only',
        assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/StationShadowStackDomainsInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,sites=1195,safe_S_intervals=result['sufficient_independent_entry_S_intervals'])))
