"""DrawRadar формирует BC и AF' для чтения End05.Unknown00 через счётчик допуска.

Документация: ../../../Docs/ActionSpawnPhysicalRows.md#чтение-после-настоящего-радара-и-хвоста-кадра
"""
from hashlib import sha256
import json
from pathlib import Path

from CheckActionParameterActivation import flat_action
from CheckActionTextQueueCalls import Memory, Ports
from CheckControlsTextQueue import base_memory
from CheckControlsRasterBackground import pixel_address
from CheckControlsRadarLoop import scale
from CheckMusic import Simulator, get_registers, PC, SP


ROOT = Path(__file__).resolve().parents[3]


class WatchedMemory(Memory):
    watching = False
    pc = None

    def __getitem__(self, address):
        value = super().__getitem__(address)
        if self.watching and isinstance(address, int) and address == 0x77C1:
            self.footer_reads.append((self.pc, value))
        return value

    def __setitem__(self, address, value):
        if self.watching and address == 0x77C1:
            self.footer_writes.append((self.pc, value))
        if self.watching and address == 0x7B61:
            self.counter_writes.append((self.pc, value))
        super().__setitem__(address, value)


def check():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    resources = {}
    for slot in (17, 22, 23):
        entry = next(row for row in manifest['entries'] if row['slot'] == slot)
        raw = (ROOT / (entry['path'] + '.bin')).read_bytes()
        assert raw == disk[entry['offset']:entry['offset'] + len(raw)]
        resources[slot] = raw
    action, controls = flat_action(), base_memory()
    assert bytes(action[0x6000:0x7F8F]) == resources[17][0x23D:0x21CC]
    assert bytes(action[0x7F8F:]) == resources[17][0x1F8F:]
    base = [bytearray(0x4000) for _ in range(8)]
    for bank, origin in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
        base[bank][:] = bytes(action[origin:origin + 0x4000])
    base[1][:] = bytes(controls[0xC000:])
    assert base[1][:len(resources[22])] == resources[22]
    assert base[1][0x1ADE:0x1ADE + len(resources[23])] == resources[23]
    flow_raw = (reports / 'ControlFlow.json').read_bytes()
    # Сверка обеих исполняемых программ с исходными дисковыми байтами до подготовки состояния.
    entries = {row['slot']: row for row in manifest['entries']}
    verified = 0
    for group in json.loads(flow_raw):
        if group['name'] not in ('Action', 'Controls'):
            continue
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset'] + row['offset']
            assert disk[start:start + len(raw)] == raw
            verified += 1
    symbol_raw = (reports / 'Symbols.json').read_bytes()
    symbols = json.loads(symbol_raw)
    check_icon = symbols['Controls.DrawRadar.CheckIcon']
    check_depth = symbols['Controls.DrawRadar.CheckDepth']
    # Независимая геометрия первого объекта, последняя ступень линии переходит из строки 127 в 128.
    assert 104 + scale(-32) == 92 and 144 + scale(-64) == 120
    assert 32 // 4 == 8 and pixel_address(92, 120 + 8) & 255 == 11
    profiles = []
    for phase in range(16):
        for initial_alternate_AF in (0, 0x7391, 0xFFFF):
            memory = WatchedMemory(banks=[bank.copy() for bank in base], out7ffd=0x11)
            memory.footer_reads, memory.footer_writes, memory.counter_writes = [], [], []
            cpu = Simulator(memory)
            ports = Ports(memory)
            cpu.set_tracer(ports)
            # Opcode 03 формируется настоящей свёрткой, входные слова ключа подготовлены.
            cpu.registers[:] = get_registers({'PC': 0xDDFB, 'HL': 3, 'DE': 0}, None, False)
            for _ in range(20):
                if cpu.registers[PC] == 0xDE0A:
                    break
                cpu.run()
            else:
                raise AssertionError('Свёртка не достигла DE0A')
            assert memory[0x7B60] == 3 and memory[0x7B59] == 128
            memory.out7ffd(0x10)
            # Первый объект оставляет AF'=0B09, второй задаёт BC=77C0 и отсекается по глубине 80.
            for pointer in (0xA100, 0xA140):
                for offset in range(64):
                    memory[pointer + offset] = 0
                memory[pointer + 1] = 1
            for address, value in ((0xA11B, 224), (0xA11D, 32), (0xA11F, 64),
                    (0xA15B, 192), (0xA15D, 119), (0xA15F, 128), (0xA180, 128), (0xA181, 128)):
                memory[address] = value
            for address in (0xA78F, 0xA790, 0x9C2B):
                memory[address] = 0
            positions = bytes(memory[0xA11A:0xA120]) + bytes(memory[0xA15A:0xA160])
            memory[0xBFFE], memory[0xBFFF] = 255, 63
            cpu.registers[:] = get_registers({'PC': 0x79A8, 'AF': 0xFF44, 'DE': 3, 'SP': 0xBFFE}, None, False)
            memory.watching = True
            for _ in range(2000):
                if cpu.registers[PC] == 0x3FFF:
                    break
                memory.pc = cpu.registers[PC]
                cpu.run()
            else:
                raise AssertionError('SetCountdown не завершён')
            memory.watching = False
            assert memory[0x7B61] == 8 and bytes(memory[0x77C1:0x77C3]) == bytes.fromhex('ff80')
            memory.out7ffd(0x11)
            memory[0xE2B0], memory[0xE2BC] = 0, phase
            ports.events.clear()
            handoffs = []
            for frame in range(1, 17):
                # Подготовлена рамка частичного кадра, далее регистры до ScheduleSpawn не присваиваются.
                memory.out7ffd(0x11)
                for address, value in ((0xBFFC, 0xBE), (0xBFFD, 0xAA), (0xBFFE, 0x5C), (0xBFFF, 0xA8)):
                    memory[address] = value
                cpu.registers[:] = get_registers({'PC': 0xE291, 'SP': 0xBFFC,
                    '^AF': initial_alternate_AF}, None, False)
                memory.watching = True
                writer_seen = rejected_seen = False
                preserve_alternate = False
                milestones = []
                for _ in range(30000):
                    r = cpu.registers
                    pc = r[PC]
                    index = r[8] * 256 + r[9]
                    if preserve_alternate:
                        assert r[16] * 256 + r[17] == 0x0B09
                    if pc in (0xAABE, 0xA85C, 0xA859, 0xA85E, 0xA867, 0x7B58):
                        assert r[2] * 256 + r[3] == 0x77C0
                        assert r[16] * 256 + r[17] == 0x0B09
                        milestones.append(pc)
                    if pc == 0x7B58:
                        assert writer_seen and rejected_seen and r[SP] == 0xBFFC
                        assert bytes(memory[0xBFFC:0xBFFE]) == bytes.fromhex('6aa8')
                        handoffs.append([frame, memory[0x7B61], r[2] * 256 + r[3], r[16] * 256 + r[17]])
                        preserve_alternate = False
                    if pc == 0xA86A or frame == 16 and pc in (0x79A8, 0x7B66):
                        break
                    if memory.o7ffd & 7 == 1 and pc == check_depth and index == 0xA140:
                        assert r[0] == 128
                        rejected_seen = True
                    memory.pc = pc
                    cpu.run()
                    if memory.o7ffd & 7 == 1 and pc == check_icon and index == 0xA100:
                        assert r[16] * 256 + r[17] == 0x0B09
                        writer_seen = preserve_alternate = True
                else:
                    raise AssertionError(('Не завершён мост кадра', phase, frame))
                memory.watching = False
                assert milestones == [0xAABE, 0xA85C, 0xA859, 0xA85E, 0xA867, 0x7B58]
                assert memory.o7ffd == 0x10
                assert memory[0x7B61] == (8 if frame < 8 else 10)
                assert not memory.footer_writes
                assert memory.footer_reads == ([] if frame < 16 else [(0x7B61, 255)])
                assert bytes(memory[0xA11A:0xA120]) + bytes(memory[0xA15A:0xA160]) == positions
            assert cpu.registers[PC] == 0x7B66 and cpu.registers[0] == 0xFE
            assert handoffs == [[n, 8 if n <= 8 else 10, 0x77C0, 0x0B09] for n in range(1, 17)]
            assert ports.events == [(0x7FFD, 0x10)] * 16
            profiles.append(dict(radar_phase=phase, initial_alternate_AF=initial_alternate_AF,
                handoff_count=16, first_gate_frame=8, read_frame=16,
                handoffs_sha256=sha256(json.dumps(handoffs).encode()).hexdigest(),
                footer_reads=memory.footer_reads, counter_writes=memory.counter_writes))
    result = dict(passed=True, cases=len(profiles), radar_and_bridge_calls=16 * len(profiles),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'], control_flow_sha256=sha256(flow_raw).hexdigest(),
        symbols_sha256=sha256(symbol_raw).hexdigest(), instructions_physically_checked=verified,
        resource_sha256={str(slot): sha256(raw).hexdigest() for slot, raw in resources.items()},
        dependency_sha256={name: sha256((Path(__file__).parent / name).read_bytes()).hexdigest()
            for name in ('CheckActionParameterActivation.py', 'CheckActionTextQueueCalls.py',
                'CheckControlsTextQueue.py', 'CheckControlsRasterBackground.py', 'CheckControlsRadarLoop.py')},
        first_object_signed_high_bytes=[-32, 32, 64], first_object_screen_XY=[92, 120],
        first_object_line_height=8, line_end_pixel_address=pixel_address(92, 128),
        AF_prime_writer_PC=check_icon, rejected_record_depth_check_PC=check_depth,
        all_handoffs_BC=0x77C0, all_handoffs_AF_prime=0x0B09, initial_original_spawn_phase=128,
        prepared_BC_or_AF_prime_between_radar_and_schedule=False,
        counter8_and_counter0A_produced_by_original_code=True, opcode3_produced_by_original_fold=True,
        prepared_key_words_counter_entry_arguments_object_cache_and_stack=True,
        object_cache_producer_or_complete_intervening_frames_executed=False,
        full_ResetFlightContext_or_native_key_origin_proved=False,
        final_random_call_and_external_return_executed=False,
        profiles=profiles, IRQ_execution=False, assembly_executed=False, native_execution=False)
    (reports / 'SpawnCounterRadarReadVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(len(profiles), 'профилей,', result['radar_and_bridge_calls'], 'радаров и передач, BC и AF\' получены кодом')
    return result


if __name__ == '__main__':
    check()
