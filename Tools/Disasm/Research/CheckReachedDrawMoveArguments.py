"""Фактические аргументы MoveItemToTail в достигнутых корабельных панелях.

Документация: ../../../Docs/MoveDrawItem.md#аргументы-переноса-в-достигнутых-панелях
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckAwakenBasicRun as boot
import CheckStationHardwareIrqStack as scenario
from skoolkit.simutils import PC, SP, H, L, D, E

ROOT = Path(__file__).resolve().parents[3]


def inspect(*, map_panel=False):
    base = boot.Simulator
    calls = []

    class Observed(base):
        def __init__(self,memory,*args,**kwargs):
            super().__init__(memory,*args,**kwargs)
            self.move = None
            for opcode,operation in enumerate(tuple(self.opcodes)):
                def execute(operation=operation):
                    r = self.registers
                    if self.move is not None and (r[PC],r[SP]) == (self.move['return_PC'],self.move['entry_SP']+2):
                        self.move['after'] = self.draw_list()
                        self.move['returned_HL'] = r[H]*256+r[L]
                        self.move = None
                    if r[PC] == 0xBE38 and memory.o7ffd&7 == 0:
                        assert self.move is None
                        assert bytes(self.peek(a) for a in range(0xBE38,0xBE3F)) == bytes.fromhex('D5C5E52AA69C4E')
                        key,candidate = r[D]*256+r[E],r[H]*256+r[L]
                        before = self.draw_list()
                        item = dict(entry_SP=r[SP],return_PC=self.word(r[SP]),
                            key=key,candidate_HL=candidate,candidate_index=self.word(candidate+1),
                            before=before,key_present=key in [row['key'] for row in before['entries']])
                        calls.append(item)
                        self.move = item
                    operation()
                self.opcodes[opcode] = execute

        def peek(self,address):
            address &= 65535
            if address < 0x4000:
                return self.memory.memory[0][address]
            bank = 5 if address < 0x8000 else 2 if address < 0xC000 else self.memory.o7ffd&7
            return self.memory.banks[bank][address&0x3FFF]

        def word(self,address):
            return self.peek(address)+256*self.peek(address+1)

        def draw_list(self):
            head = self.word(0x9CA6)
            entries = []
            for index in range(256):
                pointer = self.word(head+2*index)
                if pointer>>8 == 1:
                    return dict(head=head,entries=entries,terminator=pointer)
                entries.append(dict(pointer=pointer,key=self.word(pointer+1)))
            raise AssertionError('Нет ограничителя в 256 наблюдаемых указателях')

    target = scenario
    if map_panel:
        import CheckStationMapStackOrigin as target
    historical = ROOT/'Tools/Disasm/Reports'/('StationMapStackOriginVerification.json'
        if map_panel else 'StationHardwareIrqStackVerification.json')
    prior = historical.read_bytes()
    boot.Simulator = Observed
    try:
        underlying = target.check() if map_panel else target.inspect()
    finally:
        boot.Simulator = base
        if map_panel:
            historical.write_bytes(prior)
    previous = json.loads(prior)
    historical_changes = sorted(key for key in previous.keys()|underlying.keys()
                                if previous.get(key)!=underlying.get(key))
    if map_panel:
        # Сравнение с отдельным текущим исполнением, прежний отчёт не подменяется новым хешем.
        try:
            current_parent = target.check()
        finally:
            historical.write_bytes(prior)
        assert current_parent == underlying
        assert historical_changes == ['symbols_sha256']
        current_parent_path = ROOT/'Tools/Disasm/Reports/MapDrawMoveCurrentParentVerification.json'
        current_parent_path.write_text(json.dumps(current_parent,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    else:
        assert not historical_changes
    assert historical.read_bytes() == prior
    assert calls and all('after' in row for row in calls)
    for row in calls:
        for stage in ('before','after'):
            keys = [item['key'] for item in row[stage]['entries']]
            assert len(keys) == len(set(keys)) <= (46 if map_panel else 16)
        assert row['key_present'] or row['candidate_index'] == row['key']
    if map_panel:
        assert any(row['return_PC']==0x78CD and row['key']==20 and row['key_present']
                   and row['candidate_index']!=20 for row in calls)
    else:
        assert any(row['return_PC']==0x68E4 and row['key']==26 and row['key_present']
                   and row['candidate_index']!=26 for row in calls)
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        scenario_sha256=sha256(Path(target.__file__).read_bytes()).hexdigest(),
        original_disk_sha256=underlying['original_disk_sha256'],
        historical_parent_report_sha256=sha256(prior).hexdigest(),parent_result_unchanged=True,
        parent_comparison='current_unobserved_run' if map_panel else 'historical_report',
        historical_parent_changed_keys=historical_changes,
        calls=calls,call_count=len(calls),
        observed_maximum_list_length=max(len(row[stage]['entries']) for row in calls for stage in ('before','after')),
        absent_key_calls=sum(not row['key_present'] for row in calls),
        inconsistent_absent_key_candidates=sum(not row['key_present'] and row['candidate_index']!=row['key'] for row in calls),
        observed_return_PCs=sorted({row['return_PC'] for row in calls}),
        CPU_operations_not_modified=True,observations_use_direct_physical_bank_reads=True,
        scene_and_stack_not_assigned=True,all_callers_or_future_frames_covered=False,
        global_list_length_bound_proved=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--map-panel',action='store_true')
    args = parser.parse_args()
    result = inspect(map_panel=args.map_panel)
    report = 'ReachedMapDrawMoveArgumentsVerification.json' if args.map_panel else 'ReachedDrawMoveArgumentsVerification.json'
    (ROOT/'Tools/Disasm/Reports'/report).write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({key:result[key] for key in ('passed','call_count','observed_maximum_list_length',
        'absent_key_calls','inconsistent_absent_key_candidates','observed_return_PCs')}))
