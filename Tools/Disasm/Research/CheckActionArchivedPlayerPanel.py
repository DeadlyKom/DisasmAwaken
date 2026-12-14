"""Декларация PLAYER в 3DTABS и обращения при выбросе груза и мины."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

from CheckActionParameterActivation import flat_action
from CheckActionArchivedFileEnd import read_space_file
from CheckActionTextQueueCalls import Memory, Ports
from CheckControlsArchivedHyperEffect import read_entry
from CheckControlsTextQueue import base_memory
from CheckMusic import PC, SP, Simulator, get_registers
from CheckMusicGateTicks import Memory as WriteMemory
from CheckIntro import ROOT
from ProbeShipPreviewCallbacks import payload


def compare_player(archive_path):
    with ZipFile(archive_path) as archive:
        original = archive.read('awk1.trd')
        origin, datas, _ = read_entry(original, b'DATAS   C')
        _, declarations, _ = read_entry(original, b'3DTABS  a')
        _, labels, _ = read_entry(original, b'LABELS  a')
        sp_origin, sp, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
        _, plain_equ, _ = read_entry(archive.read('awk4.trd'), b'EQUS    C')
    label_names = (b'PLAYER', b'ACTION', b'Speed', b'SHILD', b'VOXCOR')
    addresses = (0xA880, 0xA88C, 0xA88F, 0xA894, 0xA895)
    for name, address in zip(label_names, addresses):
        assert re.search(rb'\r' + name + rb'\x06.\x04f' + str(address).encode() + rb'\r', labels)
    lines = declarations.split(b'\r')
    start, end = lines.index(b'PLAYER:'), lines.index(b'VOXCOR:')
    authored = bytearray()
    type_offset = None
    for line in lines[start + 1:end]:
        if b'\x05' not in line:
            continue
        directive = re.search(rb'\x05([gh])\x06\x83([0-9A-F#,]+)(?:;(.*))?$', line)
        assert directive, line
        kind, values, comment = directive.groups()
        if comment == b'TYPE':
            type_offset = len(authored)
        for value in values.split(b','):
            integer = int(value[1:], 16) if value.startswith(b'#') else int(value)
            authored.extend(integer.to_bytes(1 if kind == b'g' else 2, 'little'))
    assert len(authored) == 21 and type_offset == 0x12
    assert authored == datas[0xA880 - origin:0xA895 - origin] == sp[0x4880:0x4895] == payload(17)[0x4780:0x4795]
    # Проверка SHILD по авторскому адресу, позиции в записи и неизменённому начальному значению.
    assert authored[0x14] == 0x2E and 0xA780 + 0x14 == 0xA794
    # Сопоставление смещения TYPE не переносит старую ёмкость и размер записей в текущую игру.
    assert b'Type    EQU #12\r' in plain_equ
    assert b';#FF-' + 'ИГРОК'.encode('cp866') + b'\r' in plain_equ
    assert b'Olen    EQU #20\r' in plain_equ
    assert type_offset == 0x12 and authored[type_offset] == 0xFF
    # Ищем даже невыровненные пары, чтобы проверка не зависела от разметки SP.C.
    literal_sites = {
        address: [sp_origin + offset for offset in range(len(sp) - 1)
                  if sp.startswith(address.to_bytes(2, 'little'), offset)]
        for address in range(0xA88C, 0xA895)
    }
    assert [len(sites) for sites in literal_sites.values()] == [5, 0, 0, 13, 0, 0, 0, 0, 10]
    return dict(archive_sha256=sha256(archive_path.read_bytes()).hexdigest(), authored_bytes=len(authored),
                archived_player=0xA880, archived_type_offset=type_offset, current_player=0xA780,
                current_type=0xA792, panel_hex=authored.hex(), labels_in_archive=len(addresses),
                archived_shield_address=0xA894, current_shield_address=0xA794,
                shield_offset_in_player=0x14, shield_initial_value=0x2E,
                shield_label_and_all_player_bytes_matched=True,
                archived_class_code_source='awk4.trd:EQUS.C',
                archived_player_class_code=0xFF, archived_class_code_offset=0x12,
                current_same_type_byte=0xA792,
                archived_EQUS_record_bytes=0x20, current_record_bytes=0x40,
                archived_sp_player_literal_scan=dict(
                    payload_bytes=len(sp), origin=f'{sp_origin:04X}',
                    pair_sites={f'{address:04X}': [f'{site:04X}' for site in sites]
                                for address, sites in literal_sites.items()}),
                current_type_consumer_proved_by_provenance_only=False)


def check_space_player_status(source_archive):
    archive = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSpace.zip'
    space, metadata = read_space_file(archive)
    with ZipFile(source_archive) as bundle:
        sp_origin, sp, _ = read_entry(bundle.read('awk5.trd'), b'SP      C')
    assert sp_origin == metadata['origin'] == 0x6000
    current = bytes(flat_action())
    memory = WriteMemory(list(bytes(0x6000) + space))
    assert bytes(memory[0xA440:0xA455]) == bytes(0x12) + b'\xFF\x00\x2E'
    assert current[0xA780:0xA795] == bytes(10) + b'\xFF' + bytes(4) + b'\x14\x00\x00\xFF\x00\x2E'
    assert 0xA100 + 0x20 * 0x1A == 0xA440 and 0xA100 + 0x40 * 0x1A == 0xA780
    assert bytes(memory[0x78CA:0x78E2]) == current[0x635B:0x6373]
    assert bytes(memory[0x78EB:0x78F7]) == bytes.fromhex('79 FE1A C8 68 2600 01C178 09 4E')
    deltas = bytes(memory[0x78C1:0x78CA])
    assert deltas == bytes.fromhex('FF 0A 0F 11 0A FF 05 FF 07')
    assert bytes(memory[0x78F7:0x7908]) == bytes.fromhex('3A51A4 81 E20079 3E7F F20479 AF 3251A4 C9')
    assert bytes(memory[0x7A89:0x7A94]) == bytes.fromhex('3A51A4 FE28 D8 DD360B1A C9')
    assert bytes(memory[0xD555:0xD55A]) == bytes.fromhex('D9 22CB78 D9')
    assert bytes(memory[0x954D:0x9550]) == bytes.fromhex('CDCA78')
    # Сопоставляем три действующих операнда статуса в двух поздних редакциях.
    for pc, opcode in ((0x639A, 0x3A), (0x63B2, 0x32), (0x65F8, 0x3A)):
        offset = pc + 0x23D - sp_origin
        assert sp[offset:offset + 3] == bytes((opcode, 0xCB, 0x9B))
        assert current[pc:pc + 3] == bytes((opcode, 0xCD, 0x9B))
    assert bytes(memory[0x7A77:0x7A7F]) == current[0x65E6:0x65EE]
    assert bytes(memory[0x7A8F:0x7A94]) == current[0x6609:0x660E]
    assert bytes(memory[0xFA22:0xFA41]) == bytes.fromhex(
        'DD7E0B 3C 2005 2140A4 1814 3D 67 AF CB3C CB1F CB3C CB1F CB3C CB1F 6F 1100A1 19')

    def expected_status(status, delta):
        signed_total = (status if status < 128 else status - 256) + (delta if delta < 128 else delta - 256)
        sign_after_add = (signed_total & 255) >= 128
        if sign_after_add:
            return 0
        return 127 if signed_total < -128 or signed_total > 127 else signed_total

    cpu = Simulator(memory)
    memory[0xBFFE:0xC000] = [0xFF, 0x3F]

    def run(entry, *, c=0):
        cpu.registers[:] = get_registers({'BC':c, 'IX':0xA100, 'SP':0xBFFE, 'PC':entry}, None, False)
        memory.writes = []
        memory.recording = True
        for _ in range(35):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        memory.recording = False
        assert (cpu.registers[PC], cpu.registers[SP]) == (0x3FFF, 0xC000)
        return memory.writes

    for status in range(256):
        for delta in range(256):
            memory[0xA451] = status
            assert run(0x78F7, c=delta) == [(0xA451, expected_status(status, delta))]
        memory[0xA451] = status
        assert run(0x7A89) == ([(0xA10B, 0x1A)] if status >= 0x28 else [])
    for link in range(256):
        memory[0xA10B] = link
        cpu.registers[:] = get_registers({'IX':0xA100, 'SP':0xBFFE, 'PC':0xFA22}, None, False)
        for _ in range(20):
            if cpu.registers[PC] == 0xFA41:
                break
            cpu.run()
        high, low = cpu.registers[6:8]
        assert (cpu.registers[PC], cpu.registers[SP]) == (0xFA41, 0xBFFE)
        assert high * 256 + low == (0xA440 if link == 0xFF else 0xA100 + 32 * link)
    for status in (0, 0x27, 0x28, 0x7F, 0x80, 0xFF):
        for object_class, delta in enumerate(deltas):
            for previous_link in (0, 0x1A, 0xFF):
                memory[0x78CB:0x78CD] = [0, 0xA1]
                memory[0xA10B:0xA10D] = [previous_link, 0xA4]
                memory[0xA112] = object_class
                memory[0xA451] = status
                expected = [(0xA10C, 0xA5), (0xA10B, 0x1A), (0x78CB, 0), (0x78CC, 0),
                            (0xE8C1, 0x12), (0xE8C2, 0xEB)]
                if previous_link != 0x1A:
                    expected.append((0xA451, expected_status(status, delta)))
                assert run(0x78CA) == expected
    return dict(**metadata, space_player=0xA440, space_player_status=0xA451,
                space_status_reader=0x7A89, space_status_writer=0x7904, space_class_deltas=list(deltas),
                sp_player=0xA880, sp_status_outside_player=0x9BCB,
                action_player=0xA780, action_status_outside_player=0x9BCD,
                status_sum_cases=65536, special_target_cases=256, target_address_cases=256,
                pending_record_cases=162,
                current_player_Byte0_meaning_established=False)


class PanelMemory(Memory):
    def __getitem__(self, address):
        value = super().__getitem__(address)
        if isinstance(address, int) and 0xA78D <= address < 0xA794 and self.recording:
            self.panel_reads.append((self.registers[PC], address, value))
        return value


def check_ejections():
    flat = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = flat[address:address + 0x4000]
    banks[1][:] = base_memory()[0xC000:]
    memory = PanelMemory(banks=[bank.copy() for bank in banks], out7ffd=0x10)
    memory.recording = False
    cpu = Simulator(memory)
    memory.registers = cpu.registers
    ports = Ports(memory)
    cpu.set_tracer(ports)
    for entry in (0x7594, 0x75CF):
        for high in range(256):
            for bank, original in zip(memory.banks, banks):
                bank[:] = original
            memory.out7ffd(0x10)
            memory[0xA85F] = 0
            memory[0xA101] = 0x80
            memory[0xA118] = 0
            memory[0x9BD4] = memory[0x9C14] = 1
            memory[0xA01C] = 0xFE
            for i in range(7):
                memory[0xA78D + i] = (high + i * 41) & 255
            memory[0xA790] = high
            memory[0xBFFE], memory[0xBFFF] = 0xFF, 0x3F
            cpu.registers[:] = get_registers({'SP': 0xBFFE}, None, False)
            memory.panel_reads, memory.writes, ports.events = [], [], []
            memory.recording = True
            cpu.run(entry, 0x3FFF)
            memory.recording = False
            assert memory.panel_reads == [(0x6494, 0xA790, high)]
            assert not any(bank == 2 and 0x278D <= address < 0x2794 for bank, address, _ in memory.writes)
            assert cpu.registers[SP] == 0xC000 and memory[0xA112] == 0x13
            assert memory[0xA110] == min(max(high - 30, 0), 69)
    return dict(ejection_profiles=512, sole_panel_range_read=0xA790, reader=0x6494,
                unclassified_neighbors_read_in_test=False, panel_range_writes=0)


def inspect_noise_irq_neighbors():
    """Четыре неизвестных байта PLAYER и полный консервативный граф шумового IRQ."""
    from CheckActionNoiseExit import ROM48,ROM128
    from CheckActionNoiseIrqAddressDomain import check_rom,target_accesses
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==17)
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert source==disk[entry['offset']:entry['offset']+len(source)]
    action=flat_action()
    addresses=(0xA78D,0xA78E,0xA791,0xA793)
    assert all(action[address]==source[address-0x6000]==0 for address in addresses)
    profiles=[]
    for path,extended in ((ROM48,False),(ROM128[1],True)):
        profile=check_rom(path,action,extended=extended)
        accesses=[target_accesses(profile,address) for address in addresses]
        assert not any(row['access_possible'] for row in accesses)
        # ROM по фиксированному адресу обращается к младшему слову счётчика кадров.
        positive=target_accesses(profile,0x5C78)
        assert positive['absolute_pcs'] and positive['access_possible']
        profiles.append(dict(ROM_sha256=profile['sha256'],instructions=profile['instructions'],
            control_states=profile['control_states'],neighbor_accesses=accesses,
            fixed_FRAMES_word_positive_control=positive))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],PLAYER_base=0xA780,
        unknown_physical_addresses=list(addresses),profiles=profiles,
        all_registered_noise_IY_candidates_and_conditional_branches_included=True,
        verified_noise_HALT_stack_frame_required=True,absolute_word_second_byte_included=True,
        CPU_stack_and_other_indirect_domains_included=True,
        arbitrary_stack_or_other_interrupt_handlers_excluded=False,
        all_game_accesses_exhausted=False,unknown_neighbor_roles_proved=False,
        CPU_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionPlayerAdjacentNoiseIRQInspection.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('Четыре неизвестных байта PLAYER, два графа ROM, шумовых IRQ-псевдонимов нет.')
    return report


def check_corrupted_allocator_cargo_writes():
    """Создатель груза при подготовленном возврате PLAYER из повреждённого списка."""
    from collections import Counter
    from CheckActionParameterActivation import RecordedBanks
    from ReferenceActionClass19Spawn import Class19Machine
    watched=(0xA78D,0xA78E,0xA791,0xA793)
    class PlayerWrites(RecordedBanks):
        def __setitem__(self,address,value):
            if self.recording and address in watched:
                self.player_writes.append(dict(pc=self.cpu.registers[PC],address=address,value=value))
            super().__setitem__(address,value)
    reports=ROOT/'Tools/Disasm/Reports'
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    source=(ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert source==disk[entries[17]['offset']:entries[17]['offset']+len(source)]
    flat=flat_action();banks=[bytearray(0x4000) for _ in range(8)]
    for bank,address in ((5,0x4000),(2,0x8000),(0,0xC000)):banks[bank][:]=bytes(flat[address:address+0x4000])
    baseline=[bytearray(bank) for bank in banks]
    memory=PlayerWrites(banks=banks,out7ffd=0x10)
    cpu=Simulator(memory);memory.cpu=cpu
    code={row['address']:row for region in json.loads((reports/'ControlFlow.json').read_bytes())
          if region['name']=='Action' for row in region['instructions']}
    checked=set();counts=Counter();control_values=Counter();examples={}
    for damaged in (False,True):
        for refresh_byte in range(256):
            memory.recording=False
            for bank in range(8):memory.banks[bank][:]=baseline[bank]
            memory.out7ffd(0x10)
            for index in range(25):
                address=0xA100+64*index
                memory[address],memory[address+1],memory[address+0x18]=0,1,0
            memory[0xA740],memory[0xA741]=((0,1) if damaged else (0x80,0x80))
            memory[0xA780],memory[0xA781],memory[0xA798]=0,0x80,0
            parent=0xA700
            for offset,value in ((7,0x11),(8,0x22),(9,0x33),(16,40),(24,1)):memory[parent+offset]=value
            memory[0xA01C]=0xFE
            memory[0xBFFE],memory[0xBFFF]=0xFF,0x3F
            initial=get_registers({'PC':0x6417,'SP':0xBFFE,'IX':parent,'IY':0x5C3A,
                                   'AF':0xA55A,'HL':0x1357,'DE':0x2468,'BC':0x369C},None,False)
            initial[15]=refresh_byte
            model=Class19Machine(memory.banks,initial);model.class19_spawn()
            cpu.registers[:]=initial
            memory.player_writes=[];memory.writes=[];memory.recording=True
            for _ in range(2500):
                pc=cpu.registers[PC]
                if pc==0x3FFF:break
                row=code[pc];raw=bytes.fromhex(row['hex'])
                if pc not in checked:
                    start=entries[row['slot']]['offset']+row['offset']
                    assert disk[start:start+len(raw)]==raw
                    checked.add(pc)
                assert bytes(memory[pc:pc+len(raw)])==raw
                cpu.run()
            else:raise AssertionError('Не завершён создатель груза при проверке PLAYER')
            memory.recording=False
            assert all(model.r[i]==cpu.registers[i] for i in (*range(25),26,27))
            assert memory.banks==model.banks and Counter(memory.writes)==Counter(model.writes)
            if damaged:
                assert cpu.registers[10:12]==[0xA7,0x80]
                assert [(row['pc'],row['address']) for row in memory.player_writes]==[
                    (0x6485,0xA78D),(0x648B,0xA78E),(0x64A6,0xA791),(0x64AD,0xA793)]
                assert [row['value'] for row in memory.player_writes[:2]]==[0x11,0x22]
                assert memory[0xA793]==0x14 and memory[0xA792]==0x13
                control=memory[0xA791];assert 1<=control<=8
                control_values[control]+=1
                examples.setdefault(control,memory.player_writes)
            else:
                assert cpu.registers[10:12]==[0xA7,0x40] and not memory.player_writes
            counts['damaged_marker' if damaged else 'original_marker']+=1
    assert set(control_values)==set(range(1,9))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],cases_by_marker=dict(counts),
        initial_R_bytes=list(range(256)),watched_PLAYER_addresses=list(watched),
        original_executed_instruction_sites_checked=len(checked),damaged_marker_word=0x0100,
        prepared_PLAYER_first_word=0x8000,prepared_PLAYER_ReuseByte=0,
        parent=0xA700,parent_OffsetPhase_values=[0x11,0x22,0x33],
        resulting_PLAYER_unknown_word=0x2211,resulting_PLAYER_Byte0_values=dict(control_values),
        resulting_PLAYER_Byte2=0x14,resulting_PLAYER_TypeCode=0x13,write_examples=examples,
        full_eight_bank_RAM_registers_and_write_multiplicity_compared=True,
        original_marker_cases_have_no_unknown_PLAYER_writes=True,
        real_finder_creator_and_index_helpers_executed=True,
        fixture_marker_and_PLAYER_header_corruption_required=True,
        natural_fixture_corruption_or_original_field_purpose_proved=False,
        assembly_executed=False,IRQ_executed=False,native_execution=False)
    (reports/'ActionPlayerCorruptedAllocatorCargoVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('512 профилей создателя, при повреждении все четыре неизвестных байта PLAYER записываются, RAM и регистры совпали с моделью.')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    report = dict(passed=True, **compare_player(args.archive), **check_ejections(),
                  space_player_status=check_space_player_status(args.archive),
                  all_current_game_consumers_proved=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ActionArchivedPlayerPanelVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', 'utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
