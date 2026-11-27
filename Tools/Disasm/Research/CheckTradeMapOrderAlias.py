"""Запись исходного LANG в порядок карты при выходящем за таблицу индексе груза.

Документация: ../../../Docs/SecondaryPointOrder.md#косвенная-запись-lang-при-внештатном-индексе
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckOriginalTradeScript import LangWorkspaceMemory, make_context
from CheckMusic import Simulator, get_registers, PC, SP
from CheckScreenUpdate import PortTrace, put

ROOT = Path(__file__).resolve().parents[3]


class Memory(LangWorkspaceMemory):
    recording = False

    def __setitem__(self, address, value):
        if self.recording and 0x9970 <= address <= 0x997A:
            self.order_writes.append(dict(PC=self.registers[PC], address=address, value=value))
        super().__setitem__(address, value)


def check():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 5)
    lang = disk[entry['offset']:entry['offset'] + entry['allocated_length']]
    map_entry = next(row for row in manifest['entries'] if row['slot'] == 7)
    map_data = disk[map_entry['offset']:map_entry['offset'] + map_entry['length']]
    flow_bytes = (ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes()
    map_code = {row['address']: row for group in json.loads(flow_bytes) if group['name'] == 'Map'
                for row in group['instructions']}
    for row in map_code.values():
        raw = bytes.fromhex(row['hex'])
        assert map_data[row['offset']:row['offset'] + len(raw)] == raw
    _, _, banks = make_context()
    banks[6][:len(lang)] = lang
    profiles = []
    chain_followup = None
    # Проверка всех чётных адресов заголовка и порядка, достижимых байтовым индексом g.
    for index in range(143, 149):
        memory = Memory(banks=[bank.copy() for bank in banks], out7ffd=0x16)
        cpu = Simulator(memory)
        memory.registers = cpu.registers
        cpu.set_tracer(PortTrace(cpu))
        memory[0x6306], memory[0x983A] = 0x16, 10
        memory[0x7026], memory[0x7068] = 0, index
        memory[0x984A], memory[0x9851] = 255, 200
        put(memory, 0x9852, bytes(60))
        put(memory, 0x988E, bytes(52))
        put(memory, 0x98F6, bytes(14))
        put(memory, 0x984E, bytes(2))
        memory[0x9555 + 2 * index], memory[0x9556 + 2 * index] = 1, 1
        put(memory, 0x9970, bytes((0x2A,)) + bytes(5 * k for k in range(10)))
        target = 0x9852 + 2 * index
        memory[target] = 5
        before = bytes(memory[0x9970:0x997B])
        put(memory, 0x6E8B, [10, 0])
        put(memory, 0x9CA6, [0xDE, 0xF3])
        put(memory, 0xF3DE, [0x8A, 0x6E, 1, 1])
        memory[0x9A82] = memory[0x6E91] = 0xA7
        if index == 144:
            # Подготовка координат до продажи, повреждённый индекс позднее создаёт только исходный LANG.
            points = [(-1, -1), (127, 0xAD00)] + [(127, 127)] * 8
            data = bytearray()
            for x, y in points:
                wx, wy = (0x4000 + x) & 65535, (0x4000 + y) & 65535
                data.extend((wx >> 8, wy >> 8, wx & 255, wy & 255, 0))
            put(memory, 0x993D, data)
            put(memory, 0x6300, bytes.fromhex('00004040'))
        put(memory, 0x7FFE, [255, 63])
        cpu.registers[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, IX=0x2468, IY=0x5C3A), None, False)
        memory.order_writes, memory.recording = [], True
        for steps in range(220000):
            if cpu.registers[PC] == 0x3FFF:
                break
            cpu.run()
        else:
            raise AssertionError(('нет возврата', index))
        memory.recording = False
        after = bytearray(before)
        after[target - 0x9970] = 4
        assert bytes(memory[0x9970:0x997B]) == after
        assert len(memory.order_writes) == 1
        assert memory.order_writes[0]['address'] == target and memory.order_writes[0]['value'] == 4
        assert memory[0x984E] == 1 and memory[0x984F] == 0
        assert cpu.registers[SP] == 0x8000 and memory.o7ffd == 0x16
        assert bytes(memory.banks[6][0xA8F:0x1000]) == lang[0xA8F:0x1000]
        profiles.append(dict(default_index=index, target=target, before=list(before),
                             after=list(after), writes=memory.order_writes, instructions=steps))
        if index == 144:
            # Продолжение с полученным Order01=4, порядок и коды точек после продажи не подменяются.
            memory.out7ffd(0x11)
            put(memory, 0x7FFE, bytes.fromhex('FF3F'))
            cpu.registers[:] = get_registers(dict(PC=0xC49B, SP=0x7FFE, DE=0), None, False)
            cpu.run(start=0xC49B, stop=0x3FFF)
            assert memory[0xD44D] == memory[0xD468] == 255
            before_chain_banks = [bank.copy() for bank in memory.banks]
            put(memory, 0x7FFE, bytes.fromhex('FF3F'))
            cpu.registers[:] = get_registers(dict(PC=0xD1AC, SP=0x7FFE, HL=0x993D,
                                                 DE=0x9970), None, False)
            table_reads = []
            for chain_steps in range(10000):
                if cpu.registers[PC] == 0xD4DC:
                    break
                assert cpu.registers[PC] != 0x3FFF, 'Цепочка вернулась до косвенного перехода'
                pc = cpu.registers[PC]
                row = map_code[pc]
                expected = bytearray.fromhex(row['hex'])
                for offset in range(len(expected)):
                    if pc + offset in (0xD44D, 0xD468):
                        expected[offset] = 255
                assert bytes(memory[pc:pc + len(expected)]) == expected
                if pc in (0xD4D2, 0xD4D4):
                    address = cpu.registers[6] * 256 + cpu.registers[7]
                    table_reads.append(dict(PC=pc, address=address, value=memory[address]))
                cpu.run()
            else:
                raise AssertionError('Косвенный переход не достигнут')
            chain_followup = dict(points_relative=points,
                generated_first_codes=[memory[0xF804 + 5 * k] for k in range(3)],
                selected_codes=[memory[0xDE33], memory[0xDE38]],
                index=0xAD, address_low=0xDEAD, address_high=0xDFAD,
                low=memory[0xDEAD], high=memory[0xDFAD],
                table_reads=table_reads,
                target=cpu.registers[6] * 256 + cpu.registers[7],
                stop_PC=cpu.registers[PC], instructions=chain_steps,
                source_coordinate_byte_address=0xF808,
                source_coordinate_byte=memory[0xF808],
                order_after_chain=list(memory[0x9970:0x997B]),
                unsupported_JP_executed=False,
                coordinates_and_geometry_prepared_before_or_after_sale=True,
                order_and_ClipCodes_not_assigned_after_sale=True)
            assert chain_followup['generated_first_codes'] == [0x5A, 0x78, 0xF0]
            assert chain_followup['selected_codes'] == [0x5A, 0xAD]
            assert chain_followup['source_coordinate_byte'] == 0xAD
            assert chain_followup['target'] == memory[0xDFAD] << 8
            assert [(row['PC'], row['address']) for row in table_reads] == [
                (0xD4D2, 0xDEAD), (0xD4D4, 0xDFAD)]
            assert bytes(memory[0x9970:0x997B]) == after
            # Проверка исходного индекса на тех же координатах, замена 4 на 5 сделана только в контроле.
            control = Memory(banks=[bank.copy() for bank in before_chain_banks], out7ffd=0x11)
            control[0x9972] = 5
            probe = Simulator(control)
            control.registers = probe.registers
            probe.set_tracer(PortTrace(probe))
            put(control, 0x7FFE, bytes.fromhex('FF3F'))
            probe.registers[:] = get_registers(dict(PC=0xD1AC, SP=0x7FFE, HL=0x993D,
                                                   DE=0x9970), None, False)
            for _ in range(10000):
                if probe.registers[PC] == 0xD4DC:
                    break
                assert probe.registers[PC] != 0x3FFF
                probe.run()
            else:
                raise AssertionError('Контроль не достиг перехода')
            assert (control[0xDE33], control[0xDE38]) == (0x78, 0xF0)
            control_target = probe.registers[6] * 256 + probe.registers[7]
            assert 0xD4DD <= control_target < 0xDB63
            chain_followup['control_with_original_index'] = dict(
                order_index=5, selected_codes=[0x78, 0xF0], target=control_target,
                stop_PC=probe.registers[PC], unsupported_JP_executed=False)
            # Продолжение той же продажи полным C000, без присваивания кода квадранта или кодов точек.
            scene = Memory(banks=[bank.copy() for bank in before_chain_banks], out7ffd=0x11)
            assert scene[0x9972] == 4
            scene_cpu = Simulator(scene)
            scene.registers = scene_cpu.registers
            scene_cpu.set_tracer(PortTrace(scene_cpu))
            put(scene, 0x7FFE, bytes.fromhex('FF3F'))
            scene_cpu.registers[:] = get_registers(dict(PC=0xC000, SP=0x7FFE, A=0), None, False)
            initial_quadrant = scene[0xDFAD]
            quadrant_writer = next(pc for pc, row in map_code.items()
                                   if row['operation'] == 'LD (#DFAD),A')
            quadrant_writes, scene_reads, scene_calls, chain_frames = [], [], [], []
            for scene_steps in range(100000):
                pc = scene_cpu.registers[PC]
                if pc == 0xD4DC:
                    break
                assert pc != 0x3FFF, 'Полная сцена вернулась до косвенного перехода'
                assert pc in map_code, hex(pc)
                if pc == quadrant_writer:
                    quadrant_writes.append(scene_cpu.registers[0])
                if pc in (0xDFC3, 0xD1AC):
                    scene_calls.append(pc)
                if pc == 0xD1AC:
                    stack = scene_cpu.registers[SP]
                    chain_frames.append(dict(SP=stack,
                        return_word=scene[stack] | (scene[stack + 1] << 8),
                        order_index=scene[0x9972]))
                if pc in (0xD4D2, 0xD4D4):
                    address = scene_cpu.registers[6] * 256 + scene_cpu.registers[7]
                    scene_reads.append(dict(PC=pc, address=address, value=scene[address]))
                scene_cpu.run()
            else:
                raise AssertionError('Полная сцена не достигла перехода')
            scene_target = scene_cpu.registers[6] * 256 + scene_cpu.registers[7]
            assert (scene[0xDE33], scene[0xDE38]) == (0x5A, 0xAD)
            assert bytes(scene[0x9970:0x997B]) == after
            assert [(row['PC'], row['address']) for row in scene_reads] == [
                (0xD4D2, 0xDEAD), (0xD4D4, 0xDFAD)]
            assert scene_target == scene[0xDFAD] << 8
            assert initial_quadrant == scene[0xDFAD] == 15 and not quadrant_writes
            assert scene_calls == [0xD1AC]
            assert chain_frames == [dict(SP=0x7FFC, return_word=0xC14B, order_index=4)]
            chain_followup['full_scene_entry'] = dict(
                entry=0xC000, initial_QuadrantCode=initial_quadrant,
                QuadrantCode_writes=quadrant_writes, final_QuadrantCode=scene[0xDFAD],
                arc_and_chain_entries=scene_calls, chain_frames=chain_frames, table_reads=scene_reads,
                selected_codes=[scene[0xDE33], scene[0xDE38]],
                target=scene_target, stop_PC=scene_cpu.registers[PC],
                instructions=scene_steps, order_preserved=True,
                geometry_and_lists_inherited_from_sale_fixture=True,
                player_key_and_QuadrantCode_not_reassigned=True,
                unsupported_JP_executed=False, UI_dispatch_executed=False,
                IRQ_executed=False)
    assert len({p['writes'][0]['PC'] for p in profiles}) == 1
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  LANG_sha256=sha256(lang).hexdigest(), profiles=profiles,
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  original_Map_sha256=sha256(map_data).hexdigest(),
                  coordinate_alias_after_original_sale=chain_followup,
                  original_interpreter_and_original_event10_script_executed=True,
                  desired_order_value_not_written_by_fixture_after_entry=True,
                  index_and_initial_target_prepared=True,
                  normal_UI_reachability_of_indices_proved=False,
                  odd_order_addresses_reachable_by_this_default_g_writer=False,
                  IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/TradeMapOrderAliasVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=len(profiles), writer_PC=profiles[0]['writes'][0]['PC'])))
    return result


if __name__ == '__main__':
    check()
