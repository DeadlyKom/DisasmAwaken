"""CPU-ядро ограничения строк при согласованной геометрии и числе выведенных товаров.

Документация: ../../../Docs/TradePanel.md#исполнение-ядра-для-согласованного-домена
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import ROOT, Simulator, get_registers
from CheckTimerGlyphContract import Memory
from InspectZ80 import decoder
from skoolkit.simutils import PC, SP, D


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot']==4)
    baseline = [0]*65536
    source = disk[entry['offset']:entry['offset']+entry['length']]
    baseline[0x6000:0x6000+len(source)] = source
    baseline[0x7FFE:0x8000] = [255,63]
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    rows = [row for group in json.loads(flow_bytes) if group['name']=='Station'
            for row in group['instructions'] if 0xA28F<=row['address']<0xA2A4]
    disassembler = decoder(baseline)
    for row in rows:
        pc,raw = row['address'],bytes.fromhex(row['hex'])
        assert bytes(baseline[pc:pc+len(raw)])==raw
        decoded = disassembler.disassemble(pc,pc+len(raw),'h')
        assert len(decoded)==1 and decoded[0].operation==row['operation'] and bytes(decoded[0].bytes)==raw
    memory = Memory(baseline)
    cpu = Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    cases, maxima, indices, witnesses = 0,Counter(),set(),[]
    for height in range(3,25):
        memory[0xF320] = height
        for base in range(30):
            # Это предпосылка доказанного числового прохода, сам рисователь здесь не исполняется.
            bound = min(30-base,max(1,height-5))
            for count in range(bound+1):
                cpu.registers[:] = get_registers(dict(PC=0xA28F,SP=0x7FFE,IX=0xF31D,
                    DE=count*256+35,AF=0xA5FF),None,False)
                memory.writes = []
                memory.recording = True
                for _ in range(16):
                    if cpu.registers[PC]==0x3FFF:
                        break
                    cpu.run()
                else:
                    raise AssertionError((height,base,count,'Нет возврата'))
                memory.recording = False
                assert not memory.writes and cpu.registers[SP]==0x8000
                limit = (((8*height)&255)-40)&0xF8
                pixel_height = min(count*8,limit)
                assert cpu.registers[D]==pixel_height
                # Надмножество включает успешные строки и высоту при позднем отказе второй проверки.
                possible_rows = set(range(pixel_height//8)) | {pixel_height}
                for row in possible_rows:
                    index = base+row
                    assert index<256
                    indices.add(index)
                    maxima[height] = max(maxima[height],index)
                    if index==163:
                        witnesses.append(dict(height=height,CargoBase=base,assumed_HoverRows=count,
                            CPU_pixel_height=pixel_height,late_failure_row=row,index=index))
                cases += 1
    assert max(indices)==163 and indices.isdisjoint(range(170,174)) and witnesses
    memory[0xF320] = baseline[0xF320]
    assert memory==baseline
    result = dict(passed=True,original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_kernel_sha256=sha256(bytes(baseline[0xA28F:0xA2A4])).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/Station/ClampRowHeight.asm').read_bytes()).hexdigest(),
        memory_helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        original_instructions_checked=len(rows),CPU_cases=cases,
        Height_domain=[3,24],CargoBase_domain=[0,29],HoverRows_bound='0..min(30-base,max(1,height-5))',
        maximum_index=max(indices),maxima_by_Height=dict(maxima),maximum_witnesses=witnesses,
        indices=sorted(indices),map_code_alias_indices=[170,171,172,173],
        row_bound_is_an_explicit_assumption_not_reproved_by_this_kernel=True,
        successful_hit_and_late_failure_outputs_are_a_conservative_superset=True,
        whole_renderer_hover_pointer_ISR_and_script_not_executed=True,
        no_CPU_memory_writes_and_final_64K_preserved=True,
        all_global_writers_and_consistency_preservation_not_proved=True,
        assembly_executed=False,native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ConsistentTradeHoverDomainVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,maximum_index=max(indices),witnesses=witnesses)))


if __name__=='__main__':
    main()
