"""Старое значение Mode до малого возврата либо передачи в большой круг.

Документация: ../../../Docs/ControlsCircleWork.md#инициализация-mode-в-двух-входах
"""
from hashlib import sha256
import json

from CheckIntro import ROOT
from CheckActionParameterActivation import RecordedBanks
from CheckControlsTextQueue import base_memory
from CheckMusic import PC, SP, Simulator, get_registers
from CheckScreenUpdate import PortTrace
from CheckStationFlightCycle import payload


class ModeMemory(RecordedBanks):
    watching=False

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.accesses=[]

    def __getitem__(self, address):
        value=super().__getitem__(address)
        if self.watching and address==0xD18C and self.o7ffd & 7==1:
            self.accesses.append(('read',self.cpu.registers[PC],value))
        return value

    def __setitem__(self, address, value):
        if self.watching and address==0xD18C and self.o7ffd & 7==1:
            self.accesses.append(('write',self.cpu.registers[PC],value))
        super().__setitem__(address,value)


def run(banks,entry,radius,old_mode):
    memory=ModeMemory(banks=[bank.copy() for bank in banks],out7ffd=17)
    for address,value in ((0xD17D,32),(0xD17E,64),(0xD17F,0),(0xD180,radius),
                          (0xD18C,old_mode),(0xCEF9,0),(0xD240,0xAA),(0xD241,0x55),
                          (0xBFFE,255),(0xBFFF,63)):
        memory[address]=value
    cpu=Simulator(memory);memory.cpu=cpu
    ports=PortTrace(cpu);cpu.set_tracer(ports)
    cpu.registers[:]=get_registers({'PC':entry,'SP':0xBFFE,'HL':0x1357,'DE':0x2468,'BC':0x369C,
        'AF':0xA55A,'^HL':0x1234,'^DE':0x5678,'^BC':0x9ABC,'^AF':0xDEF0,'IX':0xABCD,'IY':0x5C3A},None,False)
    memory.watching=True
    for _ in range(5000):
        if cpu.registers[PC] in (0x3FFF,0xD232):break
        cpu.run()
    else:raise AssertionError(('Не достигнута граница',entry,radius,old_mode))
    memory.watching=False
    assert not ports.writes
    if radius<9:
        assert cpu.registers[PC]==0x3FFF and cpu.registers[SP]==0xC000
        assert memory.accesses==[]
    else:
        assert cpu.registers[PC]==0xD232 and cpu.registers[SP]==0xBFFE
        assert memory.accesses==[('write',0xD221 if entry==0xD21A else 0xD22F,int(entry==0xD227))]
    return memory,list(cpu.registers)


def main(radii=(8,9), output_name='CircleModeEntryInitializationVerification'):
    radii=tuple(radii)
    assert radii and len(set(radii))==len(radii) and all(0<=radius<256 for radius in radii)
    assert output_name in ('CircleModeEntryInitializationVerification',
                           'CircleModeAllRadiusInitializationVerification')
    flat=base_memory();original=payload(22)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    file=next(row for row in manifest['entries'] if row['slot']==22)
    assert len(original)==file['length']
    assert original==disk[file['offset']:file['offset']+file['length']]
    assert bytes(flat[0xC000:0xC000+len(original)])==original
    banks=[bytearray([0xA0+page]*0x4000) for page in range(8)]
    for bank,address in ((5,0x4000),(2,0x8000),(1,0xC000)):
        banks[bank][:]=bytes(flat[address:address+0x4000])
    cases=0
    for entry in (0xD21A,0xD227):
        for radius in radii:
            baseline,registers=run(banks,entry,radius,0)
            for old_mode in range(256):
                actual,actual_registers=run(banks,entry,radius,old_mode)
                expected=[bank.copy() for bank in baseline.banks]
                if radius<9:expected[1][0x118C]=old_mode
                assert actual.banks==expected,(entry,radius,old_mode)
                assert actual_registers==registers,(entry,radius,old_mode)
                cases+=1
    # Наблюдатель проверяется после профилей, запись прежнего значения не меняет RAM.
    actual.watching=True
    value=actual.banks[1][0x118C]
    actual[0xD18C]=value
    assert actual[0xD18C]==value
    actual.watching=False
    assert [row[0] for row in actual.accesses[-2:]]==['write','read']
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        original_CONTROL0_payload_sha256=sha256(original).hexdigest(),
        cases=cases,baseline_cases=2*len(radii),entries=[0xD21A,0xD227],radii=list(radii),old_Mode_values=256,
        fixed_geometry=dict(x=64,y=32,flags=0,small_mode=0,pattern=0x55AA),
        no_Mode_reads_before_observed_boundaries=True,main_large_entry_stores=0,
        alternate_large_entry_stores=1,small_return_preserves_old_Mode_without_read=True,
        full_eight_bank_RAM_compared=True,complete_CPU_arrays_including_R_and_time_equal=True,
        observer_positive_control_passed=True,large_circle_executed=False,
        arbitrary_geometry_products_exhausted=False,interrupts_executed=False,
        alternate_entry_runtime_caller_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports'/f'{output_name}.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(cases,'профилей двух входов: прежний Mode не читается, большой путь задаёт 0 либо 1, малый сохраняет байт.')


if __name__=='__main__':main()
