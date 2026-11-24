"""Два исходных POP модели, все индексы, обе ветви и две страницы ROM.

Документация: ../../../Docs/PreviewQueueBuild.md#cpu-проверка-двух-pop-модели
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from CheckAwakenBasicRun import BasicLoadMemory, Simulator
from skoolkit.simutils import A, B, C, H, L, PC, SP
from InspectPreviewModelSPReads import inspect as inspect_domain

ROOT = Path(__file__).resolve().parents[3]


class ObservedMemory(BasicLoadMemory):
    recording = False

    def __getitem__(self,address):
        value = super().__getitem__(address)
        if self.recording and isinstance(address,int) and self.current_pc in (0xED3F,0xED41):
            if address in (self.entry_sp,(self.entry_sp+1)&65535):
                self.reads.append((self.current_pc,address,value))
        return value

    def __setitem__(self,address,value):
        if self.recording:
            assert isinstance(address,int)
            self.writes.append((self.current_pc,address,value))
        return super().__setitem__(address,value)


def check():
    domain = inspect_domain()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(e for e in manifest['entries'] if e['slot']==6)
    data = disk[entry['offset']:entry['offset']+entry['length']]
    assert len(data)==15978
    allocated = disk[entry['offset']:entry['offset']+entry['allocated_length']]
    assert len(allocated)==16128
    assert [g['target'] for g in domain['target_groups'] if g['target']>=0xC000+len(allocated)]==[0xFF00]
    rom_path = ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/128.rom'
    rom = rom_path.read_bytes()
    assert len(rom)==32768
    assert sha256(rom).hexdigest()=='c1ff621d7910105d4ee45c31e9fd8fd0d79a545c78b66c69a562ee1ffbae8d72'
    fixed = {5:bytes([0xA5])*16384,2:bytes([0x5A])*16384}
    headers = Counter()
    zero_headers = Counter()
    cases = reads = writes = 0
    for rom_page in (0,1):
        for alternate,depth_high in ((True,0),(False,31)):
            for input_offset in range(256):
                selected = (input_offset+2*alternate)&255
                pointer = int.from_bytes(data[0x1000+selected:0x1002+selected],'little')
                reference_upper = bytearray([0x96])*16384
                reference_upper[:len(allocated)] = allocated
                reference_upper[0xEFB] = selected

                def reference(address):
                    if address<0x4000:
                        return rom[16384*rom_page+address]
                    if address<0x8000:
                        return fixed[5][address-0x4000]
                    if address<0xC000:
                        return fixed[2][address-0x8000]
                    return reference_upper[address-0xC000]

                expected_header = reference(pointer)+256*reference((pointer+1)&65535)
                memory = ObservedMemory()
                memory.roms = (list(rom[:16384]),list(rom[16384:]))
                memory.banks[4][:] = [0x96]*16384
                memory.banks[4][:len(allocated)] = allocated
                memory.banks[5][:] = fixed[5]
                memory.banks[2][:] = fixed[2]
                memory.out7ffd(4+16*rom_page)
                memory[0xCEFB] = input_offset
                cpu = Simulator(memory,{'PC':0xED2B,'SP':0x5FFF,'A':depth_high})
                memory.registers = cpu.registers
                memory.reads,memory.writes = [],[]
                steps = 0
                while cpu.registers[PC]!=0xED42:
                    assert steps<16
                    memory.current_pc,memory.entry_sp = cpu.registers[PC],cpu.registers[SP]
                    memory.recording = True
                    try:
                        cpu.run()
                    finally:
                        memory.recording = False
                    steps += 1
                assert cpu.registers[H]*256+cpu.registers[L]==pointer
                assert cpu.registers[B]*256+cpu.registers[C]==expected_header
                assert cpu.registers[SP]==(pointer+2)&65535
                assert memory.o7ffd==4+16*rom_page
                expected_reads = Counter(((0xED3F,0xD000+selected,data[0x1000+selected]),
                    (0xED3F,0xD001+selected,data[0x1001+selected]),
                    (0xED41,pointer,reference(pointer)),
                    (0xED41,(pointer+1)&65535,reference((pointer+1)&65535))))
                assert Counter(memory.reads)==expected_reads,(rom_page,input_offset,alternate,memory.reads)
                assert memory.writes==([(0xED35,0xCEFB,selected)] if alternate else [])
                headers[rom_page,expected_header] += 1
                if pointer==0:
                    zero_headers[rom_page,expected_header] += 1
                cases += 1
                reads += len(memory.reads)
                writes += len(memory.writes)
    assert (cases,reads,writes)==(1024,4096,512)
    assert sum(zero_headers.values())==844
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        domain_producer_sha256=domain['producer_sha256'],control_flow_sha256=domain['control_flow_sha256'],
        original_disk_sha256=domain['original_disk_sha256'],
        memory_helper_sha256=sha256((Path(__file__).parent/'CheckAwakenBasicRun.py').read_bytes()).hexdigest(),
        simulator_sha256=sha256((Path(__file__).parent/'vendor/skoolkit-10.1/skoolkit/simulator.py').read_bytes()).hexdigest(),
        paging_model_sha256=sha256((Path(__file__).parent/'vendor/skoolkit-10.1/skoolkit/pagingtracer.py').read_bytes()).hexdigest(),
        ROM_path=rom_path.relative_to(ROOT).as_posix(),ROM_sha256=sha256(rom).hexdigest(),
        cases=cases,actual_POP_byte_reads=reads,actual_RAM_byte_writes=writes,
        only_RAM_writer=dict(PC=0xED35,address=0xCEFB,when='alternate_pointer_branch'),
        zero_pointer_headers=[dict(ROM_page=p,header=h,cases=n) for (p,h),n in sorted(zero_headers.items())],
        all_headers=[dict(ROM_page=p,header=h,cases=n) for (p,h),n in sorted(headers.items())],
        fixed_RAM_is_explicit_fixture=dict(bank5=0xA5,bank2=0x5A),
        unloaded_upper_RAM_fixture=dict(start=0xFF00,end_inclusive=0xFFFF,value=0x96),
        original_allocated_sector_bytes_loaded=len(allocated),
        allocated_bytes_sha256=sha256(allocated).hexdigest(),
        selected_upper_bank=4,entry_SP=0x5FFF,stop_PC=0xED42,
        header_scaling_rendering_IRQ_and_native_reachability_not_executed=True,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = check()
    (ROOT/'Tools/Disasm/Reports/PreviewModelSPReadsVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('passed','cases','actual_POP_byte_reads','zero_pointer_headers')},ensure_ascii=False))
