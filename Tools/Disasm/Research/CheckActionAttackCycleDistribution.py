"""Выбор ветвей State02/10 на числовых циклах Stream0, без исполнения детей.

Документация: ../../../Docs/ActionFoldedRandom.md#пороги-связанной-атаки-на-полных-циклах
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, get_registers, PC
from CheckMusicGateTicks import Memory
from InspectActionFoldedRandomGraph import successor
from CheckActionRecordByte11Roles import check_attack_threshold_domain


ROOT=Path(__file__).resolve().parents[3]


def check():
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    action=disk[entries[17]['offset']:entries[17]['offset']+entries[17]['length']]
    graph_bytes=(reports/'ActionFoldedRandomGraphInspection.json').read_bytes()
    verified_bytes=(reports/'ActionFoldedRandomGraphCyclesVerification.json').read_bytes()
    graph=json.loads(graph_bytes);verified=json.loads(verified_bytes)
    assert graph['passed'] and verified['passed']
    assert graph['original_ACTION_sha256']==sha256(action).hexdigest()
    assert verified['every_reported_numeric_cycle_edge_executed_by_original_Z80']
    verified_cycles={row['graph_cycle_id']:row for row in verified['cycles']}
    memory=Memory(flat_action());memory[0xA112]=memory[0xA114]=0
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    code={row['address']:row for group in json.loads(flow_bytes) if group['name']=='Action'
          for row in group['instructions']}
    # Проверка физических байтов обеих цепочек выбора до CALL детей.
    for pc,row in code.items():
        if not (0xF211<=pc<=0xF23C or 0xF3E3<=pc<0xF3F0):continue
        raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)]==raw==bytes(memory[pc:pc+len(raw)])
    assert code[0xF228]['operation']=='CP #5F' and code[0xF22A]['operation']=='JP C,#F0F8'
    assert code[0xF230]['operation']=='CP #09' and code[0xF238]['operation']=='AND A'
    cpu=Simulator(memory)
    cases=0;matrices=[]
    # Проверка H=0..255 при L=#F0, все пороги и оба входа, ClassCode=0, MissileDelay=0.
    for entry,attack in ((0xF211,0xF217),(0xF3E3,0xF3EA)):
        matrix=bytearray()
        for threshold in range(256):
            memory.recording=False;memory[0xA111]=threshold
            for high in range(256):
                cpu.registers[:]=get_registers(dict(PC=entry,SP=0xBFFE,IX=0xA100,HL=(high<<8)|0xF0),None,False)
                memory.writes=[];memory.recording=True
                for _ in range(24):
                    if cpu.registers[PC] in (attack,0xF23C,0xF0F8):break
                    cpu.run()
                else:raise AssertionError('Нет выхода из префикса выбора')
                memory.recording=False
                expected=attack if threshold>0xF0 else 0xF23C if high>=0x5F else 0xF0F8
                assert cpu.registers[PC]==expected and not memory.writes
                matrix.append(0 if expected==attack else 1 if expected==0xF23C else 2)
                cases+=1
        matrices.append(matrix)
    assert matrices[0]==matrices[1]
    # Повторное использование полной проверки порог/L, прежний фиксированный H=#5F дополнен новой серией выше.
    low_result=check_attack_threshold_domain()
    assert low_result['passed'] and low_result['all_threshold_and_low_byte_pairs']
    assert low_result['matrices_equal'] and low_result['fixture_H']==0x5F
    low_bytes=(reports/'ActionAttackThresholdDomainVerification.json').read_bytes()
    profiles=[]
    # Повторное восстановление всех колец, проверенных прежней CPU-моделью, без построения бассейнов 2^24.
    for cycle in graph['cycles']:
        prior=verified_cycles[cycle['cycle_id']]
        assert prior['original_ACTION_sha256']==sha256(action).hexdigest()
        state=cycle['minimum_state'];ring=[]
        for _ in range(cycle['period']):
            ring.append(state);state=successor(state)
        assert state==ring[0] and len(set(ring))==cycle['period']
        digest=sha256(b''.join(value.to_bytes(3,'little') for value in sorted(ring))).hexdigest()
        assert digest==cycle['sorted_states_sha256']==prior['cycle_sorted_states_sha256']
        histogram=Counter(value&255 for value in ring)
        assert [histogram[low] for low in range(256)]==cycle['low_byte_histogram']
        missile_words=sorted(value&65535 for value in ring if value&255==0xF0 and (value>>8)&255>=0x5F)
        rows=[]
        for threshold in range(256):
            linked=sum(histogram[low] for low in range(threshold))
            missile=len(missile_words) if threshold<=0xF0 else 0
            rows.append(dict(threshold=threshold,linked_attempts=linked,missile_attempts=missile,
                             common_tail=cycle['period']-linked-missile))
        profiles.append(dict(cycle_id=cycle['cycle_id'],period=cycle['period'],
            low_F0_words=sorted(value&65535 for value in ring if value&255==0xF0),
            low_F0_and_high_at_least_5F_words=missile_words,threshold_counts=rows))
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),graph_report_sha256=sha256(graph_bytes).hexdigest(),
        CPU_cycle_report_sha256=sha256(verified_bytes).hexdigest(),
        numeric_successor_source_sha256=sha256((Path(__file__).parent/'InspectActionFoldedRandomGraph.py').read_bytes()).hexdigest(),
        high_byte_CPU_profiles=cases,high_threshold_matrices_equal=True,
        low_byte_CPU_profiles=low_result['total_cases'],
        low_threshold_report_sha256=sha256(low_bytes).hexdigest(),
        low_threshold_checker_source_sha256=sha256((Path(__file__).parent/'CheckActionRecordByte11Roles.py').read_bytes()).hexdigest(),
        high_threshold_matrix_sha256=sha256(matrices[0]).hexdigest(),
        tested_ClassCode=0,tested_MissileDelay=0,cycle_profiles=profiles,
        counts_require_ClassCode_not_09_and_MissileDelay_zero=True,
        counts_cover_whole_cycle_once_not_actual_handler_sampling=True,
        shared_stream_interleaving_transients_reseeding_and_game_probabilities_proved=False,
        children_executed=False,full_state_entries_executed=False,IRQ_executed=False,
        assembly_executed=False,native_execution=False)
    (reports/'ActionAttackCycleDistributionVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,high_byte_CPU_profiles=cases,cycles=len(profiles))))
    return result


if __name__=='__main__':check()
