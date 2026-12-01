"""Условия на входной SP относительно SeenFlags и парного байта таблицы.

Документация: ../../../Docs/ClipCases.md#стековые-писатели-seenflags-и-условия-на-sp
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectMapStackReadDomains import inspect as prove_stack_domains
from InspectFirstMapStackCertificate import inspect as verify_first_map_certificate

ROOT = Path(__file__).resolve().parents[3]
TARGETS = {0xDE39, 0xDF39}


def intervals(values):
    result = []
    for value in sorted(values):
        if result and value == result[-1][1] + 1:
            result[-1][1] = value
        else:
            result.append([value, value])
    assert {n for first, last in result for n in range(first, last + 1)} == set(values)
    return result


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    domain_bytes = (reports / 'MapStackReadDomainsInspection.json').read_bytes()
    certificate_bytes = (reports / 'FirstMapStackCertificateInspection.json').read_bytes()
    domains, certificate = json.loads(domain_bytes), json.loads(certificate_bytes)
    # Повторный запуск символьных обходов и проверки сохранённого CPU-свидетельства, без нового CPU-прогона.
    assert json.loads(json.dumps(prove_stack_domains())) == domains
    assert json.loads(json.dumps(verify_first_map_certificate())) == certificate
    nonstack_bytes = (reports / 'MapSeenFlagsWriteDomainInspection.json').read_bytes()
    nonstack = json.loads(nonstack_bytes)
    assert domains['passed'] and certificate['passed'] and nonstack['passed']
    disk_hash = sha256((ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()).hexdigest()
    assert domains['original_disk_sha256'] == certificate['original_disk_sha256'] == nonstack['original_disk_sha256'] == disk_hash
    for key, name in (('control_flow_sha256', 'ControlFlow.json'), ('functions_sha256', 'Functions.json')):
        assert domains[key] == nonstack[key] == sha256((reports / name).read_bytes()).hexdigest()
    assert nonstack['producer_sha256'] == sha256(Path(__file__).with_name('InspectMapSeenFlagsWriteDomain.py').read_bytes()).hexdigest()
    assert domains['producer_sha256'] == sha256(Path(__file__).with_name('InspectMapStackReadDomains.py').read_bytes()).hexdigest()
    assert certificate['producer_sha256'] == sha256(Path(__file__).with_name('InspectFirstMapStackCertificate.py').read_bytes()).hexdigest()
    known = set(domains['all_Map_stack_store_positions'])
    assert known == {row['PC'] for row in nonstack['stack_or_other_store_sites_not_excluded']}
    assert len(known) == 390 and not domains['Map_stack_store_positions_outside_these_profiles']
    patterns, profiles, covered = {}, [], set()
    # Перенос каждого условного смещения записи в точный 16-битовый домен входного SP.
    for profile in domains['symbolic_profiles']:
        sites = profile['own_Map_stack_write_sites']
        offsets = {offset + byte for row in sites for offset in row['word_offsets'] for byte in (0, 1)}
        assert offsets == set(profile['own_Map_stack_write_byte_offsets'])
        covered.update(row['PC'] for row in sites)
        pattern = tuple(sorted(offsets))
        if pattern not in patterns:
            forbidden = {(target - offset) & 65535 for target in TARGETS for offset in pattern}
            # Независимая проверка всего диапазона SP, а не только концов полученных интервалов.
            actual = {sp for sp in range(65536) if any(((sp + offset) & 65535) in TARGETS for offset in pattern)}
            assert actual == forbidden
            patterns[pattern] = dict(offsets=list(pattern), forbidden=intervals(forbidden))
        profiles.append(dict(root=profile['root'], stop=profile['stop'], scope=profile['model_scope'],
            write_positions=[row['PC'] for row in sites], byte_offsets=list(pattern),
            forbidden_entry_SP_intervals=patterns[pattern]['forbidden'],
            SP_contract_summary_sites=profile['SP_contract_summary_sites'],
            actual_entry_SP_not_established=True))
    assert covered == known and len(profiles) == 43 and len(patterns) == 8
    union = {offset for pattern in patterns for offset in pattern}
    assert union == set(range(-24, 0))
    scene_forbidden = {(target - offset) & 65535 for target in TARGETS for offset in union}
    assert intervals(scene_forbidden) == [[0xDE3A, 0xDE51], [0xDF3A, 0xDF51]]

    # Привязка только первого достигнутого входа, другие корни этим значением SP не подменяются.
    entry = certificate['observed_entry']
    assert (entry['PC'], entry['SP'], entry['return_address']) == (0xC000, 0x5FF7, 0x6D9B)
    first = next(p for p in profiles if p['root'] == 0xC000 and p['stop'] == 0xC173)
    first_writes = {(entry['SP'] + offset) & 65535 for offset in first['byte_offsets']}
    assert first_writes == set(certificate['own_Map_stack_writes'])
    assert not first_writes.intersection(TARGETS)
    assert entry['SP'] not in scene_forbidden
    borrowed = certificate['sector_POP_read_interval']
    assert borrowed == [0xF1FE, 0xF5FF] and not any(borrowed[0] <= target <= borrowed[1] for target in TARGETS)

    result = dict(passed=True, producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=disk_hash, control_flow_sha256=domains['control_flow_sha256'],
        functions_sha256=domains['functions_sha256'],
        dependencies_sha256=dict(MapStackReadDomainsInspection=sha256(domain_bytes).hexdigest(),
            FirstMapStackCertificateInspection=sha256(certificate_bytes).hexdigest(),
            MapSeenFlagsWriteDomainInspection=sha256(nonstack_bytes).hexdigest()),
        targets=sorted(TARGETS), stack_store_positions=len(known),
        profiles=profiles, offset_patterns=list(patterns.values()),
        full_16bit_SP_checks=len(patterns) * 65536,
        union_of_profile_offsets=[-24, -1],
        conservative_forbidden_entry_SP_intervals=intervals(scene_forbidden),
        matched_first_map_entry=entry, first_map_own_stack_writes=sorted(first_writes),
        first_map_own_stack_writes_outside_both_targets=True,
        borrowed_sector_POP_read_interval=borrowed,
        all_390_positions_have_some_conditional_profile=True,
        profiles_cover_all_actual_call_chains_or_entry_SP_values=False,
        callee_summary_effects_require_preserved_SP_contracts=True,
        own_Map_stack_offsets_do_not_exhaust_non_Map_callee_data_writes=True,
        symbolic_walks_reexecuted=True, retained_CPU_origin_reexecuted=False,
        original_return_words_restore_operands_RasterStack_and_clip_tables_required=True,
        asynchronous_IRQ_NMI_external_writers_generated_code_other_phases_exhausted=False,
        global_unused_bits_or_authorial_purpose_proved=False,
        CPU_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'MapSeenFlagsStackDomainInspection.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('390 позиций, 43 условных профиля, 8 областей смещений, первый SP=5FF7 вне запрещённых интервалов')
    return result


if __name__ == '__main__':
    inspect()
