"""Записи старого LDDR в полётные индексы без восстановления повреждённого кода.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#индексы-в-условном-старом-lddr
"""
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import CheckControlsLegacyLoadChain as parent
from skoolkit.simutils import PC,H,L

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    base_memory,base_cpu = parent.RecordedBanks,parent.Simulator
    argv = sys.argv[:]
    historical = ROOT/'Tools/Disasm/Reports/ControlsLegacyWideVectorCountWriteVerification.json'
    previous = historical.read_bytes()
    events = []
    cpus = []

    class ObservedMemory(base_memory):
        def __setitem__(self,address,value):
            if (self.recording and isinstance(address,int) and address in (0x9BCB,0x9BCC)
                    and getattr(self,'cpu',None) is not None and self.cpu.registers[PC]==0xAB3C):
                source = self.cpu.registers[H]*256+self.cpu.registers[L]
                assert 0x8000<=source<0xC000 and address-source==0x080B
                events.append(dict(profile=self.profile,PC=0xAB3C,address=address,
                    physical_bank=2,source=source,source_physical_bank=2,
                    old_value=self.banks[2][address-0x8000],value=value,
                    source_value=self.banks[2][source-0x8000]))
                assert value==events[-1]['source_value']
            super().__setitem__(address,value)

    class ObservedCPU(base_cpu):
        def __init__(self,memory,*args,**kwargs):
            super().__init__(memory,*args,**kwargs)
            memory.cpu,memory.profile = self,len(cpus)
            cpus.append(self)

    parent.RecordedBanks,parent.Simulator = ObservedMemory,ObservedCPU
    sys.argv = [str(Path(parent.__file__)),
        str(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom'),
        '--through-wide-vector-count']
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            parent.main()
        current = json.loads(historical.read_bytes())
    finally:
        parent.RecordedBanks,parent.Simulator = base_memory,base_cpu
        sys.argv = argv
        historical.write_bytes(previous)
    assert current==json.loads(previous) and historical.read_bytes()==previous
    assert len(cpus)==6 and len(events)==4
    for profile in (4,5):
        assert [(row['address'],row['source']) for row in events if row['profile']==profile] == [
            (0x9BCC,0x93C1),(0x9BCB,0x93C0)]
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_sha256=sha256(previous).hexdigest(),
        historical_parent_report_and_result_unchanged=True,
        original_disk_sha256=current['original_disk_sha256'],events=events,
        prepared_legacy_entry_frame_and_CONTROL0_sector_coordinates=True,
        PANEL_profiles_completed=4,CONTROL0_profiles_stopped_inside_LDDR=2,
        original_DOS_and_LDDR_executed=True,repair_of_overwritten_code_performed=False,
        later_wide_motion_not_executed=True,normal_game_reachability_proved=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/LegacyPlayerIndexWritesVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,events=result['events'])))
