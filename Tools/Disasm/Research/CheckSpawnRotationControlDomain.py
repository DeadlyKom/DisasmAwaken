"""Замкнутость обычных диапазонов управления и граница найденного примера поворотов.

Документация: ../../../Docs/ActionInputContextData.md#совместимость-найденных-углов-с-обычным-управлением
"""
from hashlib import sha256
import json
from pathlib import Path

from ActionControlKeyLayout import ENTRIES
from CheckActionParameterActivation import flat_action
from CheckIntro import ROOT
from CheckMusic import Simulator, get_registers
from ReferenceActionControlDecay import CHANNELS


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    memory = flat_action()
    checked = 0
    flat_checked = 0
    for region in json.loads(flow_bytes):
        if region['name'] != 'Action':
            continue
        for row in region['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            # Снимок полёта не содержит отдельную загрузочную релокацию #4200.
            if 0x6F55 <= row['address'] < 0x7017 or 0x76C7 <= row['address'] < 0x7799:
                assert bytes(memory[row['address']:row['address'] + len(raw)]) == raw
                flat_checked += 1
            checked += 1
    domains = {'X': set(range(4)) | set(range(253, 256)),
               'Y': set(range(4)) | set(range(253, 256)),
               'Turn': set(range(8)) | set(range(249, 256))}
    addresses = {'Y': 0x9B95, 'X': 0x9B96, 'Turn': 0x9B97}
    cpu = Simulator(memory)
    memory[0xBFFE:0xC000] = [255, 63]
    key_cases = 0
    for start, name, tag, channel, direction, add, limit, own, opposite, latch, address in ENTRIES:
        assert address == addresses[channel]
        for counter in range(256):
            for value in sorted(domains[channel]):
                for target in addresses.values():
                    memory[target] = 0
                memory[own], memory[opposite], memory[latch], memory[address] = counter, 0, 0, value
                cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
                cpu.run(start, 0x3FFF)
                assert memory[address] in domains[channel]
                assert all(memory[a] == 0 for a in addresses.values() if a != address)
                key_cases += 1
    decay_cases = 0
    for old, new, phase, address, *_ in CHANNELS:
        channel = next(name for name, target in addresses.items() if target == address)
        for old_request in (0, 1):
            for phase_value in range(256):
                for value in sorted(domains[channel]):
                    # Ненулевой общий запрос исключает отдельную ветвь освобождения объектов.
                    memory[0x6F56], memory[0x6F59] = 1, 1
                    for o, n, p, a, *_ in CHANNELS:
                        memory[o], memory[n], memory[p], memory[a] = 1, 0, 0, 0
                    memory[old], memory[new], memory[phase], memory[address] = old_request, 0, phase_value, value
                    cpu.registers[:] = get_registers(dict(SP=0xBFFE), None, False)
                    cpu.run(0x6F55, 0x3FFF)
                    assert memory[address] in domains[channel]
                    assert all(memory[a] == 0 for a in addresses.values() if a != address)
                    decay_cases += 1
    assert key_cases == decay_cases == 14848
    candidate_bytes = (reports / 'SpawnCounterRotationCandidate.json').read_bytes()
    candidate = json.loads(candidate_bytes)
    violations = []
    for index, angles in enumerate(candidate['angles']):
        for name, value in zip(('Y', 'X', 'Turn'), angles):
            if value not in domains[name]:
                violations.append(dict(rotation=index + 1, channel=name, value=value,
                                       signed_value=value if value < 128 else value - 256))
    assert violations == [dict(rotation=1, channel='X', value=136, signed_value=-120),
                          dict(rotation=1, channel='Turn', value=8, signed_value=8)]
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        candidate_sha256=sha256(candidate_bytes).hexdigest(),
        control_flow_sha256=sha256(flow_bytes).hexdigest(),
        original_Action_instructions_checked=checked, key_CPU_cases=key_cases,
        control_support_instructions_in_runtime_image_checked=flat_checked,
        decay_CPU_cases=decay_cases, byte_domains={name: sorted(values) for name, values in domains.items()},
        candidate_outside_ordinary_control_domain=violations,
        repeated_composition_of_checked_handlers_preserves_domains=True,
        initial_values_must_already_be_in_domains=True,
        original_control_algorithm_parameters_required=True,
        decay_old_request_zero_and_nonzero_classes_checked=True,
        decay_global_object_release_branch_executed=False,
        other_writers_and_corruption_exhausted=False,
        no_other_rotated_basis_witness_possible_proved=False,
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnRotationControlDomainVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('Управление: 29696 исходных CPU-сценариев, два нарушения в первой тройке кандидата')
    return result


if __name__ == '__main__':
    inspect()
