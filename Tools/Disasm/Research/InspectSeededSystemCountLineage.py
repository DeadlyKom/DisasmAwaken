"""Свёртка ключа системы в KARTA, CONTROL и архивном CONTROL.C.

Документация: ../../../Docs/ControlsSeededParameters.md#связь-с-числом-планет-на-карте
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckStationFlightCycle import DISK, ROOT, payload


def compare_operands(earlier, current, substitutions):
    normalized = bytearray(earlier)
    for offset, old, new in substitutions:
        assert normalized[offset:offset + 2] == old.to_bytes(2, 'little')
        normalized[offset:offset + 2] = new.to_bytes(2, 'little')
    assert normalized == current


def system_count(key):
    first_low, first_high, second_low, second_high = key
    return max(((first_low ^ first_high ^ second_low ^ second_high) & 7) - 1, 0)


def inspect():
    archive_path = ROOT / 'Tools/Disasm/Research/References/AuthorArchives/ArchiveAwakenSources.zip'
    with ZipFile(archive_path) as archive:
        old_origin, old_controls, _ = read_entry(archive.read('awk1.trd'), b'CONTROL C')
    assert old_origin == 0xE013
    controls, karta, action, station = (payload(slot) for slot in (23, 7, 17, 4))

    seed_body = controls[0x03BC:0x03FE]
    archive_operands = ((0x0A, 0xE49E, 0xDEA7), (0x18, 0x6E34, 0x6E2B), (0x24, 0xE354, 0xDD5D))
    compare_operands(old_controls[0x047E:0x04C0], seed_body, archive_operands)
    compare_operands(old_controls[0x03FB:0x040D], controls[0x0339:0x034B],
                     ((4, 0xE491, 0xDE9A),))
    assert controls[0x033F:0x0342] == bytes.fromhex('328B68')

    map_body = karta[0x09B9:0x09FB]
    comparison_prefix = ((0x0A, 0xC9C6, 0xDEA7), (0x0F, 0x631C, 0x9B15),
                         (0x13, 0x631E, 0x9B17), (0x18, 0xE779, 0x6E2B))
    compare_operands(map_body[:0x1A], seed_body[:0x1A], comparison_prefix)
    assert map_body[0x28:] == seed_body[0x28:]
    assert map_body[0x1A:0x28] == bytes.fromhex('F5FE030E0020010CCDF3A910FBD1')
    assert seed_body[0x1A:0x28] == bytes.fromhex('4F79FE030E0020010CCD5DDD10FB')
    assert action[0x1068:0x10A9] == karta[0x2779:0x27BA]

    generator_operands = tuple((offset, source, target) for offset, source, target in
        ((2, 0x631C, 0x9B15), (6, 0x631E, 0x9B17), (0x1E, 0x631C, 0x9B15), (0x22, 0x631E, 0x9B17)))
    compare_operands(station[0x49F3:0x4A1D], controls[0x027F:0x02A9], generator_operands)

    report_bytes = (ROOT / 'Tools/Disasm/Reports/ActionStationTemplateFlightVerification.json').read_bytes()
    flight = json.loads(report_bytes)
    assert flight['passed'] and flight['disk_sha256'] == sha256(DISK).hexdigest()
    first_key = station[0x383F:0x3843]
    selected_key = bytes.fromhex(flight['hyperjump']['selected_context'])[:4]
    counted = [system_count(key) for key in (first_key, selected_key)]
    assert counted == [1, 4]
    writes = flight['wide_vector_count_after_hyperjump']['writer_at_initial_departure_and_reload']
    assert [(row['pc'], row['source_bank'], row['value']) for row in writes] == [
        (0xDE1D, 1, value) for value in counted]
    assert counted[-1] == flight['wide_vector_count_after_hyperjump']['value_after_reload']
    return dict(passed=True, original_disk_sha256=flight['disk_sha256'],
                archive_sha256=sha256(archive_path.read_bytes()).hexdigest(),
                historical_CONTROL_seeded_routine=0xE491, current_CONTROL_seeded_routine=0xDE9A,
                all_66_bytes_match_after_substitutions=archive_operands,
                old_and_current_Counter_destination=0x688B,
                current_KARTA_routine=0xC9B9, matching_normalized_prefix_bytes=0x1A,
                matching_suffix_bytes=0x1A, identical_classifier_bytes=0x41,
                matched_generator_bytes=0x2A, generator_data_operand_substitutions=generator_operands,
                first_and_destination_keys_hex=[key.hex() for key in (first_key, selected_key)],
                first_and_destination_counts=counted, retained_flight_report_sha256=sha256(report_bytes).hexdigest(),
                other_runtime_counter_writers_excluded=False,
                wide_vector_identity_for_each_planet_proved=False,
                CPU_execution=False, native_execution=False, assembly_executed=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT / 'Tools/Disasm/Reports/SeededSystemCountLineageInspection.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Сверены 66 байтов генератора индексов, общий классификатор и два системных ключа.')
