"""Нулевой режим SetPrimarySelection из исходного сценария продажи корабля.

Документация: ../../../Docs/ShipTrade.md#источник-shipindex-ff-в-исходном-сценарии
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import CheckOriginalShipTrade as scenario
from skoolkit.simutils import PC, A, xA


ROOT = Path(__file__).resolve().parents[3]


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    shared_report = reports / 'OriginalShipTradeVerification.json'
    retained = shared_report.read_bytes()
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    payloads = {}
    for slot in (4, 5, 6):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        path = entry['path'] + '.bin'
        raw = (ROOT / path).read_bytes()
        assert raw == disk[entry['offset']:entry['offset'] + entry['length']]
        payloads[path] = sha256(raw).hexdigest()
    stores = []
    open_calls = 0
    original_simulator = scenario.Simulator

    class ObservedSimulator(original_simulator):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            pending = None
            for opcode, original in enumerate(tuple(self.opcodes)):
                def execute(original=original):
                    nonlocal pending, open_calls
                    memory, r = self.memory, self.registers
                    pc = r[PC]
                    if memory.o7ffd & 7 == 6:
                        if pc == 0xC199:
                            assert pending is None
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('cd1daa')
                            pending = dict(event=memory[0x983A], original_ShipIndex=memory[0x9849],
                                alternate_A_mode=r[xA], entry_PC=pc,
                                row=memory.banks[4][0x2146], base=memory.banks[4][0x2148])
                            open_calls += 1
                        if pc == 0xC1A3:
                            assert pending is not None
                            assert bytes(memory[pc:pc + 3]) == bytes.fromhex('324998')
                            pending.update(writer_PC=pc, written_A=r[A], writer_F=r[1])
                            original()
                            assert memory[0x9849] == pending['written_A']
                            stores.append(pending)
                            pending = None
                            open_calls -= 1
                            return
                    original()
                self.opcodes[opcode] = execute

    scenario.Simulator = ObservedSimulator
    try:
        scenario.main()
        underlying = json.loads(shared_report.read_bytes())
    finally:
        scenario.Simulator = original_simulator
        shared_report.write_bytes(retained)
    assert open_calls == 0 and underlying['passed']
    assert underlying == json.loads(retained)
    sale = [row for row in stores if row['event'] == 2]
    purchase = [row for row in stores if row['event'] == 1]
    assert len(sale) == 294 and purchase
    assert len(sale) + len(purchase) == len(stores)
    assert all(row['alternate_A_mode'] == 0 and row['written_A'] == 255 for row in sale)
    assert {row['original_ShipIndex'] for row in sale} == set(range(7))
    assert all(row['alternate_A_mode'] != 0 and row['written_A'] == ((row['row'] + row['base']) & 255)
        for row in purchase)
    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], payload_sha256=payloads,
        original_scenario_producer_sha256=sha256(Path(scenario.__file__).read_bytes()).hexdigest(),
        underlying_verification=underlying, retained_standard_report_sha256=sha256(retained).hexdigest(),
        original_scenario_result_unchanged=True, standard_report_restored_byte_for_byte=True,
        event_counts=dict(Counter(row['event'] for row in stores)), selection_stores=stores,
        sale_setter_mode_zero_and_result_FF=True,
        original_script_and_interpreter_executed=True,
        observer_assigned_RAM_registers_or_modes=False,
        fixture_trade_state_prepared_by_parent_model=True,
        complete_UI_sale_or_departure_executed=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'ShipSaleSelectionOriginVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Исходный сценарий: продаж', len(sale), 'покупок', len(purchase),
          'при продаже режим A\u2032=0 и ShipIndex=FF.')
    return result


if __name__ == '__main__':
    check()
