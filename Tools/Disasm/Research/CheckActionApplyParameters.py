"""Полный AC5D, каждый байт каждого поля, пятнадцать действительных записей в выбранном банке 0."""
from collections import Counter
import json
import re
from zipfile import ZipFile

from ArchivedSourceInventory import ARCHIVE
from ClassifyControlsTextDisplay import ROOT
from CheckControlsTextQueue import base_memory
from CheckMusic import Simulator, get_registers, PC, SP
from CheckMusicGateTicks import Memory
from ReferenceControlsPointRespawn import refresh

DESTINATIONS = ((0,0xF79C),(2,0xF798),(3,0xA968),(4,0x63B9),(5,0xA8B5),
    (6,0x7B6B),(6,0x6874),(7,0x6615),(8,0xE6E7),(9,0xE823),
    (10,0x65E5),(11,0x79A4),(12,0x7E07),(13,0x7E09),(14,0x7DE4))


def parse_binary_setter(code, base):
    assert code[:3] == b'\x21' + base.to_bytes(2, 'little')
    offset = 3
    fields = []
    for field in range(15):
        assert code[offset] == 0x7E
        offset += 1
        destinations = []
        while offset < len(code) and code[offset] == 0x32:
            destinations.append(int.from_bytes(code[offset + 1:offset + 3], 'little'))
            offset += 3
        fields.append(destinations)
        if field < 14:
            assert code[offset] == 0x23
            offset += 1
    assert offset == len(code)
    return fields


def compare_setter_layouts(current):
    from CheckControlsArchivedHyperEffect import read_entry

    with ZipFile(ARCHIVE) as archive:
        source_disk = archive.read('awk1.trd')
        declarations = read_entry(source_disk, b'3DTABS  a')[1].split(b'\r')
        source = read_entry(source_disk, b'BODY    a')[1].split(b'\r')
        origin, old, _ = read_entry(archive.read('awk5.trd'), b'SP      C')
    assert origin == 0x6000
    assert declarations[141] == b'PLANDICTAT: \x05i\x06\x8316'
    assert source[622] == b'\x06\x8c\x05 \x06\x83\x03\x8c,PLANDICTAT'
    load = b'\x06\x8c\x05 \x06\x83\x03~,\x05}'
    inc = b'\x06\x8c\x05/\x06\x82\x05\x8c'
    store = re.compile(rb'\x06\x8c\x05 \x06\x83\(([A-Z0-9_]+)\+1\),\x05~')
    symbols = []
    for line in source[623:669]:
        if line == load:
            symbols.append([])
        elif match := store.fullmatch(line):
            symbols[-1].append(match[1].decode('ascii'))
        else:
            assert line in (inc, b'\x06\x8c\x05$')
    assert len(symbols) == 15 and sum(map(len, symbols)) == 16
    comments = [line.decode('cp866') for line in declarations[145:160]]
    assert all(comments)
    archived = parse_binary_setter(old[0xAD2D-origin:0xAD7D-origin], 0x9BA2)
    actual = parse_binary_setter(bytes(current[0xAC5D:0xACAA]), 0x9BA4)
    assert [len(row) for row in archived] == [len(row) for row in symbols]
    assert [(field, address) for field, targets in enumerate(actual) for address in targets] == list(DESTINATIONS)
    return [dict(index=field, author_note=comment, author_symbols=names,
                 archived_SP_C_destinations=old_targets, current_ACTION_destinations=new_targets)
            for field, (comment, names, old_targets, new_targets)
            in enumerate(zip(comments, symbols, archived, actual, strict=True))]


def main():
    from CheckStationFlightCycle import payload

    source = (ROOT/'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert source == payload(17)
    original = base_memory()
    # Представление выбранного банка 0, ядро действительно перенесено из 623D в 6000.
    original[0x6000:0x10000] = source
    original[0x6000:0x7F8F] = source[0x23D:0x21CC]
    field_layouts = compare_setter_layouts(original)
    memory = Memory(original)
    simulator = Simulator(memory)
    touched = set()
    cases = 0
    for field in range(15):
        for value in range(256):
            memory.recording = False
            for address in touched:
                memory[address] = original[address]
            data = [(73*value+17*i+field)&255 for i in range(15)]
            data[field] = value
            memory[0x9BA4:0x9BB3] = data
            memory[0xBFFE:0xC000] = [0xFF,0x3F]
            initial = get_registers({'AF':0xA500|((73*field+value)&255),'HL':0x1357,'DE':0x2468,
                'BC':0x369C,'^AF':0xDEF0,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,
                'IX':0xABCD,'IY':0x5C3A,'SP':0xBFFE,'PC':0xAC5D},None,False)
            initial[14],initial[15],initial[26],initial[27] = value,(field*value+127)&255,value&1,field%3
            wanted = list(initial)
            wanted[0],wanted[6],wanted[7],wanted[SP],wanted[15] = data[14],0x9B,0xB2,0xC000,refresh(initial[15],46)
            writes = [(address,data[index]) for index,address in DESTINATIONS]
            expected = list(memory)
            for address,new_value in writes:
                expected[address] = new_value
            simulator.registers[:] = initial
            memory.writes = []
            memory.recording = True
            for _ in range(60):
                if simulator.registers[PC]==0x3FFF:
                    break
                simulator.run()
            else:
                raise AssertionError(('возврат',field,value))
            memory.recording = False
            compared = (*range(13),14,15,*range(16,24),26,27)
            assert all(wanted[i]==simulator.registers[i] for i in compared), (field,value,
                [(i,wanted[i],simulator.registers[i]) for i in compared if wanted[i]!=simulator.registers[i]])
            assert memory==expected and Counter(memory.writes)==Counter(writes), (field,value)
            touched = {address for address,_ in writes}
            cases += 1
    report = dict(passed=True,total_cases=cases,all_field_byte_values=True,selected_bank=0,
        ignored_field_index=1,duplicated_field_index=6,actual_destination_writes=15,
        exact_registers_flags_r_and_sp=True,every_ram_byte_and_write_checked=True,
        original_action_core_relocation=True, author_source_and_binary_field_layouts=field_layouts,
        author_notes_do_not_assign_current_game_roles=True, game_field_names_proved=False,
        assembly_executed=False,irq_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ActionApplyParametersVerification.json').write_bytes(
        (json.dumps(report,indent=2)+'\n').encode('utf-8'))
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
