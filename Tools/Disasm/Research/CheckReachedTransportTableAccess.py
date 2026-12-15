"""Чтения таблиц транспорта в достигнутой продаже корабля после ROM-загрузки.

Документация: ../../../Docs/StationTransportTradeTables.md#достигнутая-продажа-и-чтения-транспорта
"""
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from unittest.mock import patch

import CheckShipSaleMouseOrigin as sale
from InspectRenderHeaderAbsoluteAccesses import absolute_operand
from skoolkit.simutils import A, PC


ROOT = Path(__file__).resolve().parents[3]
SELECTOR = 0x6906
SELECTOR_UPPER = 0xE906


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    original_loader = sale.opening.check_intro_transition
    events = []
    selectors, trade_event_codes = [], []
    snapshot = {}
    started = running = False
    cpu_reference = None

    def loader(*args, **kwargs):
        original_probe = kwargs['cpu_probe']

        def probe(cpu):
            nonlocal cpu_reference
            cpu_reference = cpu
            memory = cpu.memory

            class Watched(type(memory)):
                def observe_selector(self, mode, address, value):
                    if running and started and (address == SELECTOR or address == SELECTOR_UPPER and self.o7ffd & 7 == 5):
                        selectors.append((mode,address,cpu.registers[PC],value))

                def __getitem__(self,address):
                    value = super().__getitem__(address)
                    if running and started and isinstance(address,int) and 0x9802<=address<=0x9838:
                        events.append(('read',address,cpu.registers[PC],value))
                    self.observe_selector('read',address,value)
                    return value

                def __setitem__(self,address,value):
                    if running and started and isinstance(address,int) and 0x9802<=address<=0x9838:
                        events.append(('write',address,cpu.registers[PC],value))
                    self.observe_selector('write',address,value)
                    return super().__setitem__(address,value)

            memory.__class__ = Watched
            # Наблюдение оборачивает исходные CPU-операции до установки внешних наблюдателей.
            # Проверки и снимки вызывающего стенда не попадают в чтения игры.
            for opcode,operation in enumerate(tuple(cpu.opcodes)):
                def execute(operation=operation):
                    nonlocal started,running
                    if cpu.registers[PC]==0x9A59 and memory.o7ffd&7==0 and not started:
                        snapshot['before']=list(memory[0x9802:0x9839])
                        assert memory.banks[5][SELECTOR-0x4000] == 0
                        started=True
                    if started and cpu.registers[PC] == 0x79ED:
                        trade_event_codes.append(cpu.registers[A])
                    running=True
                    try:
                        operation()
                    finally:
                        running=False
                cpu.opcodes[opcode]=execute
            original_probe(cpu)

        kwargs['cpu_probe']=probe
        return original_loader(*args,**kwargs)

    sale_report=reports/'ShipSaleMouseOriginVerification.json'
    previous=sale_report.read_bytes()
    original_write=Path.write_text

    def preserve_sale_report(path, data, *args, **kwargs):
        return len(data) if path==sale_report else original_write(path,data,*args,**kwargs)

    with patch.object(sale.opening,'check_intro_transition',loader), \
            patch.object(Path,'write_text',preserve_sale_report), redirect_stdout(io.StringIO()):
        parent=sale.check()
    assert sale_report.read_bytes()==previous
    assert started and not running and cpu_reference is not None
    snapshot['after']=list(cpu_reference.memory[0x9802:0x9839])
    assert snapshot['before']==snapshot['after']
    assert not any(row[0]=='write' for row in events)
    speeds={0x9805+5*index for index in range(11)}
    skimmer_capacity={0x9825+5*index for index in range(4)}
    unresolved=speeds|skimmer_capacity
    unresolved_events=[row for row in events if row[1] in unresolved]
    assert not unresolved_events,unresolved_events
    assert events, 'Проверка отсутствия чтений должна сопровождаться достигнутыми чтениями таблицы'
    assert Counter(events)==Counter({('read',0x9821,0xC5F5,0xE0):1,
        ('read',0x9822,0xC5F7,0x2E):1,('read',0x9824,0xC605,0):1})
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    station=next(row for row in manifest['entries'] if row['slot']==4)
    assert bytes(snapshot['before'])==disk[station['offset']+0x3802:station['offset']+0x3839]
    flow_bytes=(reports/'ControlFlow.json').read_bytes()
    flow=json.loads(flow_bytes)
    alloc={entry['slot']:entry['offset'] for entry in manifest['entries']}
    selector_operands=[]
    checked=0
    for region in flow:
        for row in region['instructions']:
            raw=bytes.fromhex(row['hex'])
            offset=alloc[row['slot']]+row['offset']
            assert disk[offset:offset+len(raw)]==raw
            checked+=1
            operand=absolute_operand(raw)
            if operand is not None:
                mode,address,width=operand
                if {SELECTOR,SELECTOR_UPPER}.intersection(range(address,address+max(1,width))):
                    selector_operands.append(dict(region=region['name'],PC=row['address'],mode=mode,target=address,bytes=row['hex']))
    assert len(selector_operands)==10 and {row['target'] for row in selector_operands}=={SELECTOR}
    assert {(row['region'],row['PC']) for row in selector_operands if row['mode']=='write'}=={('Station',0x7E1F)}
    assert selectors and all(address==SELECTOR and value==0 for _,address,_,value in selectors)
    assert [(address,pc,value) for mode,address,pc,value in selectors if mode=='write']==[(SELECTOR,0x7E1F,0)], selectors
    assert trade_event_codes==[2], trade_event_codes
    code={row['address']:row for region in flow if region['name']=='Text'
        for row in region['instructions']}
    # Сверка достигнутых читателей с исходными инструкциями LANG на диске.
    for mode,address,pc,value in events:
        row=code[pc]
        file=next(item for item in manifest['entries'] if item['slot']==row['slot'])
        raw=bytes.fromhex(row['hex'])
        assert disk[file['offset']+row['offset']:file['offset']+row['offset']+len(raw)]==raw
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_script_sha256=sha256(Path(sale.__file__).read_bytes()).hexdigest(),
        opening_script_sha256=sha256(Path(sale.opening.__file__).read_bytes()).hexdigest(),
        parent_report_sha256=sha256(previous).hexdigest(),
        original_disk_sha256=sha256(disk).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        observation_starts_at_station_entry=0x9A59,
        cpu_only_scalar_accesses=True,host_observer_reads_excluded=True,
        transport_tables=snapshot,
        observed_accesses=[dict(mode=mode,address=address,PC=pc,value=value,count=count)
            for (mode,address,pc,value),count in sorted(Counter(events).items())],
        unaccessed_speed_addresses=sorted(speeds),
        unaccessed_skimmer_capacity_addresses=sorted(skimmer_capacity),
        transaction=parent['transaction'],
        ship_panel_selector=dict(fixed_address=SELECTOR,upper_alias_in_bank5=SELECTOR_UPPER,
            original_instruction_count=checked, absolute_operands=selector_operands,
            observed=[dict(operation=op,address=address,PC=pc,value=value,count=count)
                      for (op,address,pc,value),count in sorted(Counter(selectors).items())],
            trade_event_codes=trade_event_codes),
        all_transport_bytes_preserved=True,parent_report_byte_identical=True,
        no_trade_fields_or_CPU_context_assigned=True,
        all_other_routes_or_consumers_excluded=False,
        CPU_execution=True,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result=inspect()
    (ROOT/'Tools/Disasm/Reports/ReachedTransportTableAccessVerification.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,accesses=result['observed_accesses'],
        transaction=result['transaction']),ensure_ascii=False))
