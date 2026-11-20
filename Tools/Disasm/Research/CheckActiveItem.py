"""Проверка активации элемента с исходным закрытием прежнего, двумя рамками и указателем."""

from pathlib import Path
from itertools import product
import hashlib
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "Tools/Disasm"), str(ROOT / "Tools/Disasm/Research/vendor/skoolkit-10.1")]
from InspectZ80 import decoder
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A, F, B, C, D, E, H, L, PC, SP
from CheckInsetFrame import bitmap_address
from CheckCenteredItem import reference


def frame(bitmap, geometry, flags):
    column, row, width, height = geometry
    for y in range(height*8):
        if flags & 1:
            if y in (0, 1, height*8-2, height*8-1):
                left = middle = right = 255
            elif y in (2, height*8-3):
                left, middle, right = 0x1F, 255, 0xF8
            else:
                left, middle, right = 0x20, 0, 4
        elif y in (0, height*8-1):
            left = middle = right = 255
        elif y in (1, height*8-2):
            left, middle, right = 0x3F, 255, 0xFC
        else:
            left, middle, right = 0x40, 0, 2
        start = bitmap_address(8*row+y, column)-0x4000
        bitmap[start:start+width] = [left]+[middle]*(width-2)+[right]


def main():
    manifest = json.loads((ROOT / "Tools/Disasm/Disk/Manifest.json").read_text(encoding="utf-8"))
    entry = next(e for e in manifest["entries"] if e["slot"] == 4)
    source = (ROOT / (entry["path"]+".sectors.bin")).read_bytes()
    memory = [0]*65536
    memory[0x6000:] = source
    memory[0x6322:0x7F8C] = source[0x5CE:0x2238]
    flow = json.loads((ROOT / "Tools/Disasm/Reports/ControlFlow.json").read_text(encoding="utf-8"))
    for region in flow:
        if region["name"] == "StationBoot":
            for i in region["instructions"]:
                if 0x41B7 <= i["address"] < 0x41E3:
                    raw = bytes.fromhex(i["hex"])
                    if source[i["offset"]:i["offset"]+len(raw)] != raw:
                        raise ValueError("Изменились исходные байты построителя")
                    memory[i["address"]:i["address"]+len(raw)] = raw
    simulator = Simulator(memory)
    simulator.run(start=0x41B7, stop=0x41E3)
    dis = decoder(memory)
    initial = get_registers({"SP": 0x7FFE, "HL": 0x1357, "DE": 0, "BC": 0x36C9,
                             "IX": 0x2468, "IY": 0x5C3A, "^HL": 0x369C,
                             "^DE": 0x47AD, "^BC": 0x58BE, "^AF": 0x69CF}, None, False)
    memory[0xE4AA:0xE8AB] = [10]*1025
    memory[0x9CA6:0x9CA8] = [0, 0xE0]
    geometries = {0: (0, 0, 4, 3), 45: (10, 10, 4, 4)}
    observed = {}
    cases = transitions = already_selected = modeled_wakeups = 0
    for flags, key, previous, pointer_active in product(range(256), (0, 45), ("none", "same", "other"), (False, True)):
        other = 45-key
        old_key = key if previous == "same" else other
        original_flags = {key: flags, other: 1}
        final_flags = original_flags.copy()
        for item_key in (0, 45):
            address = 0xF0FD+16*item_key
            geometry = geometries[item_key]
            handler = 0x7000 if item_key == key else 0x7100
            memory[address:address+16] = [*geometry, original_flags[item_key], 0, 0, 0x68,
                                         *geometry, handler & 255, handler >> 8, 0xAB, 0xCD]
        memory[0x7001:0x7003] = list(key.to_bytes(2, "little"))
        memory[0x7101:0x7103] = list(other.to_bytes(2, "little"))
        memory[0xE000:0xE088] = [0x55]*136
        memory[0xE000:0xE006] = [0, 0x70, 0, 0x71, 1, 1]
        memory[0x4000:0x6000] = [0x96]*8192
        memory[0x8500:0x8600] = [0x80, 0xFF]*128
        memory[0x8600:0x8900] = [0]*768
        memory[0x6307:0x6309] = [255, 191]
        memory[0x6548] = 1
        memory[0x6575:0x6585] = [0xA5]*16
        memory[0x9B16] = 0x5A
        memory[0xBD4F] = 0xC3
        memory[0xAED5:0xAED8] = source[0x4ED5:0x4ED8]
        if pointer_active:
            memory[0x7FFE:0x8000] = [0xFF, 0x3F]
            simulator.registers[:] = initial
            simulator.run(start=0x6413, stop=0x3FFF)
        before_bitmap = memory[0x4000:0x6000].copy()
        active_value = 0 if previous == "none" else 0x37
        memory[0x9E78] = active_value
        memory[0x9E7E:0x9E80] = list(old_key.to_bytes(2, "little"))
        memory[0x9E8B:0x9E8D] = [0x34, 0x12]
        memory[0xCCA4:0xCCA6] = [0x77, 0x77]
        action = (flags*149+(45 if key else 17)) & 255
        memory[0x9839] = action
        redraw_order = []
        expected_list = [0x7100, 0x7000]
        expected_wakeups = 0
        # Независимая модель решает по исходному биту контура, не по байту активности.
        if flags & 1:
            before_rotate = 0x10
            expected_active, expected_index = active_value, old_key
            already_selected += 1
        else:
            if previous != "none":
                old_handler = 0x7000 if old_key == key else 0x7100
                expected_list.remove(old_handler)
                expected_list.append(old_handler)
                if final_flags[old_key] & 16 == 0:
                    final_flags[old_key] ^= 1
                    redraw_order.append(old_key)
            expected_active, expected_index = 255, key
            expected_wakeups += 1
            if final_flags[key] & 16:
                before_rotate = (final_flags[key] & 0x28) | 0x10
            else:
                final_flags[key] ^= 1
                redraw_order.append(key)
                column, row, width, height = geometries[key]
                _, _, _, before_rotate, _ = reference([10]*1025, source[0x2900:0x2A00],
                                                       8*width-4, 8*height-11, (8*column+3, 8*row+4))
            expected_wakeups += len(redraw_order)
            transitions += 1
        expected_bitmap = [0x96]*8192 if redraw_order else before_bitmap
        expected_map = [0]*768
        mapping = {}
        for item_key in redraw_order:
            frame(expected_bitmap, geometries[item_key], final_flags[item_key])
            # При повторной регистрации того же ключа используется уже освобождённая первая пара.
            if item_key not in mapping:
                mapping[item_key] = len(mapping)+1
            column, row, width, height = geometries[item_key]
            for y in range(row, row+height):
                expected_map[y*32+column:y*32+column+width] = [mapping[item_key]]*width
        if redraw_order:
            offset = 7*32
            expected_bitmap[0x17FF] = (expected_bitmap[0x17FF] & source[offset]) ^ source[offset+1]
        memory[0x7FFE:0x8000] = [0xFF, 0x3F]
        simulator.registers[:] = initial
        simulator.registers[D], simulator.registers[E] = key >> 8, key & 255
        simulator.registers[PC] = 0xCC81
        local_wakeups = 0
        for _ in range(150000):
            pc = simulator.registers[PC]
            if pc == 0x3FFF:
                break
            if 0xCC81 <= pc < 0xCCAA and f"{pc:04X}" not in observed:
                instruction = dis.disassemble(pc, pc+1, "h")[0]
                raw = bytes(memory[pc:pc+len(instruction.bytes)])
                original = source[pc-0x6000:pc-0x6000+len(raw)]
                if raw == original:
                    observed[f"{pc:04X}"] = raw.hex()
                elif pc != 0xCCA3:
                    raise ValueError("Непредусмотренная подмена кода активации")
            if pc in (0xCC9B, 0x9EB9):
                if memory[pc] != 0x76:
                    raise ValueError("Изменился HALT активации")
                simulator.registers[PC] += 1
                local_wakeups += 1
            else:
                simulator.run()
        else:
            raise ValueError("Активация не завершилась")
        result_a = ((action << 1) | (before_rotate & 1)) & 255
        result_f = (before_rotate & 0xC4) | (result_a & 0x28) | (action >> 7)
        if (simulator.registers[A], simulator.registers[F], simulator.registers[H]*256+simulator.registers[L],
                simulator.registers[D]*256+simulator.registers[E], simulator.registers[SP]) != (result_a, result_f, 0x7777, key, 0x8000):
            raise ValueError(f"Не совпал регистровый выход активации {flags:02X}/{key}/{previous}")
        for reg in (*range(2, 4), *range(8, 12), *range(18, 23)):
            if simulator.registers[reg] != initial[reg]:
                raise ValueError("Активация изменила сохраняемый регистр")
        if (memory[0x4000:0x6000] != expected_bitmap or memory[0x8600:0x8900] != expected_map
                or local_wakeups != expected_wakeups):
            raise ValueError(f"Не совпал bitmap, карта либо HALT активации {flags:02X}/{key}/{previous}")
        for item_key in (0, 45):
            if memory[0xF101+16*item_key] != final_flags[item_key]:
                raise ValueError("Не совпали флаги прежнего либо нового элемента")
        expected_list_bytes = [byte for pointer in expected_list for byte in pointer.to_bytes(2, "little")]+[1, 1]
        if (memory[0xE000:0xE006] != expected_list_bytes or memory[0x9E78] != expected_active
                or memory[0x9E7E:0x9E80] != list(expected_index.to_bytes(2, "little"))
                or memory[0x9E8B:0x9E8D] != [0x77, 0x77]):
            raise ValueError("Не совпали список и операнды активного элемента")
        if memory[0x9B16] != (0 if redraw_order else 0x5A):
            raise ValueError("Не совпал запрет обновления указателя")
        modeled_wakeups += local_wakeups
        cases += 1
    report = dict(passed=True, method="original_activation_full_close_toggle_list_bitmap_and_pointer",
                  cases=cases, transitions=transitions, already_selected=already_selected,
                  modeled_wakeups=modeled_wakeups, source_sha256=hashlib.sha256(source).hexdigest(),
                  original_visited=observed, next_callback_is_fixture=True, text_fixture="empty_LF_terminated",
                  interrupt_handler_executed=False, native_execution_verified=False, assembly_executed=False)
    (ROOT / "Tools/Disasm/Reports/ActiveItemVerification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "original_visited"}, ensure_ascii=False, indent=2))


def inspect_dispatch_activation_keys(source, flow, disk, entry):
    """Прямые установщики callback, доступные из исходных входов EventHandler+3."""
    symbols = json.loads((ROOT/'Tools/Disasm/Reports/Symbols.json').read_bytes())
    station = next(region['instructions'] for region in flow if region['name'] == 'Station')
    operations = {row['address']:row for row in station}
    target = symbols['Station.ActivateInterfaceCallback.Entry']
    calls = {row['address'] for row in station if row['operation'] == f'CALL #{target:04X}'}
    assert len(calls) == 23
    rows = []
    for key in range(46):
        offset = 0xF0FD-0x6000+16*key
        wrapper = int.from_bytes(source[offset+6:offset+8],'little')
        pc = wrapper+3
        visited = set()
        chain = []
        while pc in operations and pc not in visited:
            visited.add(pc)
            row = operations[pc]
            raw = bytes.fromhex(row['hex'])
            physical = entry['offset']+row['offset']
            assert disk[physical:physical+len(raw)] == raw
            op = row['operation']
            chain.append(dict(pc=pc,operation=op))
            if pc in calls:
                # До общего установщика разрешены только переходы и выбор HL, DE не меняется.
                assert all(item['operation'].startswith(('JP #','LD HL,#')) for item in chain[:-1])
                rows.append(dict(key=key,flags=source[offset+4],event_wrapper=wrapper,
                                 action_entry=wrapper+3,call_site=pc,path=chain))
                break
            if op.startswith('JP #'):
                pc = int(op[4:],16)
            elif op.startswith(('RET','JR ','JP ')):
                break
            else:
                pc += len(raw)
    assert {row['call_site'] for row in rows} == calls and len(rows) == 23
    assert not ({row['key'] for row in rows}&{10,40,43,44})
    # Поиск всех непосредственных записей, перекрывающих любой байт активного индекса.
    writers = []
    for region in flow:
        for row in region['instructions']:
            store = re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|IX|IY|SP)',row['operation'])
            if not store:
                continue
            address = int(store[1],16)
            size = 1 if store[2] == 'A' else 2
            if address < 0x9E80 and 0x9E7E < address+size:
                assert region['name'] == 'Station' and row['slot'] == entry['slot']
                raw = bytes.fromhex(row['hex'])
                physical = entry['offset']+row['offset']
                assert disk[physical:physical+len(raw)] == raw
                writers.append(dict(region=region['name'],pc=row['address'],operation=row['operation'],
                                    target=address,size=size,hex=raw.hex()))
    assert [(row['pc'],row['operation']) for row in writers] == [(0xCC97,'LD (#9E7E),DE')]
    modified = json.loads((ROOT/'Tools/Disasm/Reports/ModifiedCode.json').read_bytes())
    indexed = [row for row in modified if row.get('target_region') == 'Station'
               and row['target'] < 0x9E80 and 0x9E7E < row['target']+row['size']]
    assert [(row['region'],row['writer'],row['target'],row['size']) for row in indexed] == [
        ('Station',0xCC97,0x9E7E,2)]
    return dict(direct_calls=len(calls),dispatcher_routes=rows,DE_preserved_before_each_direct_call=True,
                popup_group_keys=[10,40,43,44],popup_keys_among_these_routes=False,
                active_index_direct_writers=writers,registered_regions_checked=len(flow),
                active_index_modified_code_registry_matches=True,
                indirect_or_block_writes_checked=False,
                indirect_entries_or_writers_excluded=False,all_activation_paths_proved=False)


def inspect_removed_active():
    """Удаление активной записи и префикс закрытия, достижимость фикстуры не предполагается."""
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry = next(e for e in manifest['entries'] if e['slot'] == 4)
    source = (ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest() == '55a11de202a5334547e39a6db42c945242a2a53559dc1cf601522219e3463f32'
    assert source == disk[entry['offset']:entry['offset']+len(source)]
    memory = [0]*65536
    memory[0x6000:] = source
    memory[0x6322:0x7F8C] = source[0x5CE:0x2238]
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    activation_routes = inspect_dispatch_activation_keys(source,flow,disk,entry)
    for region in flow:
        if region['name'] == 'StationBoot':
            for row in region['instructions']:
                if 0x4257 <= row['address'] < 0x4278:
                    raw = bytes.fromhex(row['hex'])
                    assert source[row['offset']:row['offset']+len(raw)] == raw
                    memory[row['address']:row['address']+len(raw)] = raw
    cpu = Simulator(memory)
    cpu.run(start=0x4257,stop=0x4278)
    def word(address):
        return memory[address]+256*memory[address+1]
    handlers = [word(0xF109+16*key) for key in range(46)]
    assert len(set(handlers)) == 46
    assert all(word(handler+1) == key for key,handler in enumerate(handlers))
    def invoke(pc, stop, hl, de):
        memory[0x7FFE:0x8000] = [0xFF,0x3F]
        cpu.registers[:] = get_registers({'PC':pc,'SP':0x7FFE,'HL':hl,'DE':de,'IY':0x5C3A},None,False)
        for _ in range(10000):
            if cpu.registers[PC] == stop:
                return
            cpu.run()
        raise AssertionError(('Нет ожидаемой остановки',pc,stop,cpu.registers[PC]))
    rows = []
    for key,handler in enumerate(handlers):
        candidate_key = (key+1)%46
        candidate = handlers[candidate_key]
        memory[0x9CA6:0x9CA8] = [0xDE,0xF3]
        memory[0xF3DE:0xF46A] = [0]*140
        memory[0xF3DE:0xF3E2] = [handler&255,handler>>8,1,1]
        memory[0x9E78] = 0xFF
        memory[0x9E7E:0x9E80] = [key,0]
        invoke(0xC873,0x3FFF,candidate,key)
        assert word(0xF3DE) == 0x0101
        assert memory[0x9E78] == 0xFF and word(0x9E7E) == key
        assert cpu.registers[SP] == 0x8000
        # Остановка до ToggleItemFrame и сброса активности, исполняется настоящий перенос списка.
        invoke(0x9E77,0x9E83,candidate,0x2468)
        assert word(0xF3DE) == candidate and word(0xF3E0) == 0x0101
        assert word(candidate+1) == candidate_key != key
        assert memory[0x9E78] == 0xFF and word(0x9E7E) == key
        assert cpu.registers[SP] == 0x7FFA
        rows.append(dict(active_key=key,removed_handler=handler,appended_candidate=candidate,
                         appended_candidate_key=candidate_key))
    # Проверка настоящей цепочки сравнения ввода, фонового события и очистки всплывающей группы.
    popup_rows = []
    popup_keys = [key for key in range(46) if memory[0xF101+16*key]&0xE0 == 0x20]
    assert popup_keys == [10,40,43,44]
    for key in popup_keys:
        handler = handlers[key]
        memory[0xF3DE:0xF46A] = [0]*140
        memory[0xF3DE:0xF3E2] = [handler&255,handler>>8,1,1]
        memory[0x9E78] = 0xFF
        memory[0x9E7E:0x9E80] = [key,0]
        memory[0x9AD0] = 1
        memory[0x9A82] = 1
        memory[0x9CAA] = 0
        memory[0x6307:0x6309] = [0,0]
        memory[0x8600] = 0
        memory[0x7FFE:0x8000] = [0xFF,0x3F]
        cpu.registers[:] = get_registers({'PC':0x9ACE,'SP':0x7FFE,'AF':0x0200,'IY':0x5C3A},None,False)
        visited = set()
        for _ in range(10000):
            pc = cpu.registers[PC]
            if pc == 0x9A81:
                break
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError(('Цепочка диспетчера не вернулась в Frame',key,cpu.registers[PC]))
        assert 0x9DBA in visited and 0xC873 in visited and 0x9E77 not in visited
        assert word(0xF3DE) == 0x0101 and memory[0x9A82] == 0
        assert memory[0x9E78] == 0xFF and word(0x9E7E) == key
        assert cpu.registers[SP] == 0x7FFE and memory[0x9AD0] == 2
        # Проверка реакции следующего Frame на запрос перестроения при сохранившейся активности.
        for _ in range(100):
            pc = cpu.registers[PC]
            if pc == 0x9A87:
                break
            visited.add(pc)
            cpu.run()
        else:
            raise AssertionError(('Не достигнут HALT после отказа перестроения',key,cpu.registers[PC]))
        assert 0x9C77 in visited and memory[0x9A82] == 0
        assert word(0xF3DE) == 0x0101 and memory[0x9E78] == 0xFF
        assert cpu.registers[SP] == 0x7FFE
        popup_rows.append(dict(active_key=key,initial_flags=memory[0xF101+16*key],
                               previous_input=1,current_input=2,first_stop=0x9A81,stop_before_HALT=0x9A87,
                               active_key_removed=True,CloseActiveItem_reached=False,
                               RebuildInterface_reached_but_blocked_by_active=True))
    result = dict(passed=True,cases=len(rows),profiles=rows,
        method='original_DropItemDraw_then_CloseActiveItem_prefix_with_original_initialized_wrappers',
        source_sha256=hashlib.sha256(source).hexdigest(),original_disk_sha256=hashlib.sha256(disk).hexdigest(),
        prepared_single_item_list=True,external_call_registers_prepared_separately=True,
        active_flag_preserved_by_drop=True,active_index_preserved_by_drop=True,
        absent_active_key_causes_candidate_append=True,close_stop_before_ToggleItemFrame=0x9E83,
        original_dispatch_cleanup_cases=len(popup_rows),original_dispatch_cleanup_profiles=popup_rows,
        dispatch_entry_after_MergeActionInputs=0x9ACE,original_dispatch_cleanup_no_PC_redirection=True,
        direct_dispatch_activation_routes=activation_routes,
        full_close_executed=False,game_reachability_proved=False,interrupt_handler_executed=False,
        native_execution_verified=False,assembly_executed=False)
    (ROOT/'Tools/Disasm/Reports/RemovedActiveItemInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Removed active item profiles:',len(rows))
    return result


if __name__ == "__main__":
    if '--removed-active' in sys.argv:
        inspect_removed_active()
    else:
        main()
