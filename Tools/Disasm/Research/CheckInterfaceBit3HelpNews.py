"""Бит 3 Flags при открытии справки и новостей мышью."""

from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json

from CheckAuxiliaryMarkerDockingRoundTrip import install
from CheckInterfaceBit3Purchases import CACHE, FLAGS, observe
from CheckMapCallbackMouseOrigin import ROOT, check


def run_profile(activation_key, mask):
    snapshots = []
    events = Counter()

    def observe_mouse(cpu, mouse, basic, follow):
        install(cpu, events, {0x9C3D, 0x9C3E})
        result, frames = observe(cpu, mouse, None, basic, lambda *_: follow(), mask, frame_count=8)
        snapshots.extend(frames)
        return result

    with redirect_stdout(io.StringIO()):
        result = check(first_press_chord=True, activation_key=activation_key, mouse_observer=observe_mouse)
    return result, snapshots, events


def inspect():
    profiles = []
    for panel, key, callback in (('help', 9, 0x7A92), ('news', 2, 0x7AAE)):
        result, original, original_stack = run_profile(key, 0)
        changed_result, changed, changed_stack = run_profile(key, 8)
        assert result == changed_result
        baseline = json.loads((ROOT / f'Tools/Disasm/Reports/{panel.capitalize()}CallbackFirstPressChordVerification.json').read_bytes())
        for field in ('original_disk_sha256', 'frames', 'callbacks', 'repaints'):
            assert result[field] == baseline[field], (panel, field)
        assert result['observed_callback_target'] == callback

        evidence = []
        for frame, (left, right) in enumerate(zip(original, changed, strict=True), 1):
            assert {key: value for key, value in left.items() if key != 'banks'} == {
                key: value for key, value in right.items() if key != 'banks'}, (panel, frame)
            differences = [(bank, offset, old, new)
                           for bank, (previous, modified) in enumerate(zip(left['banks'], right['banks'], strict=True))
                           for offset, (old, new) in enumerate(zip(previous, modified, strict=True)) if old != new]
            assert {offset for bank, offset, _, _ in differences if bank == 0 and offset in FLAGS} == set(FLAGS)
            assert all(old ^ new == 8 for bank, offset, old, new in differences if bank == 0 and offset in FLAGS)
            remaining = [(bank, offset, old, new) for bank, offset, old, new in differences
                         if bank != 0 or offset not in FLAGS]
            expected = {1: [], 2: [(0, CACHE, 0x40, 0x48), (2, 0x1C3D, 4, 8), (2, 0x1C3E, 0x41, 0x49)]}
            assert remaining == expected.get(frame, [(0, CACHE, 3, 11)]), (panel, frame, remaining)
            evidence.append(dict(frame=frame, path_sha256=left['path_sha256'], io_sha256=left['io_sha256'],
                                 register_sha256=sha256(json.dumps(left['registers']).encode()).hexdigest(),
                                 bitmap_and_attributes_sha256=sha256(left['banks'][5][:0x1B00]).hexdigest(),
                                 flags_changed=len(FLAGS),
                                 additional_differences=remaining))
        stack_differences = [dict(operation=mode, PC=pc, address=address, value=value,
                                  baseline=original_stack[mode, pc, address, value],
                                  stimulated=changed_stack[mode, pc, address, value])
                             for mode, pc, address, value in sorted(set(original_stack) | set(changed_stack))
                             if original_stack[mode, pc, address, value] != changed_stack[mode, pc, address, value]]
        assert {(row['operation'], row['PC']) for row in stack_differences} == {
            ('read', 0x9C07), ('write', 0x9AF6)
        }
        profiles.append(dict(panel=panel, activation_key=key, callback=callback, frames=evidence,
                             stack_differences=stack_differences,
                             original_UI_ISR_entries=result['UI_ISR_entries']))
    return dict(passed=True, disk_sha256=result['original_disk_sha256'], profiles=profiles,
                altered_data=dict(bank=0, flag_offsets=FLAGS, mask=8),
                CPU_paths_ports_registers_and_remaining_RAM_match=True,
                other_consumers_excluded=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    report = ROOT / 'Tools/Disasm/Reports/InterfaceBit3HelpNewsVerification.json'
    report.write_text(json.dumps(inspect(), indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены флаги при открытии справки и новостей мышью')
