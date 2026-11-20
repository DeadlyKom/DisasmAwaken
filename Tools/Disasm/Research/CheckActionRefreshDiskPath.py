"""Наблюдение LD R,A от подготовки загрузки BASIC до возврата из полёта.

Документация: ../../../Docs/ActionObjectRecords.md#r-на-проверенном-дисковом-пути
"""
from hashlib import sha256
import argparse
from difflib import SequenceMatcher
import json

from CheckBootBankFileReads import check_intro_transition, check_flight_transition
from CheckIntro import ROOT
from CheckMusic import PC
from CheckStationFlightCycle import DISK
from skoolkit.simutils import A, R


class RefreshProbe:
    def __init__(self,initial_bit7=0):
        self.events=[]
        self.phase='initial_BASIC_load'
        self.checkpoints=[]
        self.initial_bit7=initial_bit7
        self.disk_calls=[]
        self.backdrop_selectors=[]

    def attach(self,cpu):
        self.cpu=cpu
        self.original=cpu.after_ED[0x4F]
        self.original_call=cpu.opcodes[0xCD]
        self.original_read_R=cpu.after_ED[0x5F]
        self.ports=cpu.tracer
        # Начальное состояние задаётся до первой инструкции подготовленного RUN, не перед шумовым IRQ.
        assert cpu.registers[R]==0
        cpu.registers[R]=self.initial_bit7<<7
        self.checkpoint('before_BASIC_load')

        def watched():
            registers=cpu.registers
            event=dict(phase=self.phase,pc=registers[PC],A=registers[A],R_before=registers[R])
            if registers[PC]<0x4000:
                event['mapped_ROM_sha256']=sha256(bytes(cpu.memory.memory[0])).hexdigest()
            self.original()
            event['R_after']=registers[R]
            self.events.append(event)

        cpu.after_ED[0x4F]=watched

        def raw_byte(address):
            address &= 65535
            return cpu.memory.memory[address>>14][address & 0x3FFF]

        def watched_call():
            r=cpu.registers;pc=r[PC]
            # Прямое чтение физических массивов не добавляет фиктивных обращений CPU в наблюдатели RAM.
            target=raw_byte(pc+1)+256*raw_byte(pc+2)
            if target==0x3D13:
                key=bytes(raw_byte(address) for address in range(0x5CDD,0x5CE6))
                self.disk_calls.append(dict(phase=self.phase,pc=pc,function_C=r[3],B=r[2],
                    HL=r[6]*256+r[7],DE=r[4]*256+r[5],R=r[R],
                    attempts_before=len(self.ports.attempts),catalogue_key_5CDD_hex=key.hex()))
            self.original_call()

        cpu.opcodes[0xCD]=watched_call

        def watched_read_R():
            pc=cpu.registers[PC]
            self.original_read_R()
            if pc==0x413C:
                self.backdrop_selectors.append(dict(pc=pc,R_result_in_A=cpu.registers[A],
                    selected_low_nibble=cpu.registers[A] & 15,attempts_before=len(self.ports.attempts)))

        cpu.after_ED[0x5F]=watched_read_R

    def after_basic(self,cpu):
        assert cpu is self.cpu
        self.checkpoint('after_BASIC_load')
        self.phase='intro_and_station'

    def checkpoint(self,name):
        r=self.cpu.registers
        self.checkpoints.append(dict(name=name,pc=r[PC],R=r[R],bit7=r[R]>>7))

    def flight(self,cpu,ports,basic,dos,set_rom,*,mark_context):
        assert ports is self.ports
        self.checkpoint('station_before_departure')
        self.phase='departure_hyperjump_and_return'
        result=check_flight_transition(cpu,ports,basic,dos,set_rom,mark_context=mark_context)
        self.checkpoint('after_return_to_station')
        self.disk_sector_attempts=len(ports.attempts)
        self.sector_trace=list(ports.attempts)
        return result

    def positive_control(self):
        cpu=self.cpu;memory=cpu.memory
        saved=list(cpu.registers)
        address=0xB000
        previous=bytes(memory.banks[2][address & 0x3FFF:(address & 0x3FFF)+2])
        event_count=len(self.events)
        self.phase='observer_positive_control'
        try:
            memory.banks[2][address & 0x3FFF:(address & 0x3FFF)+2]=b'\xED\x4F'
            cpu.registers[PC]=address
            cpu.registers[A]=0x95
            cpu.run()
            assert len(self.events)==event_count+1 and cpu.registers[R]==0x95
            event=dict(self.events[-1])
        finally:
            memory.banks[2][address & 0x3FFF:(address & 0x3FFF)+2]=previous
            cpu.registers[:]=saved
            cpu.after_ED[0x4F]=self.original
            cpu.opcodes[0xCD]=self.original_call
            cpu.after_ED[0x5F]=self.original_read_R
        assert list(cpu.registers)==saved
        assert bytes(memory.banks[2][address & 0x3FFF:(address & 0x3FFF)+2])==previous
        return event


def compare_bit_reports():
    reports=ROOT/'Tools/Disasm/Reports'
    names=('ActionRefreshDiskPathVerification.json','ActionRefreshHighBitDiskPathVerification.json')
    raw=[(reports/name).read_bytes() for name in names]
    profiles=[json.loads(data) for data in raw]
    assert all(row['passed'] and row['original_disk_sha256']==sha256(DISK).hexdigest() for row in profiles)
    left,right=([tuple(item) for item in row['sector_trace']] for row in profiles)
    differences=[row for row in SequenceMatcher(None,left,right,autojunk=False).get_opcodes() if row[0]!='equal']
    assert len(differences)==1
    operation,i,j,k,l=differences[0]
    assert operation=='replace' and i==k and j==len(left) and l==len(right)
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entries={row['slot']:row for row in manifest['entries']}
    source_map=json.loads((reports/'SourceMap.json').read_bytes())
    table=next(row for row in source_map if row['path']=='Source/StationBoot/Data/BackdropSizes.asm')
    start=entries[table['slot']]['offset']+table['offset']
    sizes=DISK[start:start+table['length']]
    assert len(sizes)==16 and sha256(sizes).hexdigest()==table['sha256']
    flow=json.loads((reports/'ControlFlow.json').read_bytes())
    code={row['address']:row for region in flow if region['name']=='StationBoot' for row in region['instructions']}
    for pc,op in ((0x413C,'LD A,R'),(0x413E,'AND #0F'),(0x4178,'CALL #3D13')):
        row=code[pc];original=bytes.fromhex(row['hex']);offset=entries[row['slot']]['offset']+row['offset']
        assert row['operation']==op and DISK[offset:offset+len(original)]==original
    chunks=[]
    for bit,profile in enumerate(profiles):
        call=profile['direct_CALL_3D13_entries'][-1]
        selection=profile['station_backdrop_R_selectors'][-1]
        assert (call['pc'],call['function_C'],call['HL'],call['attempts_before'])==(0x4178,5,0xC000,i)
        index=selection['selected_low_nibble'];count=sizes[index]
        assert index==(selection['R_result_in_A'] & 15) and call['B']==count
        first=entries[9]['offset']//256+sum(sizes[:index])
        assert call['DE']==((first//16)<<8)|(first%16)
        expected=[(sector//16,sector%16+1) for sector in range(first,first+count)]
        assert [tuple(row) for row in profile['sector_trace'][i:]]==expected
        chunks.append(dict(initial_R_bit7=bit,selection=selection,backdrop_index=index,
            sectors=count,first_LBA=first,call_DE=call['DE'],
            read_sequence=expected,source_report=names[bit],source_report_sha256=sha256(raw[bit]).hexdigest()))
    result=dict(passed=True,original_disk_sha256=sha256(DISK).hexdigest(),common_sector_prefix=i,
                only_differing_sector_region='final_station_backdrop_read',chunks=chunks,
                backdrop_pack_slot=9,selector_masks_R_with=15,backdrop_size_table_sha256=table['sha256'],
                additional_sector_explained_by_variant_length=True,
                earlier_cause_of_R_low_nibble_difference_proved=False,
                native_execution=False,assembly_executed=False)
    (reports/'ActionRefreshDiskPathComparison.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Различается только последний фон:',[(row['backdrop_index'],row['sectors']) for row in chunks])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--initial-r-bit7',type=int,choices=(0,1),default=0)
    parser.add_argument('--compare-bit-reports',action='store_true')
    args=parser.parse_args()
    if args.compare_bit_reports:
        compare_bit_reports()
        return
    basic=(ROOT/'Tools/Disasm/Research/vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos=(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    probe=RefreshProbe(args.initial_r_bit7)
    result=check_intro_transition(basic,dos,0,mark_context=False,
                                  flight_check=probe.flight,cpu_probe=probe.after_basic,
                                  basic_cpu_probe=probe.attach)
    events=list(probe.events)
    assert all(row['bit7']==args.initial_r_bit7 for row in probe.checkpoints)
    positive=probe.positive_control()
    report=dict(passed=True,original_disk_sha256=sha256(DISK).hexdigest(),
                basic_ROM_sha256=sha256(basic).hexdigest(),TRDOS_ROM_sha256=sha256(dos).hexdigest(),
                checkpoints=probe.checkpoints,executed_LD_R_A=events,
                initial_R_bit7_prepared=args.initial_r_bit7,
                initial_R_assigned_before_first_RUN_instruction=True,
                executed_LD_R_A_count=len(events),disk_sector_attempts=probe.disk_sector_attempts,
                sector_trace=probe.sector_trace,direct_CALL_3D13_entries=probe.disk_calls,
                station_backdrop_R_selectors=probe.backdrop_selectors,
                completed_initial_station_frames=result['completed_station_frames'],
                real_TRDOS_and_modelled_controller_executed=True,
                observer_positive_control=positive,positive_control_RAM_and_registers_restored=True,
                observation_starts_after_BASIC_load=False,initial_BASIC_load_observed=True,
                observation_starts_at_prepared_RUN_editor=True,cold_machine_RESET_executed=False,
                one_intro_input_profile=True,all_game_routes_exhausted=False,
                native_initial_R_bit7_proved=False,assembly_executed=False,native_execution=False)
    name='ActionRefreshHighBitDiskPathVerification.json' if args.initial_r_bit7 else 'ActionRefreshDiskPathVerification.json'
    (ROOT/'Tools/Disasm/Reports'/name).write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Дисковой путь завершён. LD R,A:',len(events),'контроль наблюдателя пройден.')


if __name__=='__main__':main()
