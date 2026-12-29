"""Сверяет всю исходную страницу DOTB в CONTROL0 с авторским резервом."""
import argparse
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile

from CheckControlsArchivedHyperEffect import read_entry
from CheckIntro import ROOT


RESOURCES = (
    (0x0546, 0x0600, 'Source/Controls/Resources/DotBufferPageTail.bin', 'CONTROL0_AUTHORED_DOT_BUFFER_TAIL',
     'Конец исходной страницы DOTB после 35 пар Y и X'),
)


def inspect_flight():
    from CheckActionStationTemplateFlight import check_route
    from CheckBootBankFileReads import check_intro_transition
    from CheckStationFlightCycle import DISK, payload
    from skoolkit.simutils import PC

    research = ROOT / 'Tools/Disasm/Research'
    basic = (research / 'vendor/skoolkit-10.1/skoolkit/resources/128-1.rom').read_bytes()
    dos = (research / 'Runtime/Unreal/rom/trdos504t.rom').read_bytes()
    symbols = json.loads((ROOT / 'Tools/Disasm/Reports/Symbols.json').read_bytes())
    dotb = payload(22)[0x500:0x600]
    assert dotb == bytes(256) and (ROOT / RESOURCES[0][2]).read_bytes() == dotb[70:]
    reads, writes = Counter(), Counter()
    tail_write_order = []

    def observe(cpu, *args, **kwargs):
        memory = cpu.memory
        executing = False

        def record(events, address, value):
            if executing and isinstance(address, int) and 0xC500 <= address < 0xC600 and memory.o7ffd & 7 == 1:
                event = (cpu.registers[PC], address, value)
                events[event] += 1
                if events is writes and address >= 0xC546:
                    tail_write_order.append(event)

        class Observed(type(memory)):
            def __getitem__(self, address):
                value = super().__getitem__(address)
                record(reads, address, value)
                return value

            def __setitem__(self, address, value):
                record(writes, address, value)
                super().__setitem__(address, value)

        memory.__class__ = Observed
        for opcode, instruction in enumerate(tuple(cpu.opcodes)):
            def execute(instruction=instruction):
                nonlocal executing
                executing = True
                try:
                    return instruction()
                finally:
                    executing = False
            cpu.opcodes[opcode] = execute

        return check_route(cpu, *args, **kwargs, symbols=symbols, dock=True)

    with redirect_stdout(io.StringIO()):
        route = check_intro_transition(basic, dos, 0, mark_context=False, flight_check=observe)['flight_transition']
    assert route['hyperjump']['accepted'] and route['docking']['docking_frame'] == 246
    assert {address for _, address, _ in reads if address < 0xC546} == set(range(0xC500, 0xC546))
    tail_reads = Counter({key: count for key, count in reads.items() if key[1] >= 0xC546})
    tail_writes = Counter({key: count for key, count in writes.items() if key[1] >= 0xC546})
    assert dos[0x3FEC:0x3FEE] == b'\xED\xA2'
    tail_range = range(0xC546, 0xC600)
    assert not tail_reads
    disk_slices = {payload(slot)[0x546:0x600]: slot for slot in (7, 22)}
    assert len(disk_slices) == 2 and len(tail_write_order) == 3 * len(tail_range)
    load_order = []
    for offset in range(0, len(tail_write_order), len(tail_range)):
        block = tail_write_order[offset:offset + len(tail_range)]
        assert [(pc, address) for pc, address, _ in block] == [(0x3FEC, address) for address in tail_range]
        load_order.append(disk_slices[bytes(value for _, _, value in block)])
    assert Counter(load_order) == {7: 1, 22: 2}

    def summary(events):
        return [dict(PC=pc, address=address, value=value, count=count)
                for (pc, address, value), count in sorted(events.items())]

    return dict(passed=True, original_disk_sha256=sha256(DISK).hexdigest(), physical_bank=1,
                docking_frame=route['docking']['docking_frame'],
                points_reads=sum(reads.values()) - sum(tail_reads.values()),
                points_accessed=70, tail_reads=summary(tail_reads), tail_writes=summary(tail_writes),
                tail_write_slots_in_order=load_order, all_tail_writes_from_TRDOS_INI=True,
                whole_game_usage_proved=False, assembly_executed=False, native_execution=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--flight', action='store_true')
    args = parser.parse_args()
    if args.flight:
        result = inspect_flight()
        path = ROOT / 'Tools/Disasm/Reports/ControlsDotBufferFlightInspection.json'
        path.write_text(json.dumps(result, indent=2) + '\n', 'utf-8')
        print('Проверена страница DOTB в штатном полётном сценарии')
        return
    digest = sha256(args.archive.read_bytes()).hexdigest()
    assert digest == 'd3a9efb3b7d4dbd9a2c44f5ed4d43801723a2a9f6393e7266c7ebb57c6c3647b'
    with ZipFile(args.archive) as archive:
        disk = archive.read('awk1.trd')
    _, previous, _ = read_entry(disk, b'CONTROL0C')
    original = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    origin, current, _ = read_entry(original, b'CONTROL0C')
    assert origin == 0xC000
    _, source, _ = read_entry(disk, b'SPACE   a')
    _, stars, _ = read_entry(disk, b'STARHSUNa')
    _, labels, _ = read_entry(disk, b'LABELS  a')
    _, root_cache, _ = read_entry(disk, b'KORNI   d')
    _, squares, _ = read_entry(disk, b'#0E#0200d')
    assert len(root_cache) == 0x300 and len(squares) == 0x200
    assert previous[:0x600] == current[:0x600] == root_cache + squares + bytes(0x100)
    assert b'\x05m"#0E#0200.dat"\rDOTB:\r\x06\x8c\x05i\x06\x83#100\r' in source
    assert b'DOTB\x06\x8b\x04f50432\r' in labels
    assert b',DOTB\r' in stars and b',DOTB+1\r' in stars
    result = dict(passed=True, archive_sha256=digest, source='awk1.trd:SPACE.a',
                  authored_label='DOTB', dot_buffer_origin=0xC500, dot_buffer_bytes=0x100,
                  current_known_point_bytes=70, tail_origin=0xC546, tail_bytes=186,
                  matched_control0_prefix=0x600, tail_game_reader_proved=False,
                  assembly_executed=False, native_execution=False)
    path = ROOT / 'Tools/Disasm/Reports/ControlsArchivedDotBufferVerification.json'
    path.write_text(json.dumps(result, indent=2) + '\n', 'utf-8')
    print(json.dumps(result, indent=2))
    if args.publish:
        from ClassifyStationWorkspaceResources import publish

        publish(slot=22, origin=origin, ranges=((0x0546, 0x0600),), resources=RESOURCES,
                tag='ControlsArchivedDotBuffer', resource_module='CheckControlsArchivedDotBuffer',
                resource_name='CONTROLS_ARCHIVED_DOT_BUFFER', proof=dict(archive_proof=path.name))


if __name__ == '__main__':
    main()
