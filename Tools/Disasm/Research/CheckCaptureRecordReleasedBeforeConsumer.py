"""Освобождение захваченной записи эффектом до потребления PendingRecord.

Документация: ../../../Docs/ActionRecordLinkEvent.md#освобождение-записи-между-захватом-и-потребителем
"""
from hashlib import sha256
import argparse
import json
from pathlib import Path

import CheckActionCaptureAllRecordSlots as parent
from CheckMusic import PC

ROOT = Path(__file__).resolve().parents[3]


def classify_masks():
    flow = json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    code = {r['address']: r for g in flow if g['name'] == 'Action' for r in g['instructions']}
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {e['slot']: e for e in manifest['entries']}
    expected = {0xF759:'LD A,(IX+#0C)', 0xF75C:'AND A', 0xF75D:'JP Z,#F843',
        0xF760:'BIT 1,A', 0xF762:'JP NZ,#F7C6', 0xF765:'LD A,(IX+#12)',
        0xF768:'CP #12', 0xF76A:'JR NZ,#F792'}
    for pc, operation in expected.items():
        row = code[pc]
        assert row['operation'] == operation
        raw = bytes.fromhex(row['hex'])
        offset = entries[row['slot']]['offset']+row['offset']
        assert disk[offset:offset+len(raw)] == raw
    direct = [0]
    dispatch = [mask for mask in range(256) if mask & 2]
    effect_or_class12 = [mask for mask in range(1, 256) if not mask & 2]
    assert len(dispatch) == 128 and len(effect_or_class12) == 127
    assert set(direct+dispatch+effect_or_class12) == set(range(256))
    return dict(original_branch_instructions_checked=len(expected),
        masks_direct_to_current_handler=direct, masks_to_state_selection=dispatch,
        masks_to_effect_unless_class12=effect_or_class12,
        class12_has_separate_link_count_path=True,
        static_mask_partition=True, all_masks_full_CPU_paths_proved=False)


def check(initial_link_flags=4):
    assert 0 < initial_link_flags < 256 and not initial_link_flags & 2
    old_path = ROOT/'Tools/Disasm/Reports/ActionCaptureNaturalConsumerIntervalVerification.json'
    old_bytes = old_path.read_bytes()
    original_simulator = parent.Simulator
    observations = []

    class EffectSimulator(original_simulator):
        def __init__(self, memory, *args, **kwargs):
            active = [a for a in range(0xA100, 0xA740, 64) if memory[a+1] != 0x80]
            assert len(active) == 1
            self.record = active[0]
            # Подготовка только входной маски, остальная исходная фикстура сохранена.
            assert memory[self.record+0x0C] == 0
            memory[self.record+0x0C] = initial_link_flags
            self.observation = dict(record=self.record, initial_LinkFlags=initial_link_flags,
                                    captured=False, mark_for_reuse_entries=0)
            observations.append(self.observation)
            super().__init__(memory, *args, **kwargs)

        def run(self, *args, **kwargs):
            pc = self.registers[PC]
            memory = self.memory
            word = lambda address: memory[address] | memory[address+1] << 8
            if memory.o7ffd & 7 == 0 and pc == 0xE366:
                self.observation['captured'] = True
            if memory.o7ffd & 7 == 0 and pc == 0xF394:
                ix = self.registers[8] << 8 | self.registers[9]
                if ix == self.record:
                    self.observation['mark_for_reuse_entries'] += 1
                    self.observation['PendingRecord_at_release'] = word(0x635C)
            if pc == 0x635B:
                self.observation.update(PendingRecord_at_consumer=word(0x635C),
                    component0_at_consumer=word(self.record),
                    ReuseByte_at_consumer=memory[self.record+0x18],
                    LinkFlags_at_consumer=memory[self.record+0x0C])
            return super().run(*args, **kwargs)

    try:
        parent.Simulator = EffectSimulator
        result = parent.check(natural_interval=True)
    finally:
        parent.Simulator = original_simulator
        old_path.write_bytes(old_bytes)
    assert old_path.read_bytes() == old_bytes
    assert len(observations) == 25
    for row in observations:
        assert row['captured'] and row['mark_for_reuse_entries'] == 1, row
        assert row['PendingRecord_at_release'] == row['PendingRecord_at_consumer'] == row['record']
        assert row['component0_at_consumer'] == 0x8000 and row['ReuseByte_at_consumer'] == 0xFF
    return dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_producer_sha256=sha256(Path(parent.__file__).read_bytes()).hexdigest(),
        historical_parent_report_preserved=True,
        inherited_prepared_Gate_geometry_basis_class0_and_stack=True,
        initial_LinkFlags=initial_link_flags,
        only_initial_LinkFlags_changed=True,
        runtime_PC_SP_PendingRecord_or_record_fields_assigned_by_wrapper=False,
        source_result=result, observations=observations,
        natural_game_initial_state_or_all_classes_proved=False,
        IRQ_execution=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--flag-profiles', action='store_true')
    args = parser.parse_args()
    if args.flag_profiles:
        results = [check(mask) for mask in (1, 4, 8, 16, 32, 64, 128)]
        result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
            static_mask_partition=classify_masks(),
            initial_masks=[r['initial_LinkFlags'] for r in results],
            total_cases=sum(len(r['observations']) for r in results), results=results,
            all_256_masks_CPU_executed=False, individual_upper_bit_game_roles_proved=False,
            assembly_executed=False, native_execution=False)
        filename = 'CaptureRecordReleasedFlagProfilesVerification.json'
    else:
        result = check()
        filename = 'CaptureRecordReleasedBeforeConsumerVerification.json'
    (ROOT/'Tools/Disasm/Reports'/filename).write_text(
        json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, cases=result.get('total_cases', len(result.get('observations', []))))))
