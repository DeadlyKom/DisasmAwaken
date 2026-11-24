"""Поздний отказ наведения формирует SAVEX и передаётся настоящему TR-DOS ROM.

Документация: ../../../Docs/SaveSlots.md#поздний-номер-40-и-чтение-каталога
Нормализация: ../../../Docs/SecondaryPointOrder.md#layout-из-каталога-после-провального-чтения-save
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

from CheckSaveSlotDosRom import prepare_slot, run_slot, model_rom_context, MODES, DISK
from CheckRowHighlight import make_context
from CheckScreenUpdate import PortTrace, put
from CheckMusic import PC, SP, get_registers

ROOT = Path(__file__).resolve().parents[3]


def check(*, continue_map=False, normalize_order=False):
    basic,dos,sysvars = model_rom_context(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    _,_,banks = make_context()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = bytearray(DISK)
    assert sha256(disk).hexdigest() == manifest['sha256']
    station = next(e for e in manifest['entries'] if e['slot']==4)
    block = disk[station['offset']+0x383B:station['offset']+0x3A3B]
    mode = MODES[1]
    entry,_,draw,key,hover,_,command = mode
    assert command==5 and hover==0x7512
    cpu,ports = prepare_slot(banks,sysvars,mode,0xFF,disk,block)
    memory = cpu.memory
    record = 0xF0FD+16*key
    put(memory,0x8500,(key,0))
    put(memory,0x8600,bytes(768))
    put(memory,0x6307,(32,3))
    memory[0x6306],memory[0x6548],memory[0x9B16] = 0x10,0xA5,0x5A
    if normalize_order:
        # Подготовка допустимого начального курсора B до наведения и дискового действия.
        put(memory,0x6309,(0x3D,0x99))
    cpu.set_tracer(PortTrace(cpu))
    cpu.registers[:] = get_registers(dict(PC=0x750B,SP=0x7FFE,HL=0x1357,
        DE=0x247A,BC=0x36C9,AF=0x5A5D,IX=record,IY=0x5C3A),None,False)
    put(memory,0x7FFE,(0xFF,0x3F))
    def run_to(address):
        # Проверка достижения контрольной точки ограничена числом исходных инструкций.
        for _ in range(30000):
            if cpu.registers[PC]==address:
                return
            cpu.run()
        raise AssertionError(('hover_instruction_limit',hex(address),hex(cpu.registers[PC])))

    run_to(0xA364)
    assert cpu.registers[PC]==0xA364
    # Позднее движение устройства моделируется изменением координаты между двумя проверками.
    memory[0x6308] = 43
    run_to(0x3FFF)
    assert memory[hover]==40 and cpu.registers[SP]==0x8000
    assert bytes(memory[0x983B:0x9A3B])==block
    # Подготовлена отдельная внешняя рамка действия, полученный номер больше не присваивается.
    put(memory,0x7FFE,(0xFF,0x3F))
    cpu.registers[:] = get_registers(dict(PC=entry,SP=0x7FFE,HL=draw,DE=key,
                                        AF=0x0100,IX=record,IY=0x1357,I=0x80),None,False)
    cpu.set_tracer(ports)
    run_slot(cpu,basic,dos)
    assert bytes(memory[0x7530:0x7539])==b'SAVEX   s'
    assert [number for number,_ in cpu.dos_calls]==[10,8,5]
    assert cpu.dos_calls[1]==(8,255)
    assert ports.attempts[-2:]==[(0,1),(0,2)] and not ports.written_sectors
    assert bytes(memory[0x983B:0x9A3B])==disk[:512]
    assert bytes(disk)==DISK and cpu.registers[PC]==0x3FFF
    result = dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],basic_rom_sha256=sha256(basic).hexdigest(),
        dos_rom_sha256=sha256(dos).hexdigest(),
        hover_initial=255,first_PointerY=3,late_PointerY=43,hover_result=40,
        filename='SAVEX   s',dos_calls=cpu.dos_calls,transfer_requests=cpu.transfer_requests,
        actual_read_sectors=ports.attempts[-2:],state_equals_original_first_512_disk_bytes=True,
        final_MouseOption=memory[0x99AE],final_map_codes=bytes(memory[0x99A3:0x99AF]).hex(),
        same_RAM_and_CPU_used=True,hover_result_not_replaced_before_action=True,
        geometry_owner_late_pointer_and_external_action_frame_prepared=True,
        full_event_dispatcher_hardware_mouse_change_or_IRQ_delivery_proved=False,
        TRDOS_calls_substituted=False,disk_image_or_game_sources_modified=False,
        assembly_executed=False,native_execution=False)
    if continue_map or normalize_order:
        # Проверка оригинального банка карты до локальных продолжений после чтения.
        memory.out7ffd(0x11)
        map_file = next(e for e in manifest['entries'] if e['slot']==7)
        assert bytes(memory[0xC000:0xC000+map_file['length']])==disk[
            map_file['offset']:map_file['offset']+map_file['length']]
        cpu.set_tracer(PortTrace(cpu))
    if continue_map:
        # Проверка исходного цикла карты после чтения, без замены загруженных кодов и ключей.
        cpu.registers[:] = get_registers(dict(PC=0xC0F9,SP=0x7FFE),None,False)
        calls = []
        for steps in range(30000):
            pc = cpu.registers[PC]
            if pc==0xC124:
                break
            if pc==0xC231:
                calls.append(cpu.registers[8]*256+cpu.registers[9])
            cpu.run()
        else:
            raise AssertionError(('map_instruction_limit',hex(cpu.registers[PC])))
        assert calls==[0x997B]
        assert cpu.registers[8]*256+cpu.registers[9]==0x9983
        assert cpu.registers[6]*256+cpu.registers[7]==0x99A6
        assert cpu.registers[SP]==0x7FFE
        assert bytes(memory[0x983B:0x9A3B])==disk[:512]
        result['map_continuation'] = dict(entry=0xC0F9,stop=0xC124,
            instructions=steps,marker_key_addresses=calls,stop_code_address=0x99A5,
            stop_code=memory[0x99A5],final_IX=0x9983,final_HL=0x99A6,
            loaded_512_bytes_preserved=True,map_bank_and_local_register_frame_prepared=True,
            map_file_bytes_checked_against_original_disk=True,
            complete_map_opening_or_scene_proved=False,bitmap_result_compared=False)
    if normalize_order:
        # Подсчёт ожидаемого результата по фактически загруженным байтам, до работы нормализатора.
        before = bytes(memory[0x983B:0x9A3B])
        initial_layout = memory[0x9970]
        initial_cursor = memory[0x6309]+256*memory[0x630A]
        assert initial_cursor==0x993D and initial_layout==0x54,(hex(initial_cursor),hex(initial_layout))
        count,first_bytes = 0,[]
        for index in range(1000):
            address = 0x993D+5*index
            value = memory[address]
            first_bytes.append((address,value))
            if 0x7F<=value<=0xFE:
                break
            if value!=0xFF:
                count += 1
        else:
            raise AssertionError('order_reference_scan_limit')
        expected = bytearray(before)
        expected[0x9970-0x983B] = (initial_layout&0xF0)|count
        for index in range(count):
            expected[0x9971-0x983B+index] = (5*index)&255
        # Проверка полного возврата оригинального нормализатора, курсор и записи не задаются заново.
        put(memory,0x7FFE,(0xFF,0x3F))
        cpu.registers[:] = get_registers(dict(PC=0xC9FB,SP=0x7FFE),None,False)
        run_to(0x3FFF)
        assert cpu.registers[SP]==0x8000
        assert bytes(memory[0x983B:0x9A3B])==bytes(expected)
        assert memory[0x6309]+256*memory[0x630A]==initial_cursor
        assert count==8 and memory[0x9970]==0x58
        result['order_normalization'] = dict(entry=0xC9FB,stop=0x3FFF,
            initial_cursor=initial_cursor,final_cursor=initial_cursor,initial_Layout=initial_layout,
            final_Layout=memory[0x9970],count=count,examined_first_bytes=first_bytes,
            all_512_state_bytes_compared=True,loaded_points_and_Layout_not_reassigned=True,
            valid_cursor_prepared_before_hover_and_DOS=True,cursor_not_reassigned_after_DOS=True,
            high_bit_6_preserved=True,local_CPU_frame_and_map_bank_prepared=True,
            original_map_file_bytes_checked=True,full_map_opening_or_IRQ_execution_proved=False)
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--continue-map',action='store_true')
    modes.add_argument('--normalize-order',action='store_true')
    args = parser.parse_args()
    result = check(continue_map=args.continue_map,normalize_order=args.normalize_order)
    name = ('LateSlotHoverDosReadOrderVerification.json' if args.normalize_order else
            'LateSlotHoverDosReadMapVerification.json' if args.continue_map else 'LateSlotHoverDosReadVerification.json')
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,hover=result['hover_result'],filename=result['filename'],
                         state_equals_directory=True)))
