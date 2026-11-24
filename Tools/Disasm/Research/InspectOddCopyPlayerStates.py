"""Состояние PLAYER в потоках всех нечётных индексов копировщика после загрузчика.

Документация: ../../../Docs/ActionPanelPhysicalData.md#состояние-player-после-нечётных-копий
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionObjectStreamStorage import TrackedStorage, ROOT, put, Simulator, trace_flight, packet


def dispatch_projected_player(memory, raw, source, code):
    rows = []
    baseline = [bytes(bank) for bank in memory.banks]
    # Проверка всех начальных R на состоянии после декодированной копии, до косвенного JP обработчика.
    for refresh in range(256):
        for bank in range(8):
            memory.banks[bank][:] = baseline[bank]
        memory.out7ffd(0x10)
        put(memory, 0x9F1C, raw)
        cpu = Simulator(memory, {'PC':0xF735, 'SP':0x5FFE, 'IX':0xA740, 'R':refresh})
        for _ in range(100):
            if cpu.registers[24] == 0xF85D:
                break
            row = code[cpu.registers[24]]
            encoded = bytes.fromhex(row['hex'])
            assert source[row['offset']:row['offset']+len(encoded)] == encoded
            actual = bytes(memory[row['address']:row['address']+len(encoded)])
            if row['address'] == 0xF797:
                # Проверка известного изменяемого OtherLinkLimit из снимка после загрузчика.
                assert encoded == bytes.fromhex('0e0a') and actual[0] == 0x0E
                assert actual == baseline[0][0x3797:0x3799]
            else:
                assert actual == encoded, (hex(row['address']), encoded.hex(), actual.hex())
            cpu.run()
        else:
            raise AssertionError('Не достигнута передача обработчику')
        assert cpu.registers[8:10] == [0xA7, 0x80]
        target = cpu.registers[6] * 256 + cpu.registers[7]
        assert memory[0xA78C] == 0
        rows.append((memory[0xA78A], target))
    for bank in range(8):
        memory.banks[bank][:] = baseline[bank]
    assert len(set(rows)) == 1
    state, target = rows[0]
    assert target not in (0xF6AB, 0xF6BD, 0xF6CD)
    return dict(CPU_cases=256, final_StateCode=state, final_target=target,
                stop_before_indirect_JP=0xF85D, prepared_internal_entry=0xF735,
                prepared_previous_IX=0xA740, final_IX=0xA780,
                OtherLinkLimit_from_startup_snapshot=baseline[0][0x3798],
                raw_copy_projected_into_RAM_not_CPU_executed=True,
                target_handler_not_executed=True)


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 17)
    source = (ROOT / 'Tools/Disasm/Extracted/Active/17_ACTION.C.bin').read_bytes()
    assert source == disk[entry['offset']:entry['offset'] + len(source)]
    memory = TrackedStorage(out7ffd=0x10)
    put(memory, 0x6000, source)
    cpu = Simulator(memory, {'PC':0x6000, 'SP':0x5FFF, 'IY':0x5C3A})
    flight = trace_flight(['--frames','2'], boot_simulator=cpu, save_reports=False)
    assert flight['reason'] == 'requested_frame_entries' and cpu.registers[24] == 0xA85E
    memory.out7ffd(0x14)
    snapshot = bytes(memory[0:65536])
    flow = json.loads((ROOT / 'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {row['address']: row for group in flow if group['name']=='Action'
            for row in group['instructions']}
    memory.out7ffd(0x10)
    rows = []
    # Поиск потоков, копируемая длина которых достигает обеих половин слова PLAYER.
    for index in range(1, 256, 2):
        pointer = snapshot[0x9E00 + index] | snapshot[0x9E00 + ((index + 1) & 255)] << 8
        raw, _, _ = packet(snapshot, pointer)
        end = 0x9F1C + len(raw)
        if end <= 0xA78E:
            continue
        player = raw[0xA780 - 0x9F1C:0xA795 - 0x9F1C]
        assert len(player) == 21
        state = player[10]
        # Расчёт исходного удвоения байтового состояния, старший бит не сохраняется в индексе таблицы.
        effective_state = state & 127
        rows.append(dict(ModelOffset=index, source=pointer, bytes=len(raw), end_exclusive=end,
                         marker_hex=raw[0xA740-0x9F1C:0xA742-0x9F1C].hex(),
                         player_hex=player.hex(), StateCode=state, effective_table_state=effective_state,
                         LinkFlags=player[12], copied_word_hex=player[13:15].hex(),
                         overlaps_CopyObjectData_code=end > 0xAAE2,
                         direct_state04_or12=effective_state in (4, 0x12),
                         selected_PLAYER_dispatch=dispatch_projected_player(memory, raw, source, code)))
    assert len(rows) == 11 and not any(row['direct_state04_or12'] for row in rows)
    chosen = next(row for row in rows if row['ModelOffset'] == 0x3D)
    assert chosen['StateCode'] == chosen['LinkFlags'] == 255
    report = dict(passed=True, original_disk_sha256=manifest['sha256'],
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  decoder_script_sha256=sha256((ROOT/'Tools/Disasm/Research/CheckActionObjectCopy.py').read_bytes()).hexdigest(),
                  source_snapshot_sha256=sha256(snapshot).hexdigest(),
                  snapshot_frame_entry=2, odd_indices_decoded=128, reaches_PLAYER_word=rows,
                  direct_state04_or12_candidates=0,
                  raw_lengths_and_bytes_decoded_not_full_CPU_copy=True,
                  selected_PLAYER_dispatch_CPU_cases=2816,
                  selected_PLAYER_dispatch_executed=True,
                  complete_post_copy_object_walk_executed=False,
                  long_self_overwriting_copies_not_claimed_to_return=True,
                  natural_odd_index_reachability_proved=False, startup_TRDOS_stub=True,
                  assembly_executed=False, native_execution=False)
    (ROOT/'Tools/Disasm/Reports/OddCopyPlayerStatesInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True, odd_indices=128, crossing=11, direct_phase_states=0)))
    return report


if __name__ == '__main__':
    inspect()
