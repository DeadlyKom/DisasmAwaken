"""Селектор сообщения в четырёх исходных фрагментах переноса и станционном читателе.

Документация: ../../../Docs/ActionNewsOrdersAndJumpCost.md#селектор-сообщения-при-обратном-переносе
"""
from hashlib import sha256
import json
import sys

from CheckIntro import ROOT
from CheckMusic import Simulator, PC, get_registers
from skoolkit.pagingtracer import SliceableMemory


def inspect(*, order_transport=False):
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']:r for r in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    code = {reg['name']:{r['address']:r for r in reg['instructions']}
            for reg in json.loads(flow_bytes)}
    stages = [('Station',0x7EA7,0x7EB2,0,0x983B,0x4000,512),
              ('StationExit',0x4237,0x4242,0,0x4000,0x9BBD,512),
              ('Controls',0xDD00,0xDD0B,1,0x9BBD,0x4000,512),
              ('Controls',0x4220,0x422B,1,0x4000,0x983B,481)]
    descriptions = []
    def install(memory,region,start,end,bank):
        memory.out7ffd(0x10|bank)
        cursor = start
        raw_all = bytearray()
        while cursor < end:
            row = code[region][cursor]
            raw = bytes.fromhex(row['hex'])
            original = entries[row['slot']]['offset']+row['offset']
            assert disk[original:original+len(raw)] == raw
            for i,value in enumerate(raw):
                memory[cursor+i] = value
            raw_all.extend(raw)
            cursor += len(raw)
        assert cursor == end
        return raw_all.hex()
    for region,start,end,bank,source,destination,length in stages:
        operations = [code[region][p]['operation'] for p in (start,start+3,start+6,start+9)]
        assert operations == [f'LD HL,#{source:04X}',f'LD DE,#{destination:04X}',f'LD BC,#{length:04X}','LDIR']
        descriptions.append(dict(region=region,start=start,end_exclusive=end,bank=bank,
            source=source,destination=destination,length=length))
    offset = (0x98F6 if order_transport else 0x98BF)-0x983B
    assert offset == ((0x9C78 if order_transport else 0x9C41)-0x9BBD)
    assert offset == (0xBB if order_transport else 0x84)
    total_stages = 0
    selectors = []
    inputs=((index,value) for index in range(16 if order_transport else 1) for value in range(256))
    for byte_index,value in inputs:
        memory = SliceableMemory(banks=[bytearray(0x4000) for _ in range(8)],out7ffd=0x10)
        state = bytearray((i*37+value*11)&255 for i in range(512))
        if order_transport:
            original=entries[4]['offset']+0x38F6
            state[offset:offset+16]=disk[original:original+16]
        state[offset+byte_index] = value
        for i,byte in enumerate(state):
            memory[0x983B+i] = byte
        cpu = Simulator(memory,config={'fast_ldir':False})
        observations = []
        for stage_index,(region,start,end,bank,source,destination,length) in enumerate(stages):
            if stage_index == 1:
                # Подготовка постусловия загрузки ACTION, старый дисковый селектор не является источником переноса.
                if order_transport:
                    original=entries[17]['offset']+0x3BBD
                    for i,byte in enumerate(disk[original:original+512]):memory[0x9BBD+i]=byte
                    assert bytes(memory[0x9C78:0x9C88])==bytes([255])+bytes(15)
                else:
                    for i in range(512):memory[0x9BBD+i]=0xA5
            if stage_index == 3:
                # Подготовка свежего станционного контекста, копия в 4000 сохраняется.
                original = entries[4]['offset']+0x383B
                for i,byte in enumerate(disk[original:original+481]):
                    memory[0x983B+i] = byte
                assert memory[0x98BF] == 1
            raw = install(memory,region,start,end,bank)
            before = bytes(memory[source:source+length])
            cpu.registers[:] = get_registers({'PC':start,'SP':0x5FFF,'AF':0xA55A},None,False)
            for count in range(600):
                if cpu.registers[PC] == end:
                    break
                cpu.run()
            else:
                raise AssertionError(('Копирование не завершилось',value,stage_index))
            assert bytes(memory[destination:destination+length]) == before
            assert memory[destination+offset+byte_index] == value
            observations.append(memory[destination+offset+byte_index])
            if value == 0:
                descriptions[stage_index]['hex'] = raw
            total_stages += 1
        assert bytes(memory[0x983B:0x983B+481]) == bytes(state[:481])
        if order_transport:
            assert bytes(memory[0x98F6:0x9906])==bytes(state[offset:offset+16])
            continue
        # Исполнение только исходного чтения MessageIndex, поиск и вывод текста не подменяются моделью.
        assert code['Station'][0x6E76]['operation'] == 'LD A,(#98BF)'
        install(memory,'Station',0x6E76,0x6E79,0)
        cpu.registers[:] = get_registers({'PC':0x6E76,'SP':0x5FFF,'AF':((value^255)<<8)|0xA5},None,False)
        cpu.run()
        assert cpu.registers[PC] == 0x6E79 and cpu.registers[0] == value
        selectors.append(dict(input=value,stage_values=observations,reader_A=cpu.registers[0]))
    if order_transport:
        assert total_stages==4096*len(stages)
        symbols=json.loads((reports/'Symbols.json').read_bytes())
        fields=[]
        for index in range(16):
            field='Marker' if index==0 else f'Byte{index:02d}'
            action_symbol='ActionDeliveryOrders.Order3.'+field
            assert symbols[action_symbol]==0x9C78+index
            station_symbol=f'StationSecondaryQuantities.Item{index:02X}.Code' if index<14 else None
            if station_symbol:assert symbols[station_symbol]==0x98F6+index
            fields.append(dict(field=field,action_symbol=action_symbol,action_address=0x9C78+index,
                station_symbol=station_symbol,station_address=0x98F6+index,
                intermediate_address=0x40BB+index,
                semantics='код количества второго оснащения' if index<14 else 'назначение станционного байта неизвестно'))
        result=dict(passed=True,method='four_original_copy_fragments_all_values_of_each_Order3_byte',
            original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
            cases=4096,values_per_byte=256,record_bytes=16,
            original_copy_fragments_executed=total_stages,stages=descriptions,field_map=fields,
            fresh_ACTION_disk_Order3_initializer_checked=True,
            all_512_or_481_destination_bytes_compared_each_stage=True,
            final_481_byte_state_matches_initial=True,known_secondary_quantity_bytes=14,
            unknown_following_station_bytes=2,ordinary_original_copy_instructions_executed=True,
            disk_calls_and_full_callers_executed=False,flight_between_copies_executed=False,
            game_can_generate_every_test_byte_proved=False,
            generic_ORDER_delivery_semantics_proved=False,irq_executed=False,
            assembly_executed=False,native_execution=False)
        (reports/'ActionOrderTransportRoundTripVerification.json').write_text(
            json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        return result
    result = dict(passed=True,original_disk_sha256=manifest['sha256'],
        control_flow_sha256=sha256(flow_bytes).hexdigest(),field_offset=offset,
        station_address=0x98BF,action_address=0x9C41,buffer_address=0x4084,
        field_values=256,original_copy_fragments_executed=total_stages,stages=descriptions,
        station_reader=dict(PC=0x6E76,source='Source/Station/PrintDecodedMessage.asm',
                            all_256_values_reached_A=True,text_search_or_rendering_executed=False),
        cases=selectors,
        limitations=['Исполняются отдельные исходные фрагменты, их входы и страницы подготовлены',
                    'Состояние загрузки ACTION и свежего STATIONF задано стендом, дисковые вызовы не исполняются',
                    'Перестановки BCD-пар вне позиции 84 и прочие префиксы переходов здесь не исполняются',
                    'Полётный код между копированиями, IRQ и нативный цикл не исполняются',
                    'Читатель загружает все байтовые значения, установленный текстовый договор охватывает только 0 и 1'],
        assembly_executed=False,native_execution=False)
    (reports/'ActionNewsMessageRoundTripVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result


if __name__ == '__main__':
    if sys.argv[1:]==['--order-transport-roundtrip']:
        result=inspect(order_transport=True)
        print('Order3:',result['cases'],'профилей,',result['known_secondary_quantity_bytes'],'именованных количеств')
    elif not sys.argv[1:]:
        result = inspect()
        print(result['field_values'],result['original_copy_fragments_executed'])
    else:raise SystemExit('Usage: CheckActionNewsMessageRoundTrip.py [--order-transport-roundtrip]')
