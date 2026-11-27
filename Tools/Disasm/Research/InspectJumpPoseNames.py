"""Смысловые имена движений и ударов BAR, точная дельта реестра символов.

Документация: ../../../Docs/FighterAssets.md#именованные-записи-прыжка
"""
from hashlib import sha256
import json
from pathlib import Path

from FighterAssetData import ROOT, parse, action_symbols
from CheckArchiveEngineSource import compare_source

PREVIOUS_SYMBOLS_SHA256 = '493b6e8e20ed6737a04a13cdd2c8f7a023b17b1c45d70fe3fe34c060e078c232'


def inspect():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entry = next(row for row in manifest['entries'] if row['slot'] == 39)
    bar = disk[entry['offset']:entry['offset'] + entry['length']]
    source = ROOT / 'Source/Resources/39_BAR/PoseSequences.asm'
    source_text = source.read_text('utf-8')
    actual, labels = parse(source_text)
    assert actual == bar and len(bar) == 3076
    # Проверка исходного правила, основной разряд прыжка из стойки выбирает действие 3.
    engine = disk[0x8B100:0x8C200]
    assert compare_source(engine) == (1325, 653)
    word = lambda address: int.from_bytes(engine[address - 0x4000:address - 0x4000 + 2], 'little')
    block = word(0x44DE) - 0x4000
    rules = [engine[block + 1 + 5 * i:block + 6 + 5 * i] for i in range(engine[block])]
    target = next(row[4] for row in rules if 1 & row[0] == row[1] and 0 & row[2] == row[3])
    assert target == 3 and int.from_bytes(bar[6:8], 'little') == 0x1DC
    assert bar[0x1DC:0x1E0] == bytes((17, 0, 0, 0))
    # Проверка всех шагов, без приписывания отдельного смысла другим действиям или битам флагов.
    steps = [0x1E0 + 14 * i for i in range(17)]
    dx = [int.from_bytes(bar[o + 1:o + 3], 'little', signed=True) for o in steps]
    dy = [int.from_bytes(bar[o + 3:o + 5], 'little', signed=True) for o in steps]
    assert dx == [0] * 17 and sum(dy) == 0
    displacement, positions = 0, []
    for value in dy:
        displacement += value
        positions.append(displacement)
    assert min(positions) == 0 and max(positions) == 100
    renamed = [('Index03', 'JumpUpPointer', 6), ('Group01DC', 'JumpUp', 0x1DC)]
    renamed += [(f'R01DC_{i:02}', f'JumpUpStep{i:02}', o) for i, o in enumerate(steps)]
    related = []
    # Проверка остальных именованных движений по исходным правилам, указателям и всем приращениям.
    for action, primary, name, count, expected_x in (
            (0, 0, 'Idle', 10, 0), (1, 4, 'WalkFwd', 9, 1),
            (2, 8, 'WalkBack', 9, -1), (7, 5, 'JumpFwd', 13, 1),
            (8, 9, 'JumpBack', 13, -1)):
        chosen = next((row[4] for row in rules
                       if primary & row[0] == row[1] and 0 & row[2] == row[3]), 0)
        assert chosen == action
        offset = int.from_bytes(bar[2 * action:2 * action + 2], 'little')
        assert bar[offset] == count
        group_steps = [offset + 4 + 14 * i for i in range(count)]
        moves_x = [int.from_bytes(bar[o + 1:o + 3], 'little', signed=True) for o in group_steps]
        moves_y = [int.from_bytes(bar[o + 3:o + 5], 'little', signed=True) for o in group_steps]
        assert moves_x == [expected_x] * count and sum(moves_y) == 0
        if action < 3:
            assert moves_y == [0] * count
        else:
            assert any(moves_y)
        renamed += [(f'Index{action:02}', name + 'Ptr', 2 * action),
                    (f'Group{offset:04X}', name, offset)]
        renamed += [(f'R{offset:04X}_{i:02}', f'{name}Step{i:02}', o)
                    for i, o in enumerate(group_steps)]
        related.append(dict(action=action, primary_input=primary, name=name,
                            offset=offset, steps=count, MoveX=moves_x, MoveY=moves_y,
                            sum_MoveX=sum(moves_x), sum_MoveY=sum(moves_y)))
    strikes = []
    # Проверка четырёх ударных запросов из стойки и отсутствия смещения самой позиции в их шагах.
    for action, extra, name, count, next_action in (
            (12, 1, 'LowPunch', 2, 22), (13, 2, 'HighPunch', 2, 22),
            (14, 4, 'LowKick', 5, 0), (15, 8, 'HighKick', 5, 0)):
        chosen = next(row[4] for row in rules if 0 & row[0] == row[1] and extra & row[2] == row[3])
        assert chosen == action
        offset = int.from_bytes(bar[2 * action:2 * action + 2], 'little')
        assert bar[offset:offset + 4] == bytes((count, 0, 0, next_action))
        group_steps = [offset + 4 + 14 * i for i in range(count)]
        assert all(bar[o + 1:o + 5] == bytes(4) for o in group_steps)
        renamed += [(f'Index{action:02}', name + 'Ptr', 2 * action),
                    (f'Group{offset:04X}', name, offset)]
        renamed += [(f'R{offset:04X}_{i:02}', f'{name}{i:02}', o)
                    for i, o in enumerate(group_steps)]
        strikes.append(dict(action=action, extra_input=extra, name=name, offset=offset,
                            steps=count, next_action=next_action, position_deltas_zero=True))
    # Проверка общего заключительного действия двух ударов рукой и его возврата к стойке.
    recovery_offset = int.from_bytes(bar[44:46], 'little')
    assert recovery_offset == 0x50E
    assert bar[recovery_offset:recovery_offset + 4] == bytes((1, 0, 0, 0))
    recovery_step = bar[recovery_offset + 4:recovery_offset + 18]
    assert recovery_step[0] == 2 and recovery_step[1:5] == bytes(4)
    renamed += [('Index22', 'PunchRecPtr', 44),
                ('Group050E', 'PunchRecover', recovery_offset),
                ('R050E_00', 'PunchRecover00', recovery_offset + 4)]
    # Проверка переходов при удержании и отпускании клавиш, дополнительный набор равен нулю.
    def select(action, primary, extra=0):
        start = word(0x44DE + 2 * action) - 0x4000
        choices = [engine[start + 1 + 5 * i:start + 6 + 5 * i]
                   for i in range(engine[start])]
        return next((r[4] for r in choices if primary & r[0] == r[1] and extra & r[2] == r[3]), action)

    posture_edges = [(0, 0, 0), (0, 2, 4), (0, 18, 9), (18, 2, 18), (18, 0, 6), (18, 16, 18),
                     (0, 16, 9), (9, 16, 9), (9, 0, 10),
                     (9, 2, 9), (9, 18, 4),
                     (18, 18, 11), (11, 18, 11), (11, 2, 5),
                     (11, 16, 6), (11, 0, 11)]
    for old, primary, new in posture_edges:
        assert select(old, primary) == new
    postures = []
    for action, name, count, flags, repeat, following in (
            (4, 'DuckEnter', 1, 0, 0, 18), (5, 'DuckResume', 1, 0, 0, 18),
            (6, 'DuckExit', 1, 0, 0, 0), (9, 'BlockStand', 2, 64, 1, 0),
            (10, 'BlockExit', 1, 0, 0, 0), (11, 'BlockDuck', 2, 64, 1, 0),
            (18, 'DuckHold', 1, 64, 0, 0)):
        offset = int.from_bytes(bar[2 * action:2 * action + 2], 'little')
        assert bar[offset:offset + 4] == bytes((count, flags, repeat, following))
        group_steps = [offset + 4 + 14 * i for i in range(count)]
        assert all(bar[o + 1:o + 5] == bytes(4) for o in group_steps)
        renamed += [(f'Index{action:02}', name + 'Ptr', 2 * action),
                    (f'Group{offset:04X}', name, offset)]
        renamed += [(f'R{offset:04X}_{i:02}', f'{name}{i:02}', o)
                    for i, o in enumerate(group_steps)]
        postures.append(dict(action=action, name=name, offset=offset, steps=count,
                             flags=flags, repeat=repeat, next_action=following,
                             position_deltas_zero=True))
    # Проверка ударов из приседания и трёх прыжков по реальным правилам, без домысла о нанесённом уроне.
    contextual = []
    for action, name, pointer, origin, primary, extra_inputs, count, expected_x, following in (
            (16, 'DuckLowKick', 'DuckLowKickPtr', 18, 2, (4,), 3, 0, 18),
            (17, 'DuckHighKick', 'DuckHiKickPtr', 18, 2, (8,), 3, 0, 18),
            (19, 'DuckPunch', 'DuckPunchPtr', 18, 2, (1, 2), 3, 0, 18),
            (28, 'AirPunchUp', 'AirPunchUpPtr', 3, 0, (1, 2), 16, 0, 0),
            (29, 'AirPunchFwd', 'AirPunchFwdPtr', 7, 0, (1, 2), 12, 1, 0),
            (30, 'AirPunchBack', 'AirPunchBkPtr', 8, 0, (1, 2), 12, -1, 0),
            (31, 'AirKickUp', 'AirKickUpPtr', 3, 0, (4, 8), 16, 0, 0),
            (32, 'AirKickFwd', 'AirKickFwdPtr', 7, 0, (4, 8), 12, 1, 0),
            (33, 'AirKickBack', 'AirKickBackPtr', 8, 0, (4, 8), 12, -1, 0)):
        assert all(select(origin, primary, extra) == action for extra in extra_inputs)
        offset = int.from_bytes(bar[2 * action:2 * action + 2], 'little')
        assert bar[offset:offset + 4] == bytes((count, 0, 0, following))
        group_steps = [offset + 4 + 14 * i for i in range(count)]
        moves_x = [int.from_bytes(bar[o + 1:o + 3], 'little', signed=True) for o in group_steps]
        moves_y = [int.from_bytes(bar[o + 3:o + 5], 'little', signed=True) for o in group_steps]
        if origin == 18:
            assert moves_x == moves_y == [0] * count
        else:
            assert moves_x == [expected_x] * (count - 1) + [0]
            assert sum(moves_y) == (-6 if origin == 3 else -10)
        renamed += [(f'Index{action:02}', pointer, 2 * action),
                    (f'Group{offset:04X}', name, offset)]
        renamed += [(f'R{offset:04X}_{i:02}', f'{name}{i:02}', o)
                    for i, o in enumerate(group_steps)]
        contextual.append(dict(action=action, name=name, pointer=pointer,
                               origin_action=origin, primary_input=primary,
                               extra_inputs=list(extra_inputs), offset=offset,
                               steps=count, next_action=following,
                               MoveX=moves_x, MoveY=moves_y,
                               preserved_frame_index=origin != 18))
    # Проверка совпадения вертикальных приращений пар воздушных ударов, полная траектория зависит от входного индекса.
    by_action = {row['action']: row for row in contextual}
    for first, second in ((28, 31), (29, 32), (30, 33), (29, 30), (32, 33)):
        assert by_action[first]['MoveY'] == by_action[second]['MoveY']
    # Проверка приоритета отпускания приседания над четырьмя ударными запросами.
    assert all(select(18, 0, extra) == 6 for extra in (1, 2, 4, 8))
    # Проверка двух сочетаний шага назад с ударом и последовательных ударных продолжений.
    linked = []
    for action, name, pointer, origins, primary, extra, count, following in (
            (20, 'BackHighKick', 'BackHiKickPtr', (2,), 8, 8, 4, 0),
            (21, 'BackLowKick', 'BackLowKickPtr', (2,), 8, 4, 4, 0),
            (23, 'ChainLow', 'ChainLowPtr', (22,), 0, 1, 3, 24),
            (24, 'ChainRecover', 'ChainRecPtr', (), 0, 0, 1, 0),
            (25, 'ChainLowInit', 'ChainLoInitPtr', (24,), 0, 1, 1, 12),
            (26, 'ChainHigh', 'ChainHighPtr', (22,), 0, 2, 3, 24),
            (27, 'ChainHiInit', 'ChainHiInitPtr', (24,), 0, 2, 1, 13),
            (34, 'TurnBegin', 'TurnBeginPtr', (), 0, 0, 1, 35),
            (35, 'TurnFinish', 'TurnFinishPtr', (), 0, 0, 1, 0)):
        assert all(select(origin, primary, extra) == action for origin in origins)
        offset = int.from_bytes(bar[2 * action:2 * action + 2], 'little')
        assert bar[offset:offset + 4] == bytes((count, 0, 0, following))
        group_steps = [offset + 4 + 14 * i for i in range(count)]
        assert all(bar[o + 1:o + 5] == bytes(4) for o in group_steps)
        renamed += [(f'Index{action:02}', pointer, 2 * action),
                    (f'Group{offset:04X}', name, offset)]
        renamed += [(f'R{offset:04X}_{i:02}', f'{name}{i:02}', o)
                    for i, o in enumerate(group_steps)]
        linked.append(dict(action=action, name=name, pointer=pointer,
                           origin_actions=list(origins), primary_input=primary,
                           extra_input=extra, offset=offset, steps=count,
                           next_action=following, position_deltas_zero=True))
    # Проверка непосредственного запроса разворота и отдельного переключения стороны при загрузке #23.
    assert engine[0x157:0x15D] == bytes.fromhex('3e22dd7705c9')
    assert engine[0x2AD:0x2B2] == bytes.fromhex('fe23cc7042')
    assert engine[0x270:0x27B] == bytes.fromhex('08dd7e00ee01dd770008c9')
    # Проверка приоритета обычных ударов ногой из стойки и шага вперёд перед теми же сочетаниями.
    for origin in (0, 1):
        assert select(origin, 8, 8) == 15 and select(origin, 8, 4) == 14
    # Проверка единого ASM-набора кодов для всех именованных групп, без отдельной таблицы чисел в разборщике.
    expected_actions = {'ARCHIVEFIGHTERACTION.JUMPUP': 3,
                        'ARCHIVEFIGHTERACTION.PUNCHRECOVER': 22}
    for row in related + strikes + postures + contextual + linked:
        expected_actions['ARCHIVEFIGHTERACTION.' + row['name'].upper()] = row['action']
    assert action_symbols() == expected_actions
    assert set(expected_actions.values()) == set(range(36))
    input_rule_source = ROOT / 'Source/ArchiveEngine/Data/InputRules.asm'
    assert input_rule_source.read_text('utf-8').count('@ArchiveFighterAction.') == 46
    action_code_sources = ['Source/ArchiveEngine/ApplyFighterAction.asm',
                           'Source/ArchiveEngine/RequestFighterTurn.asm',
                           'Source/ArchiveEngine/ResumeWalkFwd.asm',
                           'Source/ArchiveEngine/ResumeWalkBack.asm']
    assert sum((ROOT / path).read_text('utf-8').count('@ArchiveFighterAction.')
               for path in action_code_sources) == 20
    named_target_count = source_text.count('@ArchiveFighterAction.')
    assert named_target_count == 37
    symbol_bytes = (ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes()
    symbols = json.loads(symbol_bytes)
    inverse = {}
    for old, new, offset in renamed:
        old_key, new_key = 'FighterPoseData.' + old, 'FighterPoseData.' + new
        assert symbols[new_key] == labels[new] == offset
        assert old_key not in symbols and old not in labels
        inverse[new_key] = old_key
    previous = {inverse.get(key, key): value for key, value in symbols.items()}
    restored = (json.dumps(previous, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    assert sha256(restored).hexdigest() == PREVIOUS_SYMBOLS_SHA256
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], BAR_sha256=sha256(bar).hexdigest(),
        source_sha256=sha256(source.read_bytes()).hexdigest(),
        current_symbols_sha256=sha256(symbol_bytes).hexdigest(),
        action_constants_source='Includes/Const/Include.inc',
        action_constants_sha256=sha256((ROOT / 'Includes/Const/Include.inc').read_bytes()).hexdigest(),
        input_rule_source_sha256=sha256(input_rule_source.read_bytes()).hexdigest(),
        symbolic_input_rule_actions=46,
        named_action_code_operands=20,
        action_code_source_sha256={path: sha256((ROOT / path).read_bytes()).hexdigest()
                                   for path in action_code_sources},
        named_action_constants=len(expected_actions), symbolic_NextAction_fields=named_target_count,
        previous_symbols_reconstructed_sha256=sha256(restored).hexdigest(),
        only_declared_names_changed_no_symbol_values_changed=True, renamed_count=len(renamed),
        renames=[dict(old=a, new=b, offset=c) for a, b, c in renamed],
        primary_input=1, extra_input=0, action=3, MoveX=dx, MoveY=dy,
        accumulated_MoveY=positions, original_BAR_bytes_preserved=True,
        related_sequences=related, strike_sequences=strikes, posture_sequences=postures,
        contextual_strike_sequences=contextual,
        linked_strike_and_turn_sequences=linked,
        all_36_indexed_action_names_established=True,
        punch_recovery=dict(action=22, offset=recovery_offset, steps=1, ticks=2,
                            next_action=0, position_deltas_zero=True,
                            sources=[12, 13], interruption_by_new_request_possible=True),
        posture_input_edges=[dict(source=a, primary=p, target=b) for a, p, b in posture_edges],
        remaining_action_names_and_unknown_bits_resolved=False,
        assembler_symbol_output_recreated=False, assembly_executed=False,
        CPU_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/JumpPoseNamesInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=result['passed'], renamed=len(result['renames']),
                         BAR_bytes_preserved=result['original_BAR_bytes_preserved'])))
