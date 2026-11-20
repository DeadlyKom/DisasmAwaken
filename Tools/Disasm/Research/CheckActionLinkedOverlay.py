"""E804, полные словарные срезы и все пары R/порог, реальные дети до внешнего RET."""
from collections import Counter
import json,random,sys
from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks,flat_action
from CheckMusic import Simulator,get_registers
from ReferenceActionLogRatio import LOG,EXP
from ReferenceActionLinkedOverlay import LinkedOverlayMachine
sys.path.insert(0,str(ROOT/'Tools/Disasm'))
from InspectZ80 import decoder


def profiles():
    for r in range(256):
        for limit in range(256):yield (0,0,0xFFFF,0,0,0xFFFF),r,limit,0,'all_R_and_thresholds'
    for axis in range(6):
        for word in range(65536):
            values=[0,0,256,0,0,256];values[axis]=word
            yield values,word&255,74,0,'all_six_word_slices'
    randomizer=random.Random(0xE804)
    for serial in range(4096):
        yield tuple(randomizer.randrange(65536) for _ in range(6)),serial&255,serial*73&255,serial%4,'mixed_and_link_modes'


def check_player_cost_event():
    """Составная проверка события PLAYER, два исходных участка с отдельными рамками.

    Документация ../../../Docs/ActionLinkedOverlay.md#проверка-писателя-и-потребителя-события-player
    """
    from hashlib import sha256
    from CheckMusicGateTicks import Memory
    from skoolkit.simutils import A, F, PC, SP

    flat = flat_action()
    counts = Counter()
    seen_r = set()
    for slot in range(25):
        # Все R одного слота и четыре граничных профиля каждого другого индекса.
        for initial_r in range(256) if slot == 0 else (0, 73, 128, 255):
            memory = Memory(flat)
            record = 0xA100 + 64 * slot
            memory[record + 11] = 26
            memory[record + 26:record + 32] = [0, 0, 0, 0, 255, 255]
            memory[0xA78C] = 0
            memory[0xBFFE:0xC000] = [255, 63]
            cpu = Simulator(memory)
            cpu.registers[:] = get_registers({'PC': 0xE804, 'SP': 0xBFFE,
                'IX': record, 'IY': 0x5C3A}, None, False)
            cpu.registers[15] = initial_r
            read_r = None
            for _ in range(256):
                pc = cpu.registers[PC]
                if pc == 0x3FFF:
                    break
                if pc == 0xE822:
                    read_r = cpu.registers[A]
                assert pc != 0xE85C, 'Растеризатор не должен вызываться при двух отрицательных глубинах'
                cpu.run()
            else:
                raise AssertionError(('Не достигнут возврат писателя', slot, initial_r))
            assert read_r is not None and cpu.registers[SP] == 0xC000
            assert cpu.registers[F] & 1 == 0
            enabled = read_r >= flat[0xE823]
            assert memory[0xA78C] == int(enabled)
            assert memory[0xA78B] == (slot if enabled else flat[0xA78B])
            if slot == 0:
                seen_r.add(read_r)
            counts['producer_calls'] += 1
            counts['producer_event_writes'] += int(enabled)
            # Каждый потребитель получает копию памяти после реального писателя, флаг не подставляется отдельно.
            for missing in range(8):
                cost = next((3 - index for index in range(3) if not missing & (1 << index)), 4)
                for first in sorted({0, cost - 1, cost, cost + 1, 46}):
                    consumer = Memory(memory)
                    consumer[0xA794], consumer[0xA966] = first, 0
                    for index in range(3):
                        consumer[0x9C1C + index] = 255 if missing & (1 << index) else 0
                    before_cursor = consumer[0xECA9] | consumer[0xECAA] << 8
                    child = Simulator(consumer)
                    child.registers[:] = get_registers({'PC': 0xA8EB, 'SP': 0xBFFE}, None, False)
                    failure = enabled and first < cost
                    target = 0x6054 if failure else 0xA97E
                    for _ in range(128):
                        if child.registers[PC] == target:
                            break
                        assert child.registers[PC] not in (0x6054, 0xA97E)
                        child.run()
                    else:
                        raise AssertionError(('Не достигнут выход потребителя', slot, initial_r, missing, first))
                    assert child.registers[SP] == 0xBFFE
                    assert consumer[0xA78C] == 0 and consumer[0xA78B] == memory[0xA78B]
                    assert consumer[0xA794] == (first - cost if enabled and not failure else first)
                    cursor = consumer[0xECA9] | consumer[0xECAA] << 8
                    assert cursor == (0xEF22 if enabled else before_cursor)
                    counts['consumer_segments'] += 1
                    counts['noise_exit_selected'] += int(failure)
    assert seen_r == set(range(256))
    result = dict(passed=True, counts=dict(counts), original_Action_sha256=sha256(bytes(flat)).hexdigest(),
        ordinary_record_indices=list(range(25)), full_read_R_domain_at_index_0=True,
        other_indices_initial_R=[0, 73, 128, 255], producer_entry=0xE804, producer_return=0x3FFF,
        consumer_entry=0xA8EB, consumer_success_stop=0xA97E, consumer_failure_stop=0x6054,
        initial_LinkedIndex=26, initial_PanelEvents=0, both_depths_negative=True,
        original_LinkRLimit=flat[0xE823], all_eight_equipment_presence_masks=True,
        event_from_actual_producer_memory=True, actual_children_before_depth_return_executed=True,
        segmented_execution=True, separate_consumer_register_frame=True,
        full_game_call_chain_proved=False, rasterizer_executed=False, noise_loader_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionLinkedOverlayPlayerCostVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def check_natural_player_cost():
    """Состояние 10 в UpdateObjects до событийной ветви того же кадра.

    Документация ../../../Docs/ActionLinkedOverlay.md#непрерывный-путь-атаки-player-в-кадре
    """
    from CheckControlsTextQueue import base_memory
    from CheckEffects import memory_image
    from CheckScreenUpdate import PortTrace
    from skoolkit.simutils import A, PC, SP

    flat = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, start in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = bytes(flat[start:start + 0x4000])
    banks[1][:] = bytes(base_memory()[0xC000:])
    banks[3][:] = bytes(memory_image()[0xC000:])
    assert flat[0xEF70:0xEF72] == [0xC8, 0xF3]
    profiles = []

    class QuietPorts(PortTrace):
        def read_port(self, registers, port, offset=0):
            if port & 0xC002 == 0xC000:
                return self.ay[self.outfffd] if self.outfffd < 16 else 255
            return 255

    for slot in range(25):
        for missing in range(8):
            cost = next((3 - index for index in range(3) if not missing & (1 << index)), 4)
            for first in sorted({cost - 1, cost, cost + 1, 46}):
                memory = RecordedBanks(banks=[bank.copy() for bank in banks], out7ffd=16)
                for index in range(25):
                    pointer = 0xA100 + 64 * index
                    for field in range(64):
                        memory[pointer + field] = 0
                    memory[pointer + 1] = 128
                record = 0xA100 + 64 * slot
                # Связь с PLAYER и состояние 10, таймер не истекает, глубина исключает растеризацию.
                memory[record + 1] = 0
                memory[record + 5] = 0x10
                memory[record + 10], memory[record + 11] = 0x10, 0x1A
                memory[record + 17], memory[record + 20] = 255, 3
                memory[record + 30], memory[record + 31] = 255, 255
                memory[0xA78C], memory[0xA794], memory[0xA966] = 0, first, 0
                memory[0x635C], memory[0x635D] = 0, 0
                for index in range(3):
                    memory[0x9C1C + index] = 255 if missing & (1 << index) else 0
                memory[0xBFFE], memory[0xBFFF] = 255, 63
                cpu = Simulator(memory)
                cpu.set_tracer(QuietPorts(cpu))
                cpu.registers[:] = get_registers({'PC': 0xA8C8, 'SP': 0xBFFE,
                    'IY': 0x5C3A}, None, False)
                cpu.registers[15] = 128
                failure = first < cost
                target = 0x6054 if failure else 0xA97E
                calls, read_r = [], None
                for steps in range(100000):
                    pc = cpu.registers[PC]
                    if pc == target:
                        break
                    if pc in (0xF3C8, 0xE804, 0xE826, 0xE832):
                        assert memory.o7ffd & 7 == 0
                        calls.append(pc)
                    if pc == 0xE822 and memory.o7ffd & 7 == 0:
                        read_r = cpu.registers[A]
                    if pc == 0xA8EB:
                        assert memory[0xA78C] == 1 and memory[0xA78B] == slot
                        calls.append(pc)
                    assert pc not in (0x6054, 0xA97E, 0x3FFF)
                    cpu.run()
                else:
                    raise AssertionError(('Не достигнут событийный выход', slot, missing, first,
                        hex(cpu.registers[PC])))
                assert calls == [0xF3C8, 0xE804, 0xE826, 0xE832, 0xA8EB], (slot, calls)
                assert read_r is not None and read_r >= flat[0xE823]
                assert cpu.registers[SP] == 0xBFFE and memory[0xA78C] == 0
                assert memory[0xA794] == (first if failure else first - cost)
                assert memory[0xECA9] | memory[0xECAA] << 8 == 0xEF22
                profiles.append(dict(slot=slot, missing_equipment_mask=missing,
                    first_before=first, cost=cost, read_R=read_r,
                    first_after=memory[0xA794], stop=target, CPU_steps=steps))
    result = dict(passed=True, profiles=profiles, total_cases=len(profiles),
        start=0xA8C8, stops=[0xA97E, 0x6054], initial_StateCode=0x10,
        initial_PhaseMoveTimer=3, initial_Unknown11=255, initial_LinkedIndex=26,
        initial_R=128, original_LinkRLimit=flat[0xE823],
        original_CONTROL_bank1_loaded=True, original_VOXAL_bank3_loaded=True,
        original_State10_dispatch_executed=True, remaining_UpdateObjects_executed=True,
        pointer_and_event_not_replaced_between_producer_and_consumer=True,
        PC_SP_not_replaced_after_start=True, AY_reads_register_latch=True,
        other_input_ports_return_FF=True, segmented_execution=False,
        full_UpdateFrame_entry_and_tail_executed=False, fixture_reachability_proved=False,
        rasterizer_executed=False, noise_loader_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionNaturalPlayerCostVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


def main():
    flat=flat_action();flat[0x9100:0x9200]=[v&255 for v in LOG];flat[0x9200:0x9300]=[v>>8 for v in LOG];flat[0x9300:0x9400]=EXP
    banks=[bytearray([0xA0+i]*0x4000) for i in range(8)]
    banks[5],banks[2],banks[0]=bytearray(flat[0x4000:0x8000]),bytearray(flat[0x8000:0xC000]),bytearray(flat[0xC000:])
    memory=RecordedBanks(banks=banks,out7ffd=16);baseline=[bytearray(b) for b in banks];simulator=Simulator(memory)
    ops={i.address:dict(operation=i.operation,hex=i.bytes.hex()) for i in decoder(flat).disassemble(0xC07A,0xC477,'h')}
    counts=Counter();paths=Counter();depth=0;r_cases=0
    for values,r,limit,mode,profile in profiles():
        serial=counts.total();memory.recording=False
        for page in (0,2,5):memory.banks[page][:]=baseline[page]
        ix=0xA100;pointer=0xA100 if mode==3 else 0xA140;stack=0xBFFE
        for base,words in ((ix,values[:3]),(pointer,values[3:])):
            for k,word in enumerate(words):memory[base+26+2*k],memory[base+27+2*k]=word&255,word>>8
        memory[ix+11]=26 if mode==2 else 1
        if mode==1:memory[pointer+27]=128
        memory[0xE796],memory[0xE797]=pointer&255,pointer>>8;memory[0xE823]=limit
        memory[stack],memory[stack+1]=255,63
        initial=get_registers({'PC':0xE804,'SP':stack,'AF':serial&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,
            '^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'IX':ix,'IY':0x5C3A},None,False)
        initial[14],initial[15],initial[26],initial[27]=serial&255,r,serial&1,serial%3
        model=LinkedOverlayMachine(memory.banks,initial);model.linked_overlay(ops)
        simulator.registers[:]=initial;memory.writes=[];memory.recording=True
        for _ in range(30000):
            if simulator.registers[24]==0x3FFF:break
            simulator.run()
        else:raise AssertionError(('нет возврата',serial,values,model.path))
        memory.recording=False;compared=[i for i in (*range(25),26,27) if i!=15 or not model.rendered]
        assert all(model.r[i]==simulator.registers[i] for i in compared),(serial,values,r,limit,mode,model.path,[(i,model.r[i],simulator.registers[i]) for i in compared if model.r[i]!=simulator.registers[i]])
        assert memory.banks==model.banks and Counter(memory.writes)==Counter(model.writes),(serial,'RAM',model.path)
        for page,offset,_ in memory.writes:
            if page==2 and stack-40<=offset+0x8000<stack:depth=max(depth,stack-offset-0x8000)
        counts[profile]+=1;paths.update(model.path);r_cases+=int(not model.rendered)
        if counts.total()%65536==0:print(str(counts.total())+' linked overlay cases passed',flush=True)
    assert counts.total()==462848 and all(paths['overflow_'+str(i)] for i in range(3)),(counts,paths)
    result=dict(passed=True,total_cases=counts.total(),profiles=dict(counts),paths=dict(paths),
        all_256_R_by_256_thresholds=True,all_six_word_domains_on_slices=True,
        actual_linked_vector_projection_clipping_and_raster_children_executed=True,
        exact_registers_except_R_on_renderer=True,exact_R_on_nonrenderer_cases=r_cases,
        full_eight_bank_ram_and_write_multiplicity_compared=True,maximum_observed_additional_stack_bytes=depth,
        original_unbalanced_EXX_on_linked_marker_preserved=True,renderer_R_proved=False,
        complete_input_product_exhausted=False,assembly_executed=False,irq_executed=False,native_execution=False)
    path=ROOT/'Tools/Disasm/Reports/ActionLinkedOverlayVerification.json'
    temporary=path.with_suffix('.json.tmp');temporary.write_text(json.dumps(result,indent=2)+'\n','utf-8');temporary.replace(path)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
