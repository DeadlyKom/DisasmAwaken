"""Условная копия #8F и выбор порога UpdateObjects на той же RAM.

Документация: ../../../Docs/ActionLinkFlagWrites.md
"""
import hashlib
import json

from CheckActionObjectStreamStorage import (
    ROOT, RecordTailStorage, Simulator, PC, SP, PortTrace, put, trace_flight, packet,
)
from skoolkit.simutils import A, F, C, H, L


def inspect(*, continue_dispatch=False):
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    source = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    offset = entries[17]['offset']
    assert source == disk[offset:offset + 0xA000]
    parameter_writes = []
    wide_target_writes = []
    wide_target_fields = {0xA126 + 64 * index: index for index in range(26)}

    class ThresholdStorage(RecordTailStorage):
        startup_registers = None

        def __setitem__(self, address, value):
            if (self.recording and self.registers is not None and isinstance(address, int)
                    and address in wide_target_fields):
                wide_target_writes.append(dict(pc=self.registers[PC], address=address,
                    record_index=wide_target_fields[address], value=value,
                    source_address=self.registers[H]*256+self.registers[L], page=self.o7ffd))
            if (isinstance(address, int) and address in (0xF798, 0xF79C)
                    and self.o7ffd & 7 == 0 and self.startup_registers is not None):
                parameter_writes.append(dict(pc=self.startup_registers[PC], address=address, value=value))
            super().__setitem__(address, value)

    memory = ThresholdStorage(out7ffd=0x10)
    put(memory, 0x6000, source)
    boot = Simulator(memory, {'PC': 0x6000, 'SP': 0x5FFF, 'IY': 0x5C3A})
    memory.startup_registers = boot.registers
    startup = trace_flight(['--frames', '2'], boot_simulator=boot, save_reports=False)
    assert startup['reason'] == 'requested_frame_entries' and boot.registers[PC] == 0xA85E
    memory.out7ffd(0x14)
    snapshot = bytes(memory[0:0x10000])
    pointer = snapshot[0x9E8F] | snapshot[0x9E90] << 8
    expected_copy, _, _ = packet(snapshot, pointer)
    assert pointer == 0x64CF and len(expected_copy) == 652
    memory.out7ffd(0x10)
    put(memory, 0x5FFE, (0xFF, 0x3F))
    copy = Simulator(memory, {'PC': 0xAAE2, 'SP': 0x5FFE, 'HL': 0x8F})
    ports = PortTrace(copy)
    copy.set_tracer(ports)
    memory.writes = []
    memory.written = set()
    memory.old_reads = []
    memory.targets = set(range(0x9F1C, 0xA1A8))
    memory.recording = True
    memory.observe_link = True
    memory.link_write = None
    memory.registers = copy.registers
    for _ in range(10000):
        if copy.registers[PC] == 0x3FFF:
            break
        copy.run()
    else:
        raise AssertionError('Копировщик не вернулся')
    memory.recording = False
    assert copy.registers[SP] == 0x6000 and memory.o7ffd == 0x10
    assert bytes(memory[0x9F1C:0xA1A8]) == expected_copy
    assert memory.written == memory.targets and not memory.old_reads
    assert memory.link_write['pc'] == 0xAB0E and memory.link_write['value'] == 0x28
    assert ports.writes == [(0x7FFD, 0x14), (0x7FFD, 0x10)]
    # Проверка всех перекрытых полей индекса по независимым смещениям полного потока.
    expected_fields=[address for address in wide_target_fields if 0x9F1C<=address<0xA1A8]
    assert expected_fields==[0xA126,0xA166,0xA1A6]
    assert [row['address'] for row in wide_target_writes]==expected_fields
    for row in wide_target_writes:
        relative=row['address']-0x9F1C
        assert row['value']==expected_copy[relative]==memory[row['address']]
        assert row['source_address']==pointer+relative
        assert row['page']==0x14 and row['pc']==0xAB0E
    copy_wide_target_writes=list(wide_target_writes)
    memory.startup_registers = None
    fields = dict(LinkFlags=memory[0xA10C], LinkedIndex=memory[0xA10B],
                  ClassCode=memory[0xA112], EffectReserve=memory[0xA113],
                  StateCode=memory[0xA10A])
    assert fields['LinkFlags'] == 0x28 and fields['ClassCode'] == 0x2F
    before = [bytes(bank) for bank in memory.banks]
    flow = json.loads((reports / 'ControlFlow.json').read_bytes())
    code = {row['address']: row for region in flow if region['name'] == 'Action'
            for row in region['instructions']}
    modified = json.loads((reports / 'ModifiedCode.json').read_bytes())
    threshold_writers = [row for row in modified if row.get('target_slot') == 17
                         and row.get('target') in (0xF798, 0xF79C)]
    assert {row['target'] for row in threshold_writers} == {0xF798, 0xF79C}
    for writer in threshold_writers:
        row = code[writer['writer']]
        raw = bytes.fromhex(row['hex'])
        physical = entries[row['slot']]['offset'] + row['offset']
        assert raw == disk[physical:physical + len(raw)]
        assert row['operation'] == f"LD (#{writer['target']:04X}),A"
    assert any(row['pc'] == 0xAC68 and row['address'] == 0xF798 and row['value'] == 22
               for row in parameter_writes)
    modified_bytes = []
    probe = Simulator(memory, {'PC': 0xF759, 'SP': 0x5FFE, 'IX': 0xA100, 'IY': 0x5C3A})
    path = []
    for _ in range(48):
        pc = probe.registers[PC]
        if pc in (0xF7BC, 0xF7E6):
            break
        row = code[pc]
        raw = bytes.fromhex(row['hex'])
        physical = entries[row['slot']]['offset'] + row['offset']
        assert raw == disk[physical:physical + len(raw)]
        for i, value in enumerate(raw):
            if memory[pc + i] != value:
                assert pc + i in (0xF798, 0xF79C)
                assert any(row['target'] == pc + i for row in threshold_writers)
                modified_bytes.append(dict(address=pc + i, disk=value, runtime=memory[pc + i]))
        path.append(pc)
        probe.run()
    else:
        raise AssertionError('Не достигнута развилка результата порога')
    threshold = memory[0xF798] if fields['LinkedIndex'] != 0x1A else memory[0xF79C]
    if fields['LinkedIndex'] == 0x1A and fields['LinkFlags'] & 8:
        threshold = 30 if memory[0x9C1A] != 255 else 60 if memory[0x9C1B] != 255 else 20
    remaining = fields['EffectReserve'] - threshold
    assert probe.registers[C] == threshold and probe.registers[A] == remaining & 255
    assert probe.registers[PC] == (0xF7BC if remaining < 0 else 0xF7E6)
    assert bool(probe.registers[F] & 1) == (remaining < 0)
    assert probe.registers[SP] == 0x5FFE
    assert all(bytes(bank) == old for bank, old in zip(memory.banks, before))
    result = dict(passed=True, disk_sha256=manifest['sha256'],
        script_sha256=hashlib.sha256((ROOT / 'Tools/Disasm/Research/CheckOddCopyLinkThreshold.py').read_bytes()).hexdigest(),
        control_flow_sha256=hashlib.sha256((reports / 'ControlFlow.json').read_bytes()).hexdigest(),
        modified_code_sha256=hashlib.sha256((reports / 'ModifiedCode.json').read_bytes()).hexdigest(),
        forced_copy_L=0x8F, copy_source=pointer, copy_bytes=len(expected_copy),
        all_copy_bytes_compared=True, copy_return_SP=copy.registers[SP], copy_write=memory.link_write,
        copied_record_fields=fields, reader_entry=0xF759, executed_PC_path=path,
        copied_WideTargetIndex_writes=copy_wide_target_writes,
        WideTargetIndex_values_not_replaced=True,
        WideTargetIndex_consumers_not_executed=True,
        threshold=threshold, threshold_initialization_writes=parameter_writes,
        executed_modified_operand_bytes=modified_bytes,
        subtraction_result=probe.registers[A], final_F=probe.registers[F],
        stop_PC=probe.registers[PC], reader_SP=probe.registers[SP], reader_bank=0,
        whole_RAM_unchanged_by_reader=True,
        unchanged_RAM_scope='F759_to_threshold_branch_before_dispatch', same_RAM_after_original_copy=True,
        reader_entry_IX_and_SP_prepared=True, copied_fields_replaced=False,
        selected_continuation_executed=False, natural_odd_index_proved=False,
        TRDOS_substituted=True, IRQ_executed=False, assembly_executed=False, native_execution=False)
    report_name = 'OddCopyLinkThresholdVerification.json'
    if continue_dispatch:
        assert probe.registers[PC] == 0xF7E6
        memory.writes = []
        memory.observe_link = False
        memory.recording = True
        dispatch_path = []
        for _ in range(96):
            pc = probe.registers[PC]
            if pc == 0xF85D:
                break
            row = code[pc]
            raw = bytes.fromhex(row['hex'])
            physical = entries[row['slot']]['offset'] + row['offset']
            assert bytes(memory[pc:pc + len(raw)]) == raw == disk[physical:physical + len(raw)]
            dispatch_path.append(pc)
            probe.run()
        else:
            raise AssertionError('Не достигнут косвенный вызов состояния')
        memory.recording = False
        assert memory[0xA113] == remaining and memory[0xA10C] == 0
        assert memory[0xA10A] == fields['StateCode'] and 0xF840 not in dispatch_path
        state = memory[0xA10A]
        table_address = 0xEF50 + ((state * 2) & 255)
        target = memory[table_address] | memory[table_address + 1] << 8
        table_text = (ROOT / 'Source/Action/Data/ObjectStateHandlers.asm').read_text(encoding='utf-8')
        assert table_text.count('FObjectStateHandler {') == 22
        assert (state, table_address, target) == (0x1D, 0xEF8A, 0x1777)
        fragment = code[0xEF89]
        raw = bytes.fromhex(fragment['hex'])
        physical = entries[fragment['slot']]['offset'] + fragment['offset']
        assert raw == bytes.fromhex('dd7717') == disk[physical:physical + len(raw)]
        assert bytes(memory[0xEF89:0xEF8C]) == raw
        assert probe.registers[H] * 256 + probe.registers[L] == target
        assert probe.registers[SP] == 0x5FFA
        assert bytes(memory[0x5FFA:0x5FFE]) == bytes.fromhex('5ef800a1')
        allowed = {(2, 0x2113), (2, 0x210C)} | {(5, a) for a in range(0x1FFA, 0x1FFE)}
        assert all((bank, offset) in allowed for bank, offset, value in memory.writes)
        for bank in range(8):
            for offset, (old, new) in enumerate(zip(before[bank], memory.banks[bank])):
                assert old == new or (bank, offset) in allowed
        result['dispatch_after_threshold'] = dict(
            executed_PC_path=dispatch_path, stop_PC=probe.registers[PC],
            copied_StateCode_preserved=state, table_address=table_address,
            selected_target=target, target_executed=False,
            handler_table_records=22, state_outside_handler_table=True,
            selected_word_is_instruction_fragment=dict(address=0xEF89,
                original_hex=fragment['hex'], operation=fragment['operation'],
                word_byte_offsets=[1, 2]),
            final_EffectReserve=memory[0xA113], final_LinkFlags=memory[0xA10C],
            SP=probe.registers[SP], stack_frame_hex=bytes(memory[0x5FFA:0x5FFE]).hex(),
            physical_writes=memory.writes, only_record_and_stack_writes=True,
            same_CPU_and_RAM_after_threshold=True)
        report_name = 'OddCopyStateDispatchVerification.json'
    (reports / report_name).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == '__main__':
    inspect()
