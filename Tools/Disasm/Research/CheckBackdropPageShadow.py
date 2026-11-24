"""Текущий CPU-прогон 16 исходных фонов, собственные записи HR и тень страницы.

Документация: ../../../Docs/ContractMap.md#распаковка-исходных-станционных-фонов
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckRowHighlight import make_context
from CheckScreenUpdate import put
from CheckMusic import Simulator,PC,SP,get_registers
from PackedResourceCodec import decode
from skoolkit.pagingtracer import SliceableMemory

ROOT = Path(__file__).resolve().parents[3]
BLOCKS = {0x9F18,0x9F9C,0x9FB5}
SCALARS = {0x9F3B,0x9FBC,0x9FE7,0x9FE9,0xA00E}


def check():
    reports = ROOT/'Tools/Disasm/Reports'
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    flow_bytes = (reports/'ControlFlow.json').read_bytes()
    flow = json.loads(flow_bytes)
    code = {r['address']:r for g in flow if g['name']=='Station' for r in g['instructions']}
    prefix = [r for g in flow if g['name']=='StationBoot' for r in g['instructions'] if 0x417B<=r['address']<0x4184]
    assert [r['operation'] for r in prefix]==['LD HL,#C000','LD DE,#C000','CALL #9EFF']
    code.update({r['address']:r for r in prefix})
    direct = [(g['name'],r['address']) for g in flow for r in g['instructions']
              if r['operation'].startswith(('CALL ','JP ')) and r['operation'].endswith('#9EFF')]
    assert direct==[('StationBoot',0x4181)]
    for pc,row in code.items():
        if 0x9EFF<=pc<0xA020 or pc in {r['address'] for r in prefix}:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset']+row['offset']
            assert disk[offset:offset+len(raw)]==raw
    screens_bytes = (reports/'Screens.json').read_bytes()
    screens = [s for s in json.loads(screens_bytes) if s['slot']==9]
    assert len(screens)==16
    _,_,banks = make_context()

    class Memory(SliceableMemory):
        recording = False

        def __setitem__(self,address,value):
            if self.recording:
                assert isinstance(address,int)
                self.writes.append((self.cpu.registers[PC],address,value))
            return super().__setitem__(address,value)

    memory = Memory(banks=[bytearray(b) for b in banks],out7ffd=0x13)
    cpu = Simulator(memory,config={'fast_ldir':False,'fast_djnz':False})
    memory.cpu = cpu
    for row in prefix:
        put(memory,row['address'],bytes.fromhex(row['hex']))
    totals = Counter()
    destinations = {pc:set() for pc in BLOCKS|SCALARS}
    profiles = []
    for screen in screens:
        offset = entries[9]['offset']+screen['offset']
        packed = disk[offset:offset+screen['allocated_size']]
        raw = packed[:screen['packed_size']]
        assert raw[:2]==b'HR' and int.from_bytes(raw[2:4],'little')==screen['unpacked_size']==6912
        assert int.from_bytes(raw[4:6],'little')==len(raw)
        expected = decode(raw)['data']
        assert len(expected)==6912
        # Подготовка только локального вызова, секторы исходного фона заменяют дисковое чтение.
        memory.out7ffd(0x13)
        put(memory,0xC000,packed)
        memory[0x6306] = 0x13
        cpu.registers[:] = get_registers(dict(PC=0x417B,SP=0x5FFE,IY=0x5C3A),None,False)
        memory.writes = []
        memory.recording = True
        try:
            for steps in range(600000):
                pc = cpu.registers[PC]
                if pc==0x4184:
                    break
                row = code[pc]
                body = bytes.fromhex(row['hex'])
                assert bytes(memory[pc:pc+len(body)])==body
                cpu.run()
            else:
                raise AssertionError(('unpack_instruction_limit',screen['index'],hex(pc)))
        finally:
            memory.recording = False
        assert cpu.registers[SP]==0x5FFE and memory.o7ffd==memory[0x6306]==0x13
        assert bytes(memory[0xC000:0xDB00])==expected
        assert not any(address==0x6306 for _,address,_ in memory.writes)
        per_site = Counter()
        for pc,address,value in memory.writes:
            if pc in destinations:
                assert 0xC000<=address<0xDB00
                totals[pc] += 1
                per_site[pc] += 1
                destinations[pc].add(address)
            else:
                # Остальные записи модели принадлежат временным словам CPU-стека.
                assert 0x5FD0<=address<0x5FFE,(hex(pc),hex(address))
        moved = [(a,v) for pc,a,v in memory.writes if pc==0x9F18]
        relocated = 0xDB00-len(raw)
        assert moved==[(relocated+i,raw[i]) for i in range(len(raw)-1,0,-1)]
        profiles.append(dict(index=screen['index'],packed_size=len(raw),output_sha256=sha256(expected).hexdigest(),
            instructions=steps,own_writes_by_PC={f'{pc:04X}':n for pc,n in sorted(per_site.items())},
            page_shadow_preserved=True))
    assert all(totals[pc]>0 for pc in destinations)
    assert {pc:totals[pc] for pc in BLOCKS}=={0x9F18:59378,0x9F9C:78615,0x9FB5:867}
    dependencies = ('CheckRowHighlight.py','CheckScreenUpdate.py','CheckMusic.py','PackedResourceCodec.py',
        'vendor/skoolkit-10.1/skoolkit/simulator.py','vendor/skoolkit-10.1/skoolkit/pagingtracer.py',
        'vendor/skoolkit-10.1/skoolkit/simutils.py')
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        dependencies_sha256={p:sha256((Path(__file__).parent/p).read_bytes()).hexdigest() for p in dependencies},
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow_bytes).hexdigest(),
        screens_sha256=sha256(screens_bytes).hexdigest(),profiles=profiles,
        block_sites=sorted(BLOCKS),scalar_sites=sorted(SCALARS),
        domains=[dict(PC=pc,first=min(destinations[pc]),last=max(destinations[pc]),writes=totals[pc])
                 for pc in sorted(destinations)],
        all_actual_own_writes_in_C000_DAFF=True,all_stack_writes_in_5FD0_5FFD=True,
        prepared_source_and_destination=0xC000,prepared_page=0x13,prepared_shadow=0x13,
        direct_registered_callers=[dict(region=g,PC=pc) for g,pc in direct],
        full_boot_order_disk_reads_or_IRQ_executed=False,arbitrary_stream_or_call_context_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/BackdropPageShadowVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,backgrounds=len(result['profiles']),shadow_preserved=True)))
