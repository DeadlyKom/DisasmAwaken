"""Сбор до #80 и повторная продажа полного грузового байта исходным LANG."""
import json
import argparse
from hashlib import sha256

from CheckActionParameterActivation import flat_action
from CheckActionTextQueueCalls import Memory, Ports
from CheckControlsTextQueue import base_memory
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers, PC, SP
from CheckOriginalTradeScript import LangWorkspaceMemory, make_context
from CheckScreenUpdate import PortTrace, put
from CheckStationFlightCycle import ENTRIES


def collect(old, *, return_cpu=False, capacity=200, kind=0, current=None, empty_cargo=False):
    raw = flat_action()
    banks = [bytearray(0x4000) for _ in range(8)]
    for bank, address in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        banks[bank][:] = raw[address:address + 0x4000]
    banks[1][:] = base_memory()[0xC000:]
    memory = Memory(banks=banks, out7ffd=16)
    cpu = Simulator(memory)
    cpu.set_tracer(Ports(memory))
    memory[0x7318], memory[0x9B1B] = 1, 0
    current = old if current is None else current
    put(memory, 0x9BD2, [current, capacity])
    if empty_cargo:
        put(memory, 0x9BD4, bytes(60))
    memory[0x9BD4 + kind] = old
    put(memory, 0xA100, bytes(6))
    for offset, value in ((10, 4), (16, 77), (17, 1), (18, 0x13), (24, 0), (35, kind)):
        memory[0xA100 + offset] = value
    put(memory, 0xBFFE, [255, 63])
    cpu.registers[:] = get_registers(dict(PC=0x7317, SP=0xBFFE, IX=0xABCD, IY=0x5C3A), None, False)
    for _ in range(7000):
        if cpu.registers[PC] == 0x3FFF:
            break
        cpu.run()
    else:
        raise AssertionError('Сбор не вернулся')
    assert cpu.registers[SP] == 0xC000
    rule = raw[0x741D + kind]
    candidate_current = current if rule & 0xC0 else (current + 1) & 255
    candidate_quantity = (old + 1) & 255
    accepted = (bool(rule & 0xC0) or candidate_current <= capacity) and candidate_quantity < 201
    assert memory[0x9BD4 + kind] == (candidate_quantity if accepted else old)
    assert memory[0x9BD2] == (candidate_current if accepted else current)
    assert bytes(memory[0xA100:0xA102]) == (b'\0\x80' if accepted else b'\0\0')
    result = dict(old=old, amount=1, result=memory[0x9BD4 + kind], current=memory[0x9BD2],
                  limit=memory[0x9BD3], kind=kind, original_rule_byte=rule)
    return (result, cpu) if return_cpu else result


def sell_twice(cargo, *, transferred_cpu=None):
    lang = (ROOT / (ENTRIES[5]['path'] + '.sectors.bin')).read_bytes()
    assert len(lang) == 0x1000
    if transferred_cpu is None:
        _, _, banks = make_context()
        banks[6][:len(lang)] = lang
        memory = LangWorkspaceMemory(banks=[bank.copy() for bank in banks], out7ffd=0x16)
        cpu = Simulator(memory)
    else:
        cpu = transferred_cpu
        memory = cpu.memory
        memory.banks[6][:len(lang)] = lang
        memory.out7ffd(0x16)
        assert memory[0x9852] == cargo
    cpu.set_tracer(PortTrace(cpu))
    memory.registers = cpu.registers
    memory[0x6306], memory[0x983A] = 0x16, 11
    memory[0x7026] = memory[0x7068] = 0
    memory[0x984A], memory[0x9851] = 255, 200
    cleared = ((0x9852, 60), (0x988E, 52), (0x98F6, 14)) if transferred_cpu is None else (
        (0x988E, 52), (0x98F6, 14))
    for address, size in cleared:
        put(memory, address, bytes(size))
    put(memory, 0x984E, b'\0\0')
    memory[0x9555], memory[0x9556] = 10, 5
    if transferred_cpu is None:
        memory[0x9852] = cargo
    put(memory, 0x6E8B, [10, 0])
    put(memory, 0x9CA6, [0xDE, 0xF3])
    put(memory, 0xF3DE, [0x8A, 0x6E, 1, 1])
    memory[0x9A82] = memory[0x6E91] = 0xA7
    outcomes = []
    for turn in range(2):
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, IX=0x2468, IY=0x5C3A), None, False)
        for _ in range(220000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('Сценарий не вернулся', cargo, turn))
        assert cpu.registers[SP] == 0x8000
        assert bytes(memory.banks[6][0xA8F:0x1000]) == lang[0xA8F:0x1000]
        outcomes.append(dict(cargo=memory[0x9852], stock=memory[0x9555],
                             credits=int.from_bytes(memory[0x984E:0x9850], 'little')))
    # Словная сумма от 256 насыщает код остатка до 127, иначе сохраняются младшие семь битов.
    stock = 127 if 10 + cargo >= 256 else (10 + cargo) & 127
    if cargo & 128:
        expected = [dict(cargo=128, stock=stock, credits=5*cargo),
                    dict(cargo=128, stock=stock, credits=5*cargo+640)]
    else:
        expected = [dict(cargo=0, stock=stock, credits=5*cargo)] * 2
    assert outcomes == expected, (cargo, outcomes)
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--all-initial-cargo', action='store_true')
    args = parser.parse_args()
    if args.all_initial_cargo:
        # Проверка двух последовательных исполнений исходного сценария для полного байтового домена груза.
        disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
        manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
        assert sha256(disk).hexdigest() == manifest['sha256']
        entry = ENTRIES[5]
        lang = (ROOT / (entry['path'] + '.sectors.bin')).read_bytes()
        assert lang == disk[entry['offset']:entry['offset'] + len(lang)]
        rows = [dict(initial_cargo=value, turns=sell_twice(value)) for value in range(256)]
        assert sum(row['turns'][1]['credits'] > row['turns'][0]['credits'] for row in rows) == 128
        report = dict(passed=True, original_disk_sha256=manifest['sha256'],
                      LANG_sectors_sha256=sha256(lang).hexdigest(), profiles=rows,
                      all_256_initial_cargo_bytes=True, script_executions=512,
                      fixed_market_stock=10, fixed_price=5, fixed_initial_credits=0,
                      first_turn_residual_is_initial_high_bit=True,
                      bit7_clear_profiles_second_turn_unchanged=128,
                      bit7_set_profiles_second_credit_increment=640,
                      first_turn_market_stock_saturates_for_initial_cargo=list(range(246,256)),
                      original_interpreter_and_trade_script_executed=True,
                      every_physical_cargo_row_exhausted=False, independent_state_fixture_per_initial_byte=True,
                      all_CPU_registers_and_RAM_compared=False, intended_high_bit_purpose_proved=False,
                      docking_and_saved_context_transfer_executed=False,
                      irq_executed=False, assembly_executed=False, native_execution=False)
        (ROOT / 'Tools/Disasm/Reports/OwnedCargoHighBitAllInitialValuesVerification.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        print('512 исполнений LANG: бит 7 сохраняется после продажи, в 128 профилях повторно начислены 640 кредитов.')
        return
    rows = []
    for old in (0, 127):
        pickup = collect(old)
        rows.append(dict(pickup=pickup, sell_all_twice=sell_twice(pickup['result'])))
    report = dict(passed=True, profiles=rows, original_collection_and_lang_instructions=True,
                  original_trade_script_unchanged=True, inter_module_cargo_byte_passed_to_fixture=True,
                  docking_and_saved_context_transfer_executed=False,
                  lang_sector_tail_loaded_as_fixture=True,
                  complete_native_reachability_proved=False, intended_high_bit_purpose_proved=False,
                  irq_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/OwnedCargoHighBitCompositionVerification.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Подтверждены сбор 127+1=#80 и две продажи #80 с кредитами 640 и 1280.')


if __name__ == '__main__':
    main()
