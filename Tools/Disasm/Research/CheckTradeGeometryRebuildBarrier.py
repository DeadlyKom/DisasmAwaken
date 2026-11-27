"""Возврат успешной геометрии торговой панели до обязательного RebuildInterface.

Документация: ../../../Docs/TradePanel.md#перестроение-после-успешной-геометрии
"""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from CheckMusic import ROOT, Simulator, get_registers
from CheckTimerGlyphContract import Memory
from skoolkit.simutils import PC, SP, F


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot']==4)
    baseline = [0]*65536
    source = disk[entry['offset']:entry['offset']+entry['length']]
    baseline[0x6000:0x6000+len(source)] = source
    # Общий префикс станции переносится загрузчиком из файловых 05CE..2237 к 6322..7F8B.
    baseline[0x6322:0x7F8C] = source[0x5CE:0x2238]
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    code = {row['address']:row for group in json.loads(flow_bytes) if group['name']=='Station'
            for row in group['instructions']}
    # Проверка реальных внешних CALL и их адресов возврата до подготовки модельной рамки.
    assert code[0x6FF1]['operation']=='CALL #CBEB' and code[0x6FF4]['operation']=='RET C'
    assert code[0xCC13]['operation']=='CALL NZ,#C87C' and code[0xCC16]['operation']=='RET C'
    assert code[0xCC1D]['operation']=='JP NZ,#C87C'
    assert code[0x9AE4]['operation']=='CALL #9DBA' and code[0x9AE7]['operation']=='JP #9A81'
    assert code[0x9A84]['operation']=='CALL Z,#9C77'
    memory = Memory(baseline)
    cpu = Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    cases, traces = 0,Counter()
    for after_draw, old_enabled, saved_A in product((False,True),range(256),range(256)):
        # FPointerGuardFrame снимается в порядке BC, DE, HL, AF, IX.
        words = [0x579B,0x2468,0x1357,(saved_A<<8)|0xA5,0xF31D]
        if after_draw:
            words.append(0xCC16)
        words.extend((0x6FF4,0x9AE7))
        stack = 0x8000-2*len(words)
        memory.recording = False
        memory[stack:0x8000] = b''.join(word.to_bytes(2,'little') for word in words)
        memory[0x9A82] = old_enabled
        cpu.registers[:] = get_registers(dict(PC=0xCA04,SP=stack),None,False)
        memory.writes = []
        memory.recording = True
        visited = []
        for _ in range(32):
            pc = cpu.registers[PC]
            if pc==0x9C77:
                break
            assert pc in code
            raw = bytes.fromhex(code[pc]['hex'])
            assert bytes(memory[pc:pc+len(raw)])==raw,(hex(pc),code[pc]['operation'])
            visited.append(pc)
            cpu.run()
        else:
            raise AssertionError(('Нет входа RebuildInterface',after_draw,old_enabled,saved_A))
        memory.recording = False
        assert memory[0x9A82]==0 and cpu.registers[SP]==0x7FFE and cpu.registers[F]&0x40
        assert memory.writes==[(0x9A82,0),(0x7FFE,0x87),(0x7FFF,0x9A)]
        assert not {0x9A87,0x9A88,0x9A8F}&set(visited)
        traces[tuple(visited)] += 1
        cases += 1
    assert cases==131072 and len(traces)==2
    memory[0x7FF0:0x8000] = baseline[0x7FF0:0x8000]
    memory[0x9A82] = baseline[0x9A82]
    assert memory==baseline
    paths = ('FinishGeometry','RepaintItemCore','HandleTradePanelClick','MainLoop','DispatchInterfaceEvent')
    result = dict(passed=True,cases=cases,original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        source_game_file_sha256={name:sha256((ROOT/'Source/Station'/f'{name}.asm').read_bytes()).hexdigest() for name in paths},
        helper_sha256=sha256(Path(__file__).with_name('CheckTimerGlyphContract.py').read_bytes()).hexdigest(),
        old_EventEnabled_domain=list(range(256)),restored_A_domain=list(range(256)),
        return_shapes=['RepaintItemCore.AlreadyLast tail','RepaintItemCore.AfterDraw CALL'],
        traces=[dict(PCs=list(path),cases=count) for path,count in traces.items()],
        real_instruction_returns_through_trade_handler_and_MainLoop_executed=True,
        frame_guard_and_outer_call_words_prepared_not_produced_by_full_tracker=True,
        common_prefix_relocation=dict(file_start=0x5CE,file_end=0x2238,runtime_start=0x6322,runtime_end=0x7F8C),
        actual_boot_copy_not_executed=True,
        stopped_before_RebuildInterface_body_HALT_periodic_and_hover=True,
        redraw_refresh_of_HoverRows_not_proved=True,
        all_callers_and_interfering_writers_not_exhausted=True,
        IRQ_executed=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/TradeGeometryRebuildBarrierVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,cases=cases,traces=result['traces'])))


if __name__=='__main__':
    main()
