"""Условная старая цепочка 5E1F на секторах PANEL и CONTROL0.

Документация: ../../../Docs/ControlsLegacyLoadChain.md#условное-чтение-секторного-хвоста-control0
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import RecordedBanks, flat_action
from CheckControlsLegacySectorRead import SectorPorts, run_with_rom
from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckScreenUpdate import put
from PackedResourceCodec import decode
from TraceFlight import A, B, C, D, E, H, IFF, L, PC, SP, Simulator


class LegacyPorts(SectorPorts):
    def __init__(self, disk, retry, memory):
        super().__init__(disk, retry)
        self.memory = memory
        self.paging = []
        self.ay = []

    def write_port(self, registers, port, value, offset):
        if port == 0x7FFD:
            self.memory.out7ffd(value)
            self.paging.append(value)
        elif port in (0xFFFD, 0xBFFD):
            self.ay.append((port, value))
        else:
            super().write_port(registers, port, value, offset)


class SuffixReadBanks(RecordedBanks):
    """Чтения секторного хвоста CONTROL0 в банке 6 во время исполняемого LDDR."""
    registers=None
    def __init__(self,**kwargs):
        super().__init__(**kwargs)
        self.suffix_reads=[]
    def __getitem__(self,address):
        value=super().__getitem__(address)
        if (self.recording and self.registers is not None and isinstance(address,int)
                and 0xDADE<=address<0xDB00 and self.o7ffd&7==6):
            self.suffix_reads.append(dict(pc=self.registers[PC],address=address,value=value))
        return value


def inspect_control0_decoder(cpu,memory,disk,manifest):
    """Ограниченное наблюдение ошибочного потока после полного первого переноса.

    Документация: ../../../Docs/ControlsLegacyLoadChain.md#декодер-после-ошибочного-переноса-control0
    """
    flow_bytes=(ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    entries={row['slot']:row for row in manifest['entries']}
    code={}
    for group in json.loads(flow_bytes):
        if group['name']!='Action':continue
        for row in group['instructions']:
            if not 0xAB23<=row['address']<0xAC44:continue
            raw=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            assert bytes(memory[row['address']:row['address']+len(raw)])==raw
            code[row['address']]=raw
    assert cpu.registers[PC]==0xAB3E and memory.o7ffd&7==6
    original={address:memory[address] for address in range(0xAB23,0xAC44)}
    classes={0xA112+64*index for index in range(26)}
    class_writes=[];write_count=0;first_damage=None;code_writes=0;direction_writes=[]
    memory.writes=[];memory.recording=True
    reason='instruction_limit'
    for steps in range(500000):
        pc=cpu.registers[PC]
        if pc==0x5E31:
            reason='returned_to_legacy_caller';break
        if pc not in code:
            reason='outside_original_unpacker';break
        assert bytes(memory[pc:pc+len(code[pc])])==code[pc]
        cpu.run()
        # Наблюдение фактических RAM-записей текущей исходной инструкции.
        for bank,offset,value in memory.writes:
            write_count+=1
            if bank==2 and offset==0x0D4F:
                direction_writes.append(dict(step=steps+1,PC=pc,value=value))
            if bank==2 and offset+0x8000 in classes:
                class_writes.append(dict(step=steps+1,PC=pc,address=offset+0x8000,value=value))
            if bank==2 and offset+0x8000 in original:
                code_writes+=1
                if value!=original[offset+0x8000] and first_damage is None:
                    first_damage=dict(step=steps+1,writer_PC=pc,address=offset+0x8000,
                                      original=original[offset+0x8000],value=value)
        memory.writes.clear()
        if first_damage is not None:
            reason='unpacker_code_changed';steps+=1;break
    else:steps=500000
    memory.recording=False
    return dict(stop_reason=reason,instructions=steps,stop_PC=cpu.registers[PC],
                stop_SP=cpu.registers[SP],RAM_writes=write_count,ClassCode_writes=class_writes,
                ClassCode_value_union=sorted({row['value'] for row in class_writes}),
                direction_opcode_writes=direction_writes,
                writes_to_unpacker_code=code_writes,first_code_damage=first_damage,
                control_flow_sha256=sha256(flow_bytes).hexdigest(),
                original_instructions_verified=True,independent_decoder_oracle=False,
                modified_unpacker_instructions_executed=False,
                valid_HR_input_contract_satisfied=False,
                instruction_limit=500000,IRQ_delivered=False,caller_continuation_executed=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dos_rom', type=Path)
    parser.add_argument('--basic-rom', type=Path,
                        default=ROOT / 'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom')
    parser.add_argument('--through-wide-vector-count', action='store_true',
                        help='Продолжить условный LDDR CONTROL0 до записи счётчика #688B, сохранить отдельный отчёт')
    parser.add_argument('--through-control0-suffix', action='store_true',
                        help='Продолжить тот же LDDR до чтения всего секторного хвоста CONTROL0')
    parser.add_argument('--complete-control0-move', action='store_true',
                        help='Завершить первый LDDR несжатого CONTROL0, остановиться перед декодером')
    parser.add_argument('--inspect-control0-decoder', action='store_true',
                        help='После --complete-control0-move наблюдать декодер до возврата или повреждения кода')
    args = parser.parse_args()
    if sum((args.through_wide_vector_count,args.through_control0_suffix,args.complete_control0_move))>1:
        parser.error('Выберите одну конечную границу условного LDDR')
    if args.inspect_control0_decoder and not args.complete_control0_move:
        parser.error('Наблюдение декодера требует --complete-control0-move')
    observe_suffix=args.through_control0_suffix or args.complete_control0_move
    basic, dos = args.basic_rom.read_bytes(), args.dos_rom.read_bytes()
    assert len(basic) == len(dos) == 16384
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    panel = next(row for row in manifest['entries'] if row['slot'] == 25)
    control0 = next(row for row in manifest['entries'] if row['slot'] == 22)
    control = next(row for row in manifest['entries'] if row['slot'] == 23)
    data = disk[panel['offset']:panel['offset'] + panel['length']]
    raw = disk[control['offset'] + 0x7F:control['offset'] + 0x13B]
    pixels = decode(data)['data']
    assert len(pixels) == 0x1B00
    flat = flat_action()
    banks = [bytearray([160 + page] * 16384) for page in range(8)]
    for page, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[page][:] = flat[address:address + 16384]
    banks[1][:] = base_memory()[0xC000:]
    profiles = []
    original_source_profiles = []

    for entry, equipment in ((panel, 0xFE), (panel, 0xFF), (control0, 0xFF)):
        for retry in (False, True):
            memory_type=SuffixReadBanks if observe_suffix else RecordedBanks
            memory = memory_type(banks=[bank.copy() for bank in banks], out7ffd=0x16)
            memory.roms = (basic, basic)
            memory.out7ffd(0x16)
            put(memory, 0x5E1F, raw)
            # Подстановка каталожных координат и рамки условного входа.
            assert bytes(memory[0x5E20:0x5E24]) == bytes.fromhex('00 00 06 00')
            put(memory, 0x5E20, (entry['first_sector'] + 1, entry['first_track']))
            memory[0x5E23] = entry['sector_count']
            put(memory, 0x5E33, (0xF8, 0xBF))
            put(memory, 0xBFF0, (0xFD, 0x7F))
            put(memory, 0xBFF8, (0x34, 0x12, 0xFF, 0x3F))
            memory[0x5CC2], memory[0x5D16], memory[0x9C30] = 0xC9, 0xC7, equipment
            simulator = Simulator(memory, {'PC': 0x5E1F, 'SP': 0xBFF0, 'IX': 0x5678},
                                  config={'fast_ldir': False})
            if observe_suffix:memory.registers=simulator.registers
            ports = LegacyPorts(disk, retry, memory)
            simulator.set_tracer(ports)

            def set_rom(image):
                memory.memory[0] = image
            stop = 0x3FFF if entry is panel else 0xAB23
            _, keyboard_checks = run_with_rom(simulator, basic, dos, set_rom, stop)
            assert len(ports.attempts) == keyboard_checks == entry['sector_count'] + int(retry)
            if entry is control0:
                # Проверка первого переноса при чтении несжатого файла как HR.
                sectors = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
                assert bytes(memory.banks[6][:len(sectors)]) == sectors
                assert sectors[:6] == bytes.fromhex('FF EF E9 E4 DF DC')
                r = simulator.registers
                assert r[H:L + 1] == r[D:E + 1] == [0xC0, 0]
                run_with_rom(simulator, basic, dos, set_rom, 0xAB3C)
                assert r[H:L + 1] == [0x9C, 0xDD] and r[D:E + 1] == [0xA4, 0xE8], r[:8]
                assert r[B:C + 1] == [0xDC, 0xDE] and bytes(memory[0xAB3C:0xAB3E]) == b'\xED\xB8'
                source_byte = memory[0x9CDD]
                # Снимок источника до переноса, первая запись ClassCode будет 23-й.
                source_prefix = [memory[0x9CDD - index] for index in range(23)]
                steps_to_record0 = 0xA4E8 - 0xA112 + 1
                assert steps_to_record0 == 983
                all_source_bytes = bytes(memory[0x9CDD-index] for index in range(steps_to_record0))
                if observe_suffix:
                    # Независимая модель полного префикса с оборачиванием адресов и запретом записи ROM.
                    steps_to_suffix=0xDCDE if args.complete_control0_move else ((0x9CDD-0xDADE)&65535)+1
                    assert steps_to_suffix==(0xDCDE if args.complete_control0_move else 0xC200)
                    suffix_wanted=[bytearray(bank) for bank in memory.banks]
                    suffix_rom=bytes(memory[0:0x4000])
                    suffix_expected_writes=[]
                    def physical(address):
                        return (5 if address<0x8000 else 2 if address<0xC000 else 6),address&0x3FFF
                    for step in range(steps_to_suffix):
                        source=(0x9CDD-step)&65535
                        destination=(0xA4E8-step)&65535
                        if source<0x4000:value=suffix_rom[source]
                        else:
                            bank,offset=physical(source)
                            value=suffix_wanted[bank][offset]
                        if destination>=0x4000:
                            bank,offset=physical(destination)
                            suffix_wanted[bank][offset]=value
                            suffix_expected_writes.append((bank,offset,value))
                if args.through_wide_vector_count:
                    # Независимый снимок источника до любой записи длинного переноса.
                    steps_to_counter=0xA4E8-0x688B+1
                    assert steps_to_counter==15454
                    counter_source=bytes(memory[0x9CDD-index] for index in range(steps_to_counter))
                    counter_wanted=[bytearray(bank) for bank in memory.banks]
                    counter_writes=[]
                    for index,value in enumerate(counter_source):
                        destination=0xA4E8-index
                        bank,base=(2,0x8000) if destination>=0x8000 else (5,0x4000)
                        counter_wanted[bank][destination-base]=value
                        counter_writes.append((bank,destination-base,value))
                    assert counter_source[-1]==memory[0x6080]==0x1B
                wanted_banks = [bytearray(bank) for bank in memory.banks]
                for index,value in enumerate(all_source_bytes):wanted_banks[2][0x24E8-index]=value
                class_addresses = {0xA112 + 64 * index for index in range(26)}
                assert not class_addresses.intersection(range(0xA4D3, 0xA4E9))
                assert 0xA4D2 in class_addresses
                memory.writes = []
                memory.recording = True
                simulator.run()
                memory.recording = False
                assert memory.writes == [(2, 0xA4E8 - 0x8000, source_byte)]
                assert r[PC] == 0xAB3C and not ports.paging and not ports.ay
                # Продолжение того же исходного LDDR до первой записи поля класса.
                memory.recording = True
                for index in range(1,23):
                    simulator.run()
                    assert r[PC] == 0xAB3C
                memory.recording = False
                assert memory.writes == [(2,0x24E8-index,value)
                                         for index,value in enumerate(source_prefix)]
                assert r[H:L+1] == [0x9C,0xC6] and r[D:E+1] == [0xA4,0xD1]
                assert r[B:C+1] == [0xDC,0xC7]
                assert memory[0xA4D2] == source_prefix[-1]
                # Проверка оставшихся полей класса до Record00 в том же нисходящем переносе.
                memory.recording = True
                for index in range(23,steps_to_record0):
                    simulator.run()
                    assert r[PC] == 0xAB3C
                memory.recording = False
                assert memory.writes == [(2,0x24E8-index,value)
                                         for index,value in enumerate(all_source_bytes)]
                assert all(actual==wanted for actual,wanted in zip(memory.banks,wanted_banks))
                assert r[H:L+1] == [0x99,0x06] and r[D:E+1] == [0xA1,0x11]
                assert (r[B]<<8|r[C]) == 0xDCDE-steps_to_record0
                class_writes=[]
                for index,value in enumerate(all_source_bytes):
                    destination=0xA4E8-index
                    if destination in class_addresses:
                        class_writes.append(dict(step=index+1,address=destination,
                            record_index=(destination-0xA112)//64,source=0x9CDD-index,value=value))
                assert [row['record_index'] for row in class_writes] == list(range(15,-1,-1))
                assert not ports.paging and not ports.ay
                original_source_profiles.append(dict(retry_first=retry, sectors_read=len(sectors) // 256,
                    disk_attempts=len(ports.attempts), raw_prefix=sectors[:6].hex(),
                    first_copy_source=0x9CDD, first_copy_destination=0xA4E8, first_copy_value=source_byte,
                    first_copy_bank=2, initial_copy_count=0xDCDE,
                    copy_steps_through_first_ClassCode=23,first_ClassCode_address=0xA4D2,
                    first_ClassCode_record_index=15,first_ClassCode_source=0x9CC7,
                    first_ClassCode_value=source_prefix[-1],
                    copied_prefix_values=source_prefix,remaining_copy_count_after_first_ClassCode=0xDCC7,
                    copy_steps_through_Record00_ClassCode=steps_to_record0,
                    copied_extended_prefix_sha256=sha256(all_source_bytes).hexdigest(),
                    ClassCode_writes=class_writes,full_eight_bank_RAM_compared=True,
                    remaining_copy_count=0xDCDE-steps_to_record0,
                    remaining_LDDR_and_decoder_not_executed=True))
                if args.through_wide_vector_count:
                    # Продолжение исходного LDDR до физической ячейки счётчика в банке 5.
                    memory.recording=True
                    for index in range(steps_to_record0,steps_to_counter):
                        simulator.run()
                        assert r[PC]==0xAB3C
                    memory.recording=False
                    assert memory.writes==counter_writes
                    assert all(actual==wanted for actual,wanted in zip(memory.banks,counter_wanted))
                    assert r[H:L+1]==[0x60,0x7F] and r[D:E+1]==[0x68,0x8A]
                    assert (r[B]<<8|r[C])==0xA080
                    assert memory[0x688B]==0x1B and memory.writes[-1]==(5,0x288B,0x1B)
                    assert not ports.paging and not ports.ay
                    # Выделение записей EYE/STP из уже проверенной полной трассы LDDR.
                    eye_writes=[dict(writer=0xAB3C,address=offset+0x8000,bank=2,
                                     source=offset+0x8000-(0xA4E8-0x9CDD),value=value)
                                for bank,offset,value in memory.writes
                                if bank==2 and 0x1B98<=offset<=0x1BA0]
                    assert [row['address'] for row in eye_writes]==list(range(0x9BA0,0x9B97,-1))
                    original_source_profiles[-1].update(
                        copy_steps_through_wide_vector_count=steps_to_counter,
                        wide_vector_count_address=0x688B,wide_vector_count_bank=5,
                        wide_vector_count_bank_offset=0x288B,wide_vector_count_source=0x6080,
                        wide_vector_count_value=0x1B,
                        copied_counter_prefix_sha256=sha256(counter_source).hexdigest(),
                        archived_eye_state_writes=eye_writes,
                        full_eight_bank_RAM_compared_through_counter=True,
                        remaining_copy_count=0xA080,
                        later_wide_vector_readers_executed=False)
                if observe_suffix:
                    memory.recording=True
                    for step in range(steps_to_record0,steps_to_suffix):
                        simulator.run()
                        assert r[PC]==(0xAB3E if args.complete_control0_move and step+1==steps_to_suffix else 0xAB3C)
                    memory.recording=False
                    assert memory.writes==suffix_expected_writes
                    assert all(actual==wanted for actual,wanted in zip(memory.banks,suffix_wanted))
                    expected_tail=sectors[0x1ADE:0x1B00]
                    assert memory.suffix_reads==[dict(pc=0xAB3C,address=address,value=expected_tail[address-0xDADE])
                                                 for address in range(0xDAFF,0xDADD,-1)]
                    assert bytes(memory[0xE2E9:0xE30B])==expected_tail
                    if args.complete_control0_move:
                        assert r[H:L+1]==[0xBF,0xFF] and r[D:E+1]==[0xC8,0x0A]
                        assert (r[B]<<8|r[C])==0 and r[PC]==0xAB3E
                        # Проверка всех записей полей класса, включая часть переноса после оборачивания адресов.
                        all_class_writes=[dict(record_index=(offset+0x8000-0xA112)//64,
                                              address=offset+0x8000,value=value)
                            for bank,offset,value in memory.writes
                            if bank==2 and offset+0x8000 in class_addresses]
                        assert [row['record_index'] for row in all_class_writes]==list(range(15,-1,-1))
                        assert all_class_writes==[{key:row[key] for key in ('record_index','address','value')}
                                                  for row in class_writes]
                        assert not any(bank==2 and 0x2B23<=offset<0x2C44
                                       for bank,offset,value in memory.writes)
                        assert len(memory.writes)==40158
                        direction_events=[row for row in memory.writes if row[:2]==(2,0x0D4F)]
                        assert direction_events==[(2,0x0D4F,6)]
                        assert memory.writes[6041]==direction_events[0]
                        original_source_profiles[-1].update(
                            complete_packed_move_steps=steps_to_suffix,
                            complete_move_RAM_writes=len(memory.writes),
                            direction_opcode_after_move=memory[0x8D4F],
                            direction_opcode_copy_step=0xA4E8-0x8D4F+1,
                            direction_opcode_source=0x8D4F-(0xA4E8-0x9CDD),
                            ignored_ROM_write_steps=steps_to_suffix-len(memory.writes),
                            complete_move_ClassCode_writes=all_class_writes,
                            complete_move_ClassCode_value_union=sorted({row['value'] for row in all_class_writes}),
                            final_HL=0xBFFF,final_DE=0xC80A,final_BC=0,final_PC=0xAB3E,
                            complete_move_full_eight_bank_RAM_compared=True,
                            unpacker_code_not_overwritten_by_move=True,
                            decoder_after_move_executed=False)
                    else:
                        assert r[H:L+1]==[0xDA,0xDD] and r[D:E+1]==[0xE2,0xE8]
                        assert (r[B]<<8|r[C])==0x1ADE
                    assert not ports.paging and not ports.ay
                    original_source_profiles[-1].update(
                        copy_steps_through_control0_suffix=0xC200,
                        suffix_reads=list(memory.suffix_reads),suffix_physical_bank=6,
                        copied_suffix_destination=0xE2E9,copied_suffix_bytes=expected_tail.hex(),
                        full_eight_bank_RAM_compared_through_suffix=True,
                        exact_RAM_write_sequence_compared=True,ROM_writes_ignored=True,
                        remaining_copy_count=0 if args.complete_control0_move else 0x1ADE,
                        remaining_LDDR_and_decoder_not_executed=not args.complete_control0_move)
                if args.inspect_control0_decoder:
                    original_source_profiles[-1]['decoder_observation']=inspect_control0_decoder(
                        simulator,memory,disk,manifest)
                    original_source_profiles[-1]['decoder_after_move_executed']=True
                continue
            assert bytes(memory.banks[6][:len(pixels)]) == pixels
            assert ports.paging == [0x11, 0x10] and memory.o7ffd == 0x10
            assert ports.ay == [(0xFFFD, 7), (0xBFFD, 0xDB)]
            r = simulator.registers
            assert r[A] == 0xDB and r[B:C + 1] == [0xBF, 0xFD]
            assert r[8:10] == [0x12, 0x34] and r[SP] == 0xBFFC and not r[IFF]
            template = 0xDF91 if equipment == 0xFF else 0xDFD9
            assert bytes(memory[0x9B27:0x9B6F]) == bytes(banks[1][template - 0xC000:template - 0xC000 + 72])
            assert bytes(memory[0x9BC1:0x9BC6]) == bytes(memory[0x9BC6:0x9BCB])
            profiles.append(dict(equipment=equipment, retry_first=retry, sectors=len(ports.attempts),
                                 patch_opcode=memory[0x7B60], output_bytes=len(pixels)))

    report = dict(passed=True, total_cases=len(profiles), profiles=profiles,
                  original_control0_profiles=original_source_profiles,
                  control0_stops_after_first_out_of_window_copy=False,
                  control0_stops_after_first_ClassCode_write=False,
                  control0_stops_after_Record00_ClassCode_write=not (args.through_wide_vector_count or observe_suffix),
                  original_disk_sha256=manifest['sha256'],
                  dos_rom=args.dos_rom.name, dos_rom_sha256=sha256(dos).hexdigest(),
                  basic_rom=args.basic_rom.name, basic_rom_sha256=sha256(basic).hexdigest(),
                  original_sector_read_unpack_and_reset_executed=True,
                  original_AY_restore_and_external_return_executed=True,
                  panel_CHS_and_sector_count_are_explicit_legacy_input_fixtures=True,
                  actual_game_legacy_source_resource_and_entry_proved=False,
                  modelled_FDC_and_ROM_paging=True, assembly_executed=False, native_execution=False)
    if args.through_wide_vector_count:
        report['control0_stops_after_wide_vector_count_write']=True
    if observe_suffix:
        report.update(control0_stops_after_sector_suffix_read=not args.complete_control0_move,
                      control0_full_unpack_and_reset_executed=False,
                      panel_full_unpack_and_reset_executed=True,
                      CONTROL0_sector_suffix_globally_unused_proven=False)
    if args.complete_control0_move:
        report.update(control0_stops_after_complete_packed_move=not args.inspect_control0_decoder,
                      control0_decoder_executed=args.inspect_control0_decoder,
                      original_sector_read_unpack_and_reset_executed=False,
                      original_AY_restore_and_external_return_executed=False,
                      source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    filename=('ControlsLegacyControl0DecoderObservation.json' if args.inspect_control0_decoder else
              'ControlsLegacyCompletePackedMoveVerification.json' if args.complete_control0_move else
              'ControlsLegacyControl0SuffixReadVerification.json' if args.through_control0_suffix else
              'ControlsLegacyWideVectorCountWriteVerification.json' if args.through_wide_vector_count
              else 'ControlsLegacyLoadChainVerification.json')
    (ROOT / 'Tools/Disasm/Reports' / filename).write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    if args.complete_control0_move:
        print(json.dumps(dict(passed=True,panel_cases=len(profiles),
            CONTROL0_complete_move_cases=len(original_source_profiles),move_bytes=0xDCDE,
            ClassCode_writes_per_CONTROL0_case=16,decoder_executed=args.inspect_control0_decoder,
            decoder_stops=[row['decoder_observation']['stop_reason'] for row in original_source_profiles]
                if args.inspect_control0_decoder else [])))
    else:print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
