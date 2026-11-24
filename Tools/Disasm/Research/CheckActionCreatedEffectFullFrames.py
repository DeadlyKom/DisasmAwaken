"""Созданный малый эффект в полном полётном кадре, с подменённым TR-DOS.

Документация: ../../../Docs/ActionTimedDecayState.md#созданный-эффект-в-полных-полётных-кадрах
Адресный контекст: ../../../Docs/UnclassifiedRanges.md#вызов-fa3a-и-промежуток-другого-банка
"""
from hashlib import sha256
import json

from TraceFlight import ROOT, PC, main as trace


def main(*, verify_raster=False, natural_request=False):
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    # Сверка физического неизвестного диапазона, адрес CALL совпадает численно только в другом банке.
    action_entry=next(row for row in manifest['entries'] if row['slot']==17)
    gap_path='Source/Resources/17_ACTION/Unclassified9A28_9A60.bin'
    gap=(ROOT/gap_path).read_bytes()
    assert gap==disk[action_entry['offset']+0x9A28:action_entry['offset']+0x9A60]==bytes(56)
    # CALL перенесён вместе с ResumeVisualEffect, файловое #105B исполняется по #6E1E.
    assert disk[action_entry['offset']+0x105B:action_entry['offset']+0x105E]==bytes.fromhex('CD 3A FA')
    snapshots=[];prepared=False;render_calls=0;created_effect=None;creation_frame=None;state06_writers=[];r_gates=[]
    raster_pending=None;raster_cases=[];timed_entries=[];linked_changes=[];previous_pc=None;previous_link=None
    effect_calls=[];effect_call_pending=None

    def observe(frame,memory,registers):
        nonlocal prepared,render_calls,created_effect,raster_pending,creation_frame,previous_pc,previous_link
        nonlocal effect_call_pending
        pc=registers[PC]
        if effect_call_pending is not None:
            # Проверка фактического входа CALL в VOXAL банка 3 и адреса возврата на CPU-стеке.
            assert pc==0xFA3A and memory.o7ffd&7==3
            sp=registers[12]
            assert memory[sp]+256*memory[(sp+1)&65535]==0x6E21
            effect_calls.append(effect_call_pending)
            effect_call_pending=None
        if pc==0x6E1E:
            # Проверка исходного CALL, числовое совпадение с промежутком ACTION не меняет контекст банка.
            assert bytes(memory[pc+i] for i in range(3))==bytes.fromhex('CD 3A FA')
            assert memory.o7ffd&7==3
            effect_call_pending=dict(frame=frame,caller_pc=pc,target_pc=0xFA3A,physical_bank=3,return_pc=0x6E21)
        if natural_request and prepared and memory[0xA10B]!=previous_link:
            linked_changes.append(dict(frame=frame,writer_pc=previous_pc,before=previous_link,after=memory[0xA10B]))
        previous_pc=pc
        previous_link=memory[0xA10B]
        current_ix=registers[8]*256+registers[9]
        if natural_request and current_ix==0xA100 and memory.o7ffd&7==0:
            if pc in (0xF0A5,0xF19A,0xF2E1):state06_writers.append(dict(frame=frame,pc=pc))
            if pc==0xF18A:r_gates.append(dict(frame=frame,read_R=registers[0],reserve=memory[0xA113]))
            if pc==0x62B5:timed_entries.append(dict(frame=frame,state=memory[0xA10A],linked_index=memory[0xA10B]))
        if pc==0xFA3A and memory.o7ffd&7==3:render_calls+=1
        if verify_raster and pc==0xEC7F and memory.o7ffd&7==3:
            from CheckVoxelSpriteSampleRaster import raster
            assert raster_pending is None
            r=registers
            def signed(high,low):
                value=high*256+low
                return value-65536 if value&32768 else value
            x,y=signed(r[6],r[7]),signed(r[4],r[5])
            width,height,sw,sh=r[3],r[2],r[23],r[22]
            pointer=r[20]*256+r[21];stride=16 if sw<=16 else 32
            assert 0xC000<=pointer and pointer+stride*sh<=0x10000
            resource=bytes(memory[pointer+i] for i in range(stride*sh))
            background=bytearray(memory.banks[2][:0xC00])
            expected=raster(background,[0]*0xC000+list(memory.banks[3]),resource,x,y,width,height,sw,sh)
            raster_pending=dict(expected=expected,return_pc=memory[r[12]]+256*memory[r[12]+1],
                summary=dict(frame=frame,x=x,y=y,width=width,height=height,source=pointer,
                    source_width=sw,source_height=sh,changed_bytes=sum(a!=b for a,b in zip(background,expected))))
        if raster_pending is not None and pc==raster_pending['return_pc']:
            assert bytes(memory.banks[2][:0xC00])==bytes(raster_pending['expected'])
            raster_cases.append(raster_pending['summary'])
            raster_pending=None
        if pc==0xA8CB and created_effect is None and memory[0xA10A]==7 and memory[0xA111]==18:
            candidates=[p for p in range(0xA795,0xA825,18) if memory[p+7]==26]
            assert len(candidates)==1
            created_effect=candidates[0]
            creation_frame=frame
        if pc!=0xA85E:return
        if not prepared:
            assert frame==0 and memory.o7ffd&7==0 and memory[0xA101]==128
            # Одна явно подготовленная запись в существующем свободном слоте, остальное состояние создано загрузчиком.
            for offset in range(64):memory[0xA100+offset]=0
            for offset,value in {5:16,7:3,8:5,9:9,10:2 if natural_request else 6,
                                 11:26 if natural_request else 0,15:3,16:255,18:3,34:255,36:128}.items():
                memory[0xA100+offset]=value
            prepared=True
            previous_link=memory[0xA10B]
        else:
            snapshots.append(dict(completed_frame=frame,parent_state=memory[0xA10A],
                parent_counter=memory[0xA111],parent_reuse=memory[0xA118],
                parent_component0=[memory[0xA100],memory[0xA101]],
                effect_state=memory[created_effect+7] if created_effect is not None else None,frames=memory[0x6D3D],
                enabled=memory[0x6D39],cumulative_renderer_calls=render_calls))

    entries=65 if natural_request else 28
    flight=trace(['--verify-flight-cycle','--frames',str(entries)],save_reports=False,
                 instruction_observer=observe,instruction_limit=4000000)
    assert prepared and flight['complete_frame_returns']==entries-1 and len(snapshots)==entries-1
    assert creation_frame is not None, dict(state06_writers=state06_writers,r_gates=r_gates,
        initial_frames=snapshots[:6],last_frame=snapshots[-1])
    timeline=snapshots[creation_frame-1:]
    assert len(timeline)>=27
    assert [p['parent_counter'] for p in timeline]==[max(18-i,0) for i in range(len(timeline))]
    assert [p['effect_state'] for p in timeline]==[max(25-i,0) for i in range(len(timeline))]
    assert timeline[18]['parent_component0']==[0,128] and timeline[18]['parent_reuse']==255
    assert timeline[25]['enabled']==timeline[26]['enabled']==0
    assert render_calls==26 and len(effect_calls)==render_calls and effect_call_pending is None
    if natural_request:
        # Проверка исходного писателя State06 и фактически прочитанного R, без подмены случайного допуска.
        assert creation_frame==19 and state06_writers==[dict(frame=18,pc=0xF19A)]
        assert [g['frame'] for g in r_gates]==list(range(1,19))
        assert all(g['read_R']<0x64 for g in r_gates[:-1])
        assert r_gates[-1]==dict(frame=18,read_R=0x7F,reserve=18)
        assert not timed_entries and not linked_changes
        assert [p['parent_state'] for p in snapshots[:18]]==[2]*17+[6]
        assert all(p['effect_state'] is None for p in snapshots[:18])
    assert raster_pending is None
    if verify_raster:
        assert len(raster_cases)==render_calls and len(raster_cases)>=26 and any(case['changed_bytes'] for case in raster_cases)
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],snapshots=snapshots,
        complete_frame_returns=entries-1,created_effect=created_effect,renderer_calls=render_calls,
        creation_frame=creation_frame,state06_writers=state06_writers,r_gates=r_gates,
        timed_entries=timed_entries,linked_changes=linked_changes,
        effect_call_contexts=effect_calls,
        numeric_call_alias=dict(resource=gap_path,file_offset=0x9A28,length=56,
            runtime_start=0xFA28,physical_bank=0,resource_sha256=sha256(gap).hexdigest(),
            CALL_file_offset=0x105B,CALL_runtime_pc=0x6E1E,
            original_disk_bytes_matched=True,observed_CALL_targets_resource_bank=False,
            other_indirect_accesses_excluded=False,range_semantic_role_proved=False),
        initial_action_start_executed=True,one_State06_record_prepared_after_startup=not natural_request,
        one_linked_State02_record_prepared_after_startup=natural_request,R_not_modified_by_observer=True,
        frame_procedures_not_stubbed=True,TR_DOS_stubbed=True,native_execution=False,
        flight_cycle_checks=flight,
        independent_sprite_raster_comparison=verify_raster,raster_cases=raster_cases,
        independently_compared_raster_bytes=3072*len(raster_cases),
        full_independent_frame_bitmap_or_register_or_write_comparison=False,assembly_executed=False)
    name='ActionCreatedEffectFullFramesRasterVerification.json' if verify_raster else 'ActionCreatedEffectFullFramesVerification.json'
    if natural_request:name='ActionNaturalState06FullFramesVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{entries-1} полных кадров, создание эффекта на кадре {creation_frame}, State06 от исходного писателя={natural_request}')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--verify-raster',action='store_true')
    parser.add_argument('--natural-request',action='store_true',help='Подготовить State02 с LinkedIndex=#1A вместо начального State06')
    args=parser.parse_args()
    main(verify_raster=args.verify_raster,natural_request=args.natural_request)
