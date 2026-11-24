"""Выбор ближнего указателя и передача L копировщику, без доказательства источников ModelOffset.

Документация: ../../../Docs/ActionObjectStreamStorage.md#передача-индекса-копировщику
"""
from hashlib import sha256
import json
import argparse
from pathlib import Path

from CheckIntro import ROOT
from CheckActionParameterActivation import flat_action
from CheckMusic import Simulator, PC, SP
from skoolkit.simutils import A, B, C, D, H, L


def record_index_read(memory,simulator):
    """Исходное чтение записи через SP, без дальнейшей проекции и выделения узла."""
    r=simulator.registers;accepted=rejected=0
    geometries=((0,0,0),(0x7000,0,0),(0x9000,0,0),
                (0,0x7000,0),(0,0x9000,0),(0,0,0x7000),(0,0,0x9000))
    for slot in range(25):
        node=0xA100+64*slot
        for index in range(256):
            for geometry in geometries:
                memory[node:node+6]=list(b''.join(value.to_bytes(2,'little') for value in geometry))
                assert len(memory)==65536
                memory[node+6:node+10]=[index,index^255,0x12,0x34]
                memory[0x9B8E]=index^255
                r[H]=node>>8;r[L]=node&255;r[PC]=0xE0E4
                for step in range(48):
                    if r[PC] in (0xE12D,0xE0E2):break
                    simulator.opcodes[memory[r[PC]]]()
                else:raise AssertionError('Не достигнута граница чтения записи')
                if geometry==(0,0,0):
                    assert r[PC]==0xE12D and memory[0x9B8E]==index
                    assert r[SP]==node+8 and memory[node+0x1B]==0x80
                    assert r[H]==index^255 and r[L]==index
                    accepted+=1
                else:
                    assert r[PC]==0xE0E2 and memory[0x9B8E]==index^255
                    rejected+=1
    assert (accepted,rejected)==(6400,38400)
    return dict(profiles=accepted+rejected,accepted_zero_coordinates=accepted,
        rejected_coordinate_boundary_profiles=rejected,all_25_initial_record_slots=True,
        all_256_ModelOffset_values=True,source_offset=6,phase0_offset=7,
        destination=0x9B8E,accepted_index_preserved_exactly=True,
        rejected_records_leave_current_index_unchanged=True,view_X_high_marker_written=True,
        start=0xE0E4,accepted_stop=0xE12D,rejected_stop=0xE0E2,
        arbitrary_geometry_and_inactive_record_marker_not_exhausted=True,
        original_record_value_provenance_not_proved=True,projection_and_queue_not_executed=True)


def queue_header_roundtrip(memory,simulator,full_word=False):
    """Только существующий сериализатор и чтение заголовка, без сортировки и вывода."""
    r=simulator.registers;cases=0
    for offset in range(0,252,14):
        for word in range(65536 if full_word else 256):
            index=word>>8 if full_word else word
            mode=word&255 if full_word else (index*73+offset)&255
            node=0x8F00+offset
            initial=bytes((index+17*i)&255 for i in range(14))
            memory[node:node+14]=initial
            memory[0x9B8D:0x9B8F]=[mode,index]
            memory[0x9B12:0x9B15]=[0x11,0x22,0x33]
            memory[0xD9B6:0xD9B8]=[0x44,0x55]
            memory[0xD7C4:0xD7C6]=[0x66,0x77]
            r[A]=offset;r[H]=0x8F;r[L]=offset;r[B]=0x20;r[C]=0x88
            r[SP]=0xBFFE;r[PC]=0xE486
            for step in range(25):
                if r[PC]==0xE0E2:break
                simulator.opcodes[memory[r[PC]]]()
            else:raise AssertionError('Не завершилась запись узла')
            expected=initial[:3]+bytes((mode,index,0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88,0x20))
            assert bytes(memory[node:node+14])==expected
            assert r[SP]==node+3 and memory[0x9BA2]==offset+14
            # Подмена текущего заголовка исключает ложный успех за счёт сохранённой переменной.
            memory[0x9B8D:0x9B8F]=[mode^255,index^255]
            r[H]=0x8F;r[L]=offset;r[SP]=0xBFFE;r[PC]=0xE4B1
            for step in range(10):
                if r[PC]==0xE4BE:break
                simulator.opcodes[memory[r[PC]]]()
            else:raise AssertionError('Не прочитан заголовок узла')
            assert memory[0x9B8D:0x9B8F]==[mode,index]
            assert bytes(memory[node:node+14])==expected and r[SP]==node+5
            assert memory[0xBFFC:0xBFFE]==[offset,0x8F]
            cases+=1
    assert cases==18*(65536 if full_word else 256)
    return dict(profiles=cases,node_offsets=list(range(0,252,14)),all_ModelByteOffset_values=True,
        header_node_offset=3,ModelByteOffset_node_offset=4,header_preserved_exactly=True,
        poisoned_current_header_replaced_from_node=True,unknown_node_bytes_1_2_preserved=True,
        all_joint_header_word_values_not_exhausted=not full_word,
        all_ModeBits_ModelByteOffset_pairs_at_all_18_nodes=full_word,writer_entry=0xE486,writer_stop=0xE0E2,
        reader_entry=0xE4B1,reader_stop=0xE4BE,sorting_allocation_and_remaining_reader_not_executed=True)


def main():
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    copy_callers=[];checked=0;preparation=[];prefixes={};queue_code=[];record_code=[]
    for region in flow:
        for row in region['instructions']:
            relevant=region['name']=='Action' and 0xE1A0<=row['address']<0xE1B2
            prefix=region['name'] in {'Action','ThreeD'} and 0xD5C9<=row['address']<0xD5D0
            queue=region['name']=='Action' and (0xE486<=row['address']<0xE4A6 or 0xE4B1<=row['address']<0xE4BE)
            record=region['name']=='Action' and 0xE0E4<=row['address']<0xE12D
            if row['operation']=='CALL #AAE2':copy_callers.append((region['name'],row['address']))
            if relevant or prefix or queue or record:
                raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
                assert disk[offset:offset+len(raw)]==raw;checked+=1
                if relevant:preparation.append(row['operation'])
                if prefix:prefixes.setdefault(region['name'],[]).append(row['operation'])
                if queue:queue_code.append(row['operation'])
                if record:record_code.append(row['operation'])
    assert set(copy_callers)=={('Action',0xD5CD),('ThreeD',0xD5CD)}
    assert preparation==['LD A,D','AND A','JP M,#E0E2','CP #1F',
        'LD A,(#9B8E)','JP P,#E1B2','ADD A,#02','LD (#9B8E),A']
    assert set(prefixes)=={'Action','ThreeD'}
    assert all(rows==['LD A,(#9B8E)','LD L,A','CALL #AAE2'] for rows in prefixes.values())
    assert queue_code=='''ADD A,#0E|LD (#9BA2),A|LD L,A|LD SP,HL|PUSH BC|LD HL,(#D7C4)|PUSH HL|LD HL,(#D9B6)|PUSH HL|LD A,(#9B14)|PUSH AF|INC SP|LD HL,(#9B12)|PUSH HL|LD HL,(#9B8D)|PUSH HL|JP #E0E2|PUSH HL|LD (#E4D6),SP|INC L|INC L|INC L|LD SP,HL|POP HL|LD (#9B8D),HL'''.split('|')
    assert record_code=='''LD SP,HL|EX DE,HL|LD HL,#001B|ADD HL,DE|LD A,#80|LD (HL),A|EX DE,HL|EXX|POP HL|CP H|JR Z,#E0DD|LD (#9B8F),HL|LD A,H|AND A|JP P,#E0FD|NEG|CP #70|JR NC,#E0E2|LD (#AF48),HL|POP HL|LD (#9B91),HL|LD A,H|AND A|JP P,#E10F|NEG|CP #70|JR NC,#E0E2|LD (#AF56),HL|POP HL|LD (#9B93),HL|LD A,H|AND A|JP P,#E121|NEG|CP #70|JR NC,#E0E2|LD (#AF69),HL|POP HL|LD A,L|LD (#9B8E),A'''.split('|')
    memory=list(flat_action());simulator=Simulator(memory);r=simulator.registers
    accepted=skipped=odd_accepted=wrapped=0
    for depth in range(256):
        for index in range(256):
            memory[0x9B8E]=index;r[D]=depth;r[PC]=0xE1A0
            for step in range(9):
                if r[PC] in (0xE0E2,0xE1B2):break
                simulator.opcodes[memory[r[PC]]]()
            else:raise AssertionError('Не завершился выбор указателя модели')
            if depth&128:
                assert r[PC]==0xE0E2 and memory[0x9B8E]==index;skipped+=1
            else:
                expected=(index+2)&255 if depth<31 else index
                assert r[PC]==0xE1B2 and r[A]==expected and memory[0x9B8E]==expected
                assert expected&1==index&1
                accepted+=1;odd_accepted+=expected&1
                wrapped+=int(depth<31 and index>=254)
    # Проверка всех байтов при передаче в L, CALL выполняется, копировщик ещё не исполняется.
    for index in range(256):
        memory[0x9B8E]=index;r[PC]=0xD5C9
        r[SP]=0xBFFE
        for step in range(3):simulator.opcodes[memory[r[PC]]]()
        assert r[PC]==0xAAE2 and r[L]==index and memory[0x9B8E]==index
        assert r[SP]==0xBFFC and memory[0xBFFC:0xBFFE]==[0xD0,0xD5]
    record_proof=record_index_read(memory,simulator)
    queue_proof=queue_header_roundtrip(memory,simulator)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],original_instructions_checked=checked,
        registered_direct_copy_callers=[dict(region=name,pc=pc) for name,pc in copy_callers],
        depth_index_profiles=65536,accepted=accepted,skipped_negative_depth=skipped,
        accepted_odd_index_profiles=odd_accepted,wrapped_near_index_profiles=wrapped,
        index_transfer_profiles=256,parity_preserved=True,evenness_not_enforced=True,
        valid_near_selection_formula='(index+2)&255 if 0<=depth_high<31 else index',
        original_ModelOffset_writer_invariant_not_proved=True,queue_header_roundtrip=queue_proof,
        record_ModelOffset_read=record_proof,
        full_queue_roundtrip_not_executed=True,
        arbitrary_indirect_copy_entries_not_excluded=True,full_RAM_and_register_contract_not_checked=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'ObjectCopyIndexPreparationVerification.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Индекс: 44800 чтений записи, 65536 выборов, 4608 пар узла, 256 передач, чётность не проверяется.')


def check_full_header():
    """Полное слово заголовка на всех штатных позициях узла, без расширения границ исполнения."""
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    memory=list(flat_action());simulator=Simulator(memory);checked=[]
    for group in json.loads(flow_bytes):
        if group['name']!='Action':continue
        for row in group['instructions']:
            pc=row['address']
            if not (0xE486<=pc<0xE4A6 or 0xE4B1<=pc<0xE4BE):continue
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert bytes(memory[pc:pc+len(raw)])==disk[offset:offset+len(raw)]==raw
            checked.append(dict(PC=pc,hex=row['hex'],operation=row['operation']))
    assert len(checked)==25
    proof=queue_header_roundtrip(memory,simulator,full_word=True)
    result=dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),original_instructions=checked,
        queue_header_roundtrip=proof,full_RAM_and_register_contract_checked=False,
        full_queue_and_AY_and_rendering_executed=False,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (reports/'RenderHeaderQueueRoundtripVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('HeaderWord0: '+str(proof['profiles'])+' exact roundtrips, 18 nodes, all 65536 header words.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--full-header',action='store_true')
    args=parser.parse_args()
    if args.full_header:check_full_header()
    else:main()
