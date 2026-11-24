"""State07 в полном UpdateObjects, ../../../Docs/ActionTimedDecayState.md#счётчик-в-полном-обходе-списка."""
# Совместный участок: ../../../Docs/ActionTimedDecayState.md#непрерывный-участок-с-обновлением-эффектов
from hashlib import sha256
import json

from CheckActionParameterActivation import ROOT, RecordedBanks, flat_action
from CheckControlsTextQueue import base_memory
from CheckStationFlightCycle import payload
from CheckMusic import Simulator, get_registers
from CheckScreenUpdate import PortTrace
from ReferenceActionLogRatio import LOG, EXP
from ReferenceActionRecordUpdate import RecordUpdate


def main(*, created=False, frame_prefix=False, finish_effect=False, render_setup=False, verify_raster=False, verify_projection=False, verify_transform=False):
    assert not frame_prefix or created
    assert not finish_effect or frame_prefix
    assert not render_setup or finish_effect
    assert not verify_raster or render_setup
    assert not verify_projection or verify_raster
    assert not verify_transform or verify_projection
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    # Проверка исходных загружаемых данных до подготовки состояния списка.
    for slot in ((17,20,21,24) if created else (17,24)):
        entry=next(row for row in manifest['entries'] if row['slot']==slot)
        assert payload(slot)==disk[entry['offset']:entry['offset']+entry['length']]
    flat=flat_action()
    flat[0x9100:0x9200]=[v&255 for v in LOG]
    flat[0x9200:0x9300]=[v>>8 for v in LOG]
    flat[0x9300:0x9400]=EXP
    banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    for bank,start in ((5,0x4000),(2,0x8000),(0,0xC000)):
        banks[bank][:]=bytes(flat[start:start+0x4000])
    banks[1]=bytearray(base_memory()[0xC000:])
    if created:
        from CheckEffects import memory_image
        banks[3]=bytearray(memory_image()[0xC000:])
    model=payload(24);banks[4][:len(model)]=model
    memory=RecordedBanks(banks=banks,out7ffd=16)
    # Один активный объект в исходном слоте, остальные слоты свободны, физический ограничитель сохранён.
    for address in range(0xA100,0xA740,64):
        memory[address],memory[address+1]=0,128
    memory[0xA740],memory[0xA741]=128,128
    ix=0xA100
    for offset in range(64):memory[ix+offset]=0
    for offset,value in {1:1,7:3,8:5,9:9,10:6 if created else 7,15:3,16:255,
                         17:0 if created else 18,18:3,34:255,36:128}.items():
        memory[ix+offset]=value
    if created:
        for address in range(0xA795,0xA82C):memory[address]=0
        memory[0xA82C]=128
        memory[0x6D39],memory[0x6D3D]=0,0
    cpu=Simulator(memory);profiles=[];update_checks=0
    setup=None
    if render_setup:
        # Исходный поворот базиса и девять писателей коэффициентов, без подстановки их результата.
        memory[0xBFFE],memory[0xBFFF]=255,63
        cpu.registers[:]=get_registers({'PC':0xE047,'SP':0xBFFE,'IY':0x5C3A},None,False)
        trace=PortTrace(cpu);cpu.set_tracer(trace)
        for steps in range(100000):
            if cpu.registers[24]==0xE0C0:break
            cpu.run()
        else:raise AssertionError('Не завершена подготовка базиса')
        assert cpu.registers[12]==0xBFFE and memory.o7ffd==16
        setup=dict(entry=0xE047,stop=0xE0C0,instructions=steps,ports=trace.writes,
            coefficients=[memory[a] for a in (0xCB3E,0xCB54,0xCB6F,0xCB8B,0xCBA1,0xCBBC,0xCBD8,0xCBEE,0xCC09)])
        # Отдельный подготовленный профиль положения, коэффициенты после исходного кода не меняются.
        for offset,value in ((0,0),(1,0),(4,0),(5,16)):memory[ix+offset]=value
    parent_end=19 if created else 18
    total=27 if finish_effect else parent_end
    # Полные повторные обходы сохраняют RAM, положение объекта и изменяемые операнды.
    for frame in range(1,total+1):
        assert (memory[ix+1]==128)==(frame>parent_end),('Состояние доступности родителя',frame)
        memory[0xBFFE],memory[0xBFFF]=255,63
        cpu.registers[:]=get_registers({'PC':0xA8C8 if frame_prefix else 0xF729,'SP':0xBFFE,'IY':0x5C3A},None,False)
        trace=PortTrace(cpu);cpu.set_tracer(trace)
        handlers=[];reference=None;steps=0;frame_calls=[];effect_renders=0;disabled_snapshot=None;effect_checks=[];zero_branches=[]
        raster_expected=None;raster_return=None;raster_cases=[];pending_raster=None
        projection_expected=None;projection_cases=[]
        transform_expected=None;transform_cases=[]
        for steps in range(100000):
            pc=cpu.registers[24]
            if pc==(0xA8D8 if frame_prefix else 0x3FFF):break
            if frame_prefix and pc in (0xA8C8,0xA8CF,0xA8D2,0xA8D5):frame_calls.append(pc)
            if verify_transform and pc==0xAF43 and cpu.registers[10]*256+cpu.registers[11]==0x6DD1:
                from ReferenceActionPatchedVector import evaluate
                assert transform_expected is None and memory.o7ffd&7==0
                def word(address):return memory[address]+256*memory[address+1]
                vector=[word(a) for a in (0xAF48,0xAF56,0xAF69)]
                coefficients=[memory[a] for a in (0xCB3E,0xCB54,0xCB6F,0xCB8B,0xCBA1,0xCBBC,0xCBD8,0xCBEE,0xCC09)]
                outputs=(0xD9B6,0xD7C4,0xD7A2)
                result=evaluate(vector,[coefficients[i:i+3] for i in (0,3,6)],[word(a) for a in outputs])
                banks=[bytearray(bank) for bank in memory.banks]
                writes=[(2,0xAFF1&0x3FFF,cpu.registers[9]),(2,0xAFF2&0x3FFF,cpu.registers[8])]
                for row in result['performed']:
                    address=outputs[row];value=result['outputs'][row]
                    writes.extend(((0,address&0x3FFF,value&255),(0,(address+1)&0x3FFF,value>>8)))
                for bank,offset,value in writes:banks[bank][offset]=value
                transform_expected=dict(result=result,banks=banks,writes=writes,initial_R=cpu.registers[15])
                memory.writes=[];memory.recording=True
            if pc==0xFA3A and memory.o7ffd&7==3:effect_renders+=1
            if verify_projection and pc==0xFA3A and memory.o7ffd&7==3:
                from CheckVoxelEffectDrawEntry import project, signed_quarter
                assert projection_expected is None
                r=cpu.registers
                horizontal,vertical,depth=r[6]*256+r[7],r[4]*256+r[5],r[2]*256+r[3]
                mode,offsets=r[0],r[22]*256+r[23]
                assert 0<=mode<=6
                doubled=offsets*2&65535
                opposite=((-(doubled>>8)&255)<<8)|(-(doubled&255)&255)
                first=project(horizontal,vertical,depth,opposite,1<<(mode+3))
                second=project(horizontal,vertical,depth,doubled,1<<(mode+3))
                assert first is not None and second is not None
                dx,dy=((b-a)&65535 for a,b in zip(first,second))
                assert 0<dx<1024 and 0<dy<1024
                projection_expected=dict(horizontal=horizontal,vertical=vertical,depth=depth,mode=mode,
                    offsets=offsets,first_corner=first,second_corner=second,
                    clip_words=[signed_quarter(first[0]),signed_quarter(first[1]),dx>>2,dy>>2,
                        (doubled&255)>>1,(doubled>>8)>>1,r[20]*256+r[21]])
            if verify_raster and pc==0xEC7F and memory.o7ffd&7==3:
                from CheckVoxelSpriteSampleRaster import raster
                assert raster_expected is None
                r=cpu.registers
                def signed_word(high,low):
                    value=high*256+low
                    return value-65536 if value&32768 else value
                x,y=signed_word(r[6],r[7]),signed_word(r[4],r[5])
                width,height,source_width,source_height=r[3],r[2],r[23],r[22]
                pointer=r[20]*256+r[21]
                if verify_projection:
                    assert projection_expected is not None
                    assert [r[6]*256+r[7],r[4]*256+r[5],width,height,source_width,source_height,pointer]==projection_expected['clip_words']
                    projection_cases.append(projection_expected)
                    projection_expected=None
                stride=16 if source_width<=16 else 32
                assert 0xC000<=pointer and pointer+stride*source_height<=0x10000
                resource=bytes(memory[pointer:pointer+stride*source_height])
                background=bytearray(memory.banks[2][:0xC00])
                raster_expected=raster(background,[0]*0xC000+list(memory.banks[3]),resource,
                    x,y,width,height,source_width,source_height)
                raster_return=memory[r[12]]+256*memory[r[12]+1]
                pending_raster=dict(x=x,y=y,width=width,height=height,source_width=source_width,
                    source_height=source_height,source=pointer,return_pc=raster_return,
                    changed_bytes=sum(a!=b for a,b in zip(background,raster_expected)))
            if raster_expected is not None and pc==raster_return:
                assert bytes(memory.banks[2][:0xC00])==bytes(raster_expected)
                raster_cases.append(pending_raster)
                raster_expected=None;raster_return=None;pending_raster=None
            if pc==0x6DD1:
                if verify_transform:
                    from collections import Counter
                    from ReferenceControlsPointRespawn import refresh
                    assert transform_expected is not None
                    t=transform_expected;r=cpu.registers;result=t['result']
                    memory.recording=False
                    assert memory.banks==t['banks'] and Counter(memory.writes)==Counter(t['writes'])
                    assert r[0:2]==list(result['af']) and r[16:18]==list(result['alternate_af'])
                    assert r[4]*256+r[5]==result['de'] and r[6]*256+r[7]==result['hl']
                    assert r[15]==refresh(t['initial_R'],result['refresh_m1'])
                    transform_cases.append(dict(outputs=result['outputs'],overflow=result['overflow'],
                        performed=result['performed'],refresh_m1=result['refresh_m1'],writes=len(t['writes'])))
                    transform_expected=None
                depth=memory[0xD7A2]+256*memory[0xD7A3]
                flags=cpu.registers[1]
                reason='overflow' if flags&4 else 'negative_depth' if depth&32768 else 'zero_depth' if depth==0 else 'admitted'
                coefficients=[memory[a] for a in (0xCB3E,0xCB54,0xCB6F,0xCB8B,0xCBA1,0xCBBC,0xCBD8,0xCBEE,0xCC09)]
                inputs=[memory[a]+256*memory[a+1] for a in (0xAF48,0xAF56,0xAF69)]
                effect_checks.append(dict(depth=depth,flags=flags,reason=reason,
                    coefficients=coefficients,input_words=inputs))
            if finish_effect and frame==27 and pc==0x6D38:
                disabled_snapshot=[bytes(bank) for bank in memory.banks]
                memory.writes=[];memory.recording=True
            if frame_prefix and pc==0xA8CB:
                assert cpu.registers[12]==0xBFFE and cpu.registers[8]*256+cpu.registers[9]==0xA740
                if frame==1:
                    assert memory[0xA79C]==26 and memory[0x6D39]==1 and memory[0x6D3D]==26
            if pc==0xF85D and memory.o7ffd&7==0:handlers.append(cpu.registers[6]*256+cpu.registers[7])
            if 0xE5A0<=pc<=0xE5A4 and memory.o7ffd&7==0:
                reference=RecordUpdate(memory.banks,cpu.registers).run(pc)
            if pc==0xF863 and memory.o7ffd&7==0:
                assert reference is not None
                if memory.banks!=reference.banks:
                    differences=[dict(bank=bank,offset=offset,actual=actual,expected=expected)
                        for bank in range(8)
                        for offset,(actual,expected) in enumerate(zip(memory.banks[bank],reference.banks[bank]))
                        if actual!=expected]
                    raise AssertionError(dict(frame=frame,out7ffd=memory.o7ffd,reference_path=list(reference.path),
                        differences=differences[:24],total_differences=len(differences)))
                update_checks+=1
            zero_taken=bool(cpu.registers[1]&64) if pc==0x6DE2 else None
            cpu.run()
            if zero_taken is not None:
                assert cpu.registers[24]==(0x6D4C if zero_taken else 0x6DE5)
                zero_branches.append(dict(taken=zero_taken,next_pc=cpu.registers[24]))
        else:raise AssertionError('Нет возврата полного UpdateObjects')
        memory.recording=False
        assert raster_expected is None
        assert projection_expected is None
        assert transform_expected is None
        if finish_effect and frame==27:
            assert disabled_snapshot==[bytes(bank) for bank in memory.banks]
            assert not memory.writes
        assert handlers==([] if frame>parent_end else [0xF6EC if created and frame==1 else 0xF66A])
        assert cpu.registers[12]==(0xBFFE if frame_prefix else 0xC000)
        if frame_prefix:
            assert frame_calls==[0xA8C8,0xA8CF,0xA8D2,0xA8D5]
            assert memory[0xA79C]==max(26-frame,0) and memory[0x6D3D]==max(26-frame,0)
            assert memory[0x6D39]==int(frame<26)
        else:assert cpu.registers[8]*256+cpu.registers[9]==0xA740
        assert memory[ix+17]==max(parent_end-frame,0)
        assert memory[ix+10]==7
        assert (memory[ix+1]==128)==(frame>=parent_end)
        if created and frame==1:
            if not frame_prefix:assert memory[0xA79C]==26 and memory[0x6D39]==1 and memory[0x6D3D]==26
            assert (0x7FFD,19) in trace.writes
        profiles.append(dict(frame=frame,counter=memory[ix+17],instructions=steps,
            components=list(bytes(memory[ix:ix+6])),ports=trace.writes,
            frame_calls=frame_calls,effect_state=memory[0xA79C],effect_frames=memory[0x6D3D],
            effects_enabled=memory[0x6D39],effect_render_calls=effect_renders,
            effect_resume_checks=effect_checks,
            effect_zero_depth_branches=zero_branches,
            independent_raster_cases=raster_cases,
            independent_projection_cases=projection_cases,
            independent_transform_cases=transform_cases,
            component_reference_path=list(reference.path) if reference is not None else []))
    assert update_checks==parent_end and memory[ix+24]==255
    raster_count=sum(len(profile['independent_raster_cases']) for profile in profiles)
    if verify_raster:
        assert raster_count==26
        assert any(case['changed_bytes'] for profile in profiles for case in profile['independent_raster_cases'])
    projection_count=sum(len(profile['independent_projection_cases']) for profile in profiles)
    if verify_projection:assert projection_count==26
    transform_count=sum(len(profile['independent_transform_cases']) for profile in profiles)
    if verify_transform:assert transform_count==26
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],profiles=profiles,
        full_UpdateObjects_calls=total,component_update_bank_checks=update_checks,
        original_OBJECT3D_and_CONTROL_loaded=True,reference_LOG_EXP_tables_prepared=True,
        RAM_not_reset_between_calls=True,external_registers_and_frame_prepared=True,
        prepared_single_active_class3_State07=not created,
        prepared_single_active_class3_State06=created,
        actual_State06_creator_in_UpdateObjects=created,
        visual_effect_updates_executed=frame_prefix,
        intermediate_scaled_vector_and_body_motion_executed=frame_prefix,
        continuous_entry=0xA8C8 if frame_prefix else 0xF729,
        continuous_stop=0xA8D8 if frame_prefix else 0x3FFF,
        continued_until_effect_disabled=finish_effect,parent_release_pass=parent_end,
        original_render_setup=setup,prepared_positive_component2=render_setup,
        independent_raster_comparison=verify_raster,
        independently_compared_raster_calls=raster_count,
        independently_compared_projection_calls=projection_count,
        independently_compared_transform_calls=transform_count,
        raster_bytes_compared=3072*raster_count,
        disabled_effect_pass_RAM_and_writes_checked=finish_effect,
        all_game_frame_phases_executed=False,
        full_handler_register_and_write_contract_compared=False,
        assembly_executed=False,IRQ_executed=False,native_execution=False)
    name='ActionCreatedDecayListCycleVerification.json' if created else 'ActionDecayListCycleVerification.json'
    if frame_prefix:name='ActionCreatedDecayFramePrefixVerification.json'
    if finish_effect:name='ActionCreatedDecayEffectLifetimeVerification.json'
    if render_setup:name='ActionCreatedDecayPreparedBasisVerification.json'
    if verify_raster:name='ActionCreatedDecayRasterVerification.json'
    if verify_projection:name='ActionCreatedDecayProjectionRasterVerification.json'
    if verify_transform:name='ActionCreatedDecayTransformProjectionRasterVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'{total} полных UpdateObjects, создание State07={created}, кадровый участок={frame_prefix}, {update_checks} сравнений банков')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--created',action='store_true')
    parser.add_argument('--frame-prefix',action='store_true')
    parser.add_argument('--finish-effect',action='store_true')
    parser.add_argument('--render-setup',action='store_true')
    parser.add_argument('--verify-raster',action='store_true')
    parser.add_argument('--verify-projection',action='store_true')
    parser.add_argument('--verify-transform',action='store_true')
    args=parser.parse_args()
    main(created=args.created,frame_prefix=args.frame_prefix,finish_effect=args.finish_effect,render_setup=args.render_setup,verify_raster=args.verify_raster,verify_projection=args.verify_projection,verify_transform=args.verify_transform)
