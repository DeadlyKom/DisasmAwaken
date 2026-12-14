"""Положение PLAYER и прямые ссылки в распакованном AWAKEN_D.

Документация: ../../../Docs/ActionPanelPhysicalData.md#промежуточная-редакция-awaken_d
"""
from hashlib import sha256
import json
from zipfile import ZipFile

from CheckActionParameterActivation import flat_action
from CheckControlsAuthorDemoHyperJump import MAIN, unpack
from CheckStationFlightCycle import DISK, ROOT


ORIGIN = 0x6000
DEMO_PLAYER, CURRENT_PLAYER = 0xAE80, 0xA780
OPEN_OFFSETS = (0x0D, 0x0E, 0x11, 0x13)


def word_positions(data, address):
    word = address.to_bytes(2, 'little')
    return [ORIGIN + i for i in range(len(data) - 1) if data[i:i + 2] == word]


def inspect():
    archives = ROOT / 'Tools/Disasm/Research/References/AuthorArchives'
    with ZipFile(archives / 'ArchiveAwakenAuthor.zip') as archive:
        scl = archive.read('AWAKEN_D.SCL')
    footer = MAIN + int.from_bytes(scl[MAIN + 4:MAIN + 6], 'little')
    assert scl[footer:footer + 13] == b'SPACE   C\x00\x60\x88\x9F'
    raw_demo = unpack(scl, MAIN)
    demo = bytes(ORIGIN) + raw_demo
    current = bytes(flat_action())
    old_panel = demo[DEMO_PLAYER:DEMO_PLAYER + 21]
    new_panel = current[CURRENT_PLAYER:CURRENT_PLAYER + 21]
    assert len(old_panel) == len(new_panel) == 21
    assert [(index, old, new) for index, (old, new) in
            enumerate(zip(old_panel, new_panel, strict=True)) if old != new] == [(0x0F, 0, 0x14)]
    assert old_panel[0x0C:0x15] == bytes.fromhex('00 0000 0000 00 FF 00 2E')
    assert ((DEMO_PLAYER - 0xA7C0) // 64, (CURRENT_PLAYER - 0xA100) // 64) == (0x1B, 0x1A)

    # Сравнение тела подготовителя с учётом перемещённых операндов.
    before_pc, after_pc = 0xF7C6, 0xE761
    old_body = demo[before_pc:0xF7F9]
    new_body = current[after_pc:0xE794]
    changes = [(offset, old_body[offset:offset + 2].hex(), new_body[offset:offset + 2].hex())
               for offset in (7, 13, 16, 30, 39, 48)]
    assert [old for _, old, _ in changes] == ['80ae', '7762', 'fbf7', '15fa', '18fa', '26fa']
    patches = bytearray(old_body)
    for offset, _, new in changes:
        patches[offset:offset + 2] = bytes.fromhex(new)
    assert patches == new_body
    assert demo[0xF7F9:0xF804] == current[0xE794:0xE79F]
    assert demo[0xF824:0xF82A] == bytes.fromhex('FD2180AE A7 C9')
    assert current[0xE7BF:0xE7C5] == bytes.fromhex('FD2180A7 A7 C9')

    positions = {offset: word_positions(raw_demo, DEMO_PLAYER + offset) for offset in range(21)}
    assert not any(positions[offset] for offset in OPEN_OFFSETS)
    # Контроли на физическом байте, скорости (словное чтение) и защите.
    for pc, offset, opcode in ((0x9DE2, 0x0C, 0x3A), (0x6B6F, 0x0F, 0x2A), (0x6B16, 0x14, 0x3A)):
        assert demo[pc:pc + 3] == bytes([opcode]) + (DEMO_PLAYER + offset).to_bytes(2, 'little')
        assert pc + 1 in positions[offset]

    # Низкое ядро переносится с #62D3 на #6000, операнды переходов уже содержат рабочие адреса.
    relocation = 0x2D3
    status_operations = [(0x65E9, '3A4092 FE50'), (0x6886, '3A4092'), (0x689E, '324092'),
                         (0x6AA3, '3A4092 FE40 D8')]
    for pc, encoded in status_operations:
        raw = bytes.fromhex(encoded)
        assert demo[pc:pc + len(raw)] == raw
    status_body = bytearray(demo[0x6886:0x68A2])
    assert status_body[5:8] == bytes.fromhex('E2BE65')
    assert status_body[11:14] == bytes.fromhex('F2C265')
    assert 0x65BE + relocation == 0x6891 and 0x65C2 + relocation == 0x6895
    for offset in (1, 25):
        assert status_body[offset:offset + 2] == bytes.fromhex('4092')
        status_body[offset:offset + 2] = bytes.fromhex('CD9B')
    for offset, target in ((6, 0x63A5), (12, 0x63A9)):
        status_body[offset:offset + 2] = target.to_bytes(2, 'little')
    assert status_body == current[0x639A:0x63B6]
    assert current[0x65F8:0x65FE] == bytes.fromhex('3ACD9B FE40 D8')
    return dict(passed=True, current_disk_sha256=sha256(DISK).hexdigest(),
                awaken_d_scl_sha256=sha256(scl).hexdigest(), demo_space_sha256=sha256(raw_demo).hexdigest(),
                demo_player=DEMO_PLAYER, current_player=CURRENT_PLAYER,
                demo_player_header=old_panel.hex(), current_player_header=new_panel.hex(),
                demo_prepare_entry=before_pc, current_prepare_entry=after_pc,
                prepare_operand_changes=changes, demo_load_special_player=0xF824,
                current_load_special_player=0xE7BF, matched_special_link_code=0x1A,
                status_comparison=dict(demo_status=0x9240, current_status=0x9BCD,
                    demo_physical_operations=[dict(address=pc, runtime=pc-relocation, bytes=encoded)
                                              for pc, encoded in status_operations],
                    current_writer=0x639A, current_threshold_reader=0x65F8,
                    equal_saturation_body_after_operand_relocation=True),
                literal_word_sites_by_offset=positions, open_offsets=list(OPEN_OFFSETS),
                indexed_and_computed_uses_excluded=False, assembly_executed=False, native_execution=False)


if __name__ == '__main__':
    result = inspect()
    report = ROOT / 'Tools/Disasm/Reports/DemoPlayerPanelInspection.json'
    report.write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print('Проверено перемещение PLAYER в AWAKEN_D и отсутствие четырёх буквальных адресов')
