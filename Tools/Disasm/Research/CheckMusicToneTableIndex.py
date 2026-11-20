"""Смысл индекса PT3 по полной таблице периодов и независимость инициализации от байта заголовка."""
from hashlib import sha256
import json

from CheckMusic import ROOT, Simulator, AyPorts, get_registers, PC
from CheckMusicGateTicks import Memory


# Фактические периоды PT3NoteTable_ASM из исходников Vortex Tracker II, ссылка сохранена в отчёте.
ASM_PERIODS = tuple(int(value, 16) for value in '''
0D10 0C55 0BA4 0AFC 0A5F 09CA 093D 08B8 083B 07C5 0755 06EC
0688 062A 05D2 057E 052F 04E5 049E 045C 041D 03E2 03AB 0376
0344 0315 02E9 02BF 0298 0272 024F 022E 020F 01F1 01D5 01BB
01A2 018B 0174 0160 014C 0139 0128 0117 0107 00F9 00EB 00DD
00D1 00C5 00BA 00B0 00A6 009D 0094 008C 0084 007C 0075 006F
0069 0063 005D 0058 0053 004E 004A 0046 0042 003E 003B 0037
0034 0031 002F 002C 0029 0027 0025 0023 0021 001F 001D 001C
001A 0019 0017 0016 0015 0014 0012 0011 0010 000F 000E 000D
'''.split())


def inspect_target_note_stack_domain():
    """Адрес временного SP трёх ветвей ограничения тона, без исполнения самой композиции.

    Документация: ../../../Docs/MusicToneTableIndex.md#временный-sp-для-периода-целевой-ноты
    """
    from skoolkit.simutils import H,L,SP,IFF
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    disk_hash=sha256(disk).hexdigest()
    assert disk_hash==manifest['sha256']=='55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    entry=next(row for row in manifest['entries'] if row['slot']==10)
    raw=(ROOT/'Tools/Disasm/Extracted/Active/10_MUZ1.C.bin').read_bytes()
    assert sha256(raw).hexdigest()==entry['payload_sha256']
    assert raw==disk[entry['offset']:entry['offset']+len(raw)]
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='Music' for row in region['instructions']}
    memory=Memory([0]*65536);memory[0xDB00:0xDB00+len(raw)]=raw
    cpu=Simulator(memory)
    initial=get_registers(dict(HL=0x00A5,DE=0x2468,BC=0x369C,AF=0x5A54,
        IX=0xABCD,IY=0x5C3A,SP=0xBFFE),None,False)
    profiles=[]
    for channel,start,load in (('A',0xE0B2,0xE0B8),('B',0xE1B2,0xE1B8),('C',0xE2B0,0xE2B6)):
        # Проверка всех пяти соседних инструкций по независимому кодированию и оригинальным байтам.
        pc=start
        for operation,encoding in (('LD A,#00','3e00'),('LD L,A','6f'),('ADD HL,HL','29'),
                                    ('LD H,#DD','26dd'),('LD SP,HL','f9')):
            row=code[pc];data=bytes.fromhex(encoding)
            assert row['operation']==operation and row['hex']==encoding and row['slot']==10
            assert raw[row['offset']:row['offset']+len(data)]==data
            pc+=len(data)
        assert pc==load+1 and code[pc]['operation']=='POP HL'
        cases=0;domains=set();memory.recording=False
        for target in range(256):
            memory[start+1]=target
            for high in range(256):
                for iff in (0,1):
                    cpu.registers[:]=initial;r=cpu.registers
                    r[PC]=start;r[H]=high;r[IFF]=iff
                    memory.writes=[];memory.recording=True
                    for _ in range(5):cpu.run()
                    memory.recording=False
                    expected=0xDD00|((target*2)&255)
                    assert r[PC]==load+1 and r[SP]==expected
                    assert r[H]==0xDD and r[L]==((target*2)&255) and r[IFF]==iff
                    assert not memory.writes
                    assert all(r[i]==initial[i] for i in (*range(2,6),*range(8,12),*range(16,24)))
                    domains.add(expected);cases+=1
        assert domains==set(range(0xDD00,0xDE00,2))
        profiles.append(dict(channel=channel,entry=start,SP_load_pc=load,stop_before_POP=load+1,
            cases=cases,loaded_SP_min=min(domains),loaded_SP_max=max(domains),
            distinct_loaded_SP=len(domains),loaded_SP_stride=2))
    expected_memory=[0]*65536;expected_memory[0xDB00:0xDB00+len(raw)]=raw
    for row in profiles:expected_memory[row['entry']+1]=255
    assert list(memory)==expected_memory
    report=dict(passed=True,cases=sum(row['cases'] for row in profiles),profiles=profiles,
        original_disk_sha256=disk_hash,source_music_sha256=sha256(raw).hexdigest(),
        all_target_note_bytes_and_input_H_values=True,IFF_values=[0,1],IFF_preserved=True,
        all_CPU_writes_absent=True,whole_64K_memory_compared_after_series=True,
        target_note_operand_is_explicit_fixture=True,entry_starts_after_slide_arithmetic=True,
        POP_period_read_not_executed=True,original_composition_reaches_these_branches_proved=False,
        IRQ_hardware_or_music_callers_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/MusicTargetNoteStackDomainVerification.json').write_text(
        json.dumps(report,indent=2)+'\n',encoding='utf-8')
    return report


def main():
    raw = (ROOT / 'Tools/Disasm/Extracted/Active/10_MUZ1.C.bin').read_bytes()
    reference = b''.join(value.to_bytes(2, 'little') for value in ASM_PERIODS)
    assert len(ASM_PERIODS) == 96 and raw[0x200:0x2C0] == reference
    assert raw[0xC00:0xC1E] == b'ProTracker 3.6 compilation of '
    assert raw[0xC63:0xC69] == bytes.fromhex('02 03 1C 04 E6 00')
    base = [0xA5] * 65536
    base[0xDB00:0xDB00 + len(raw)] = raw
    memory = Memory(base)
    cpu = Simulator(memory)
    ports = AyPorts(raw)
    cpu.set_tracer(ports)
    initial = get_registers(dict(PC=0xDB00, SP=0xBFFE, HL=0x1357,
                                DE=0x2468, BC=0x369C, AF=0xA55A,
                                IX=0xABCD, IY=0x5C3A,
                                **{'^AF': 0xDEF0, '^HL': 0x1234,
                                   '^DE': 0x5678, '^BC': 0x9ABC}), None, False)
    baseline = None
    for index in range(256):
        memory.recording = False
        memory[:] = base
        memory[0xBFFE:0xC000] = [255, 63]
        memory[0xE763] = index
        cpu.registers[:] = initial
        memory.writes = []
        memory.recording = True
        ports.events = []
        for _ in range(1000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('Не завершён Initialize', index))
        memory.recording = False
        final = list(memory)
        assert final[0xE763] == index and bytes(final[0xDD00:0xDDC0]) == reference
        final[0xE763] = 2
        result = (list(cpu.registers), final, list(memory.writes), list(ports.events))
        if baseline is None:
            baseline = result
        assert result == baseline, index
    report = dict(passed=True, compared_period_words=96, compared_period_bytes=192,
                  period_table_address=0xDD00, player_relative_period_offset=512,
                  header_address=0xE763, module_relative_field_offset=99, original_index=2,
                  table_name='ASM/PSC', period_sha256=sha256(reference).hexdigest(),
                  initialization_cases=256, exact_registers_r_t_ram_writes_and_ports=True,
                  original_module_initialization_only=True,
                  format_reference='https://groups.google.com/g/fido7.zx.spectrum/c/StZ1c9uHVnc/m/cVQD3SrNZ80J',
                  period_reference='https://github.com/oisee/vti/blob/master/trfuncs.pas',
                  reference_constant='PT3NoteTable_ASM', assembly_executed=False,
                  native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/MusicToneTableIndexVerification.json').write_text(
        json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Совпали все 96 периодов ASM/PSC, 256 значений индекса не меняют результат исходной инициализации.')


if __name__ == '__main__':
    main()
