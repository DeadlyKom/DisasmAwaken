"""Зарегистрированные изменяемые цели полётных модулей рядом с HR-распаковщиком.

Документация: ../../../Docs/ActionUnpack.md#зарегистрированные-изменяемые-цели
"""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from CheckMusic import Simulator, get_registers, ROOT
from skoolkit.simutils import PC


REGIONS = {'Action', 'ActionBoot', 'Controls', 'ThreeD', 'Voxel'}
UNPACK = set(range(0xAB23, 0xAC44))


def word(memory, address):
    return memory[address] + 256 * memory[address + 1]


def full_word_targets(code):
    results = {}
    # Два CALL получают одно из двух исходных слов по знаку прежних флагов.
    controls = code['Controls']
    expected = {0xCC66: 'LD HL,#CE16', 0xCC69: 'JP P,#CC6F',
                0xCC6C: 'LD HL,#CE5D', 0xCC6F: 'LD (#CD31),HL',
                0xCC72: 'LD (#CDFC),HL'}
    for pc, operation in expected.items():
        assert controls[pc]['operation'] == operation
    memory = [0] * 65536
    for pc in expected:
        raw = bytes.fromhex(controls[pc]['hex'])
        memory[pc:pc + len(raw)] = raw
    cpu = Simulator(memory)
    targets = set()
    for flags in range(256):
        cpu.registers[:] = get_registers({'PC': 0xCC66, 'AF': flags}, None, False)
        cpu.run(start=0xCC66, stop=0xCC75)
        target = 0xCE5D if flags & 128 else 0xCE16
        assert word(memory, 0xCD31) == word(memory, 0xCDFC) == target
        targets.add(target)
    assert targets == {0xCE16, 0xCE5D}
    for pc in (0xCD30, 0xCDFB):
        results[('Controls', pc)] = dict(targets=sorted(targets), CPU_cases=256,
            source_prefix=[0xCC66, 0xCC75], source_prefix_must_execute=True)

    voxel = code['Voxel']
    # Проверка источника двух опкодов JR, внешняя запись произвольного опкода не предполагается.
    expected_opcode = {0xED26: 'SRL E', 0xED28: 'LD A,#30', 0xED2A: 'JR NC,#ED30',
                       0xED2C: 'INC C', 0xED2D: 'INC C', 0xED2E: 'LD A,#38',
                       0xED30: 'LD (#EE4A),A'}
    for pc, operation in expected_opcode.items():
        assert voxel[pc]['operation'] == operation
    memory = [0] * 65536
    for row in voxel.values():
        raw = bytes.fromhex(row['hex'])
        memory[row['address']:row['address'] + len(raw)] = raw
    cpu = Simulator(memory)
    targets = set()
    for input_C in range(256):
        for opcode in (0x30, 0x38):
            memory[0xEE4A] = opcode
            cpu.registers[:] = get_registers({'PC': 0xEE2D, 'BC': input_C}, None, False)
            cpu.run(start=0xEE2D, stop=0xEE56)
            skip = max(0, 32 - input_C // 2)
            first = 0xEE7A + 84 * skip
            target = first + (3 if opcode == 0x38 else 0)
            assert word(memory, 0xF921) == first
            assert word(memory, 0xEE78) == target
            targets.add(target)
    assert len(targets) == 66 and min(targets) == 0xEE7A and max(targets) == 0xF8FD
    results[('Voxel', 0xEE77)] = dict(targets=sorted(targets), CPU_cases=512,
        source_prefix=[0xEE2D, 0xEE56], source_prefix_must_execute=True,
        opcode_writer_prefix=[0xED26, 0xED33], allowed_JR_opcodes=[0x30, 0x38])
    return results


def direction_word_writers(code):
    """Прямые писатели слова 8D4E, без исключения косвенных записей."""
    import re
    found=[]
    for region,rows in code.items():
        for pc,row in rows.items():
            match=re.fullmatch(r'LD \(#([0-9A-F]{4})\),(A|HL|DE|BC|SP|IX|IY)',row['operation'])
            if not match:continue
            address=int(match[1],16);width=1 if match[2]=='A' else 2
            if address<=0x8D4F<address+width:found.append((region,pc,row['operation']))
    assert set(found)=={('Action',0x63DD,'LD (#8D4E),HL'),
        ('Action',0xDC4E,'LD (#8D4E),DE'),('Action',0xDD9C,'LD (#8D4E),DE'),
        ('ThreeD',0xDC4E,'LD (#8D4E),DE'),('ThreeD',0xDD9C,'LD (#8D4E),DE')}
    profiles=[]
    for start,stop in ((0xDC2F,0xDC52),(0xDD7D,0xDDA0)):
        memory=[0]*65536
        for pc,row in code['Action'].items():
            if start<=pc<stop:
                assert row['operation']==code['ThreeD'][pc]['operation']
                assert row['hex']==code['ThreeD'][pc]['hex']
                raw=bytes.fromhex(row['hex']);memory[pc:pc+len(raw)]=raw
        cpu=Simulator(memory);words=set()
        for value in range(256):
            memory[0x2000]=value
            cpu.registers[:]=get_registers({'PC':start,'HL':0x2000},None,False)
            cpu.run(start=start,stop=stop)
            expected=0x30A1 if value&0x30==0 else 0x38B1 if value&0x30==0x10 else 0x38A9
            assert word(memory,0x8D4E)==expected
            words.add(expected)
        assert words=={0x30A1,0x38A9,0x38B1}
        profiles.append(dict(start=start,stop=stop,CPU_cases=256,words=sorted(words),
                             Action_ThreeD_prefix_bytes_identical=True))
    memory=[0]*65536
    for pc in (0x63D8,0x63DB,0x63DD):
        row=code['Action'][pc];raw=bytes.fromhex(row['hex']);memory[pc:pc+len(raw)]=raw
    assert code['Action'][0x63D8]['operation']=='LD HL,#38A9'
    assert code['Action'][0x63DB]['operation']=='LD A,#10'
    cpu=Simulator(memory);cpu.run(start=0x63D8,stop=0x63E0)
    assert word(memory,0x8D4E)==0x38A9
    return dict(direct_writers=[dict(region=r,PC=p,operation=o) for r,p,o in sorted(found)],
                profiles=profiles,initialization_word=0x38A9,opcode_values=[0x30,0x38],
                input_byte_CPU_cases=512,initializer_CPU_cases=1,
                source_prefixes_must_execute=True,indirect_or_block_writers_exhausted=False,
                global_8D4F_invariant_proved=False)


def inspect():
    reports = ROOT / 'Tools/Disasm/Reports'
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']: row for row in manifest['entries']}
    flow_bytes = (reports / 'ControlFlow.json').read_bytes()
    code = {}
    checked = 0
    for group in json.loads(flow_bytes):
        if group['name'] not in REGIONS:
            continue
        code[group['name']] = {row['address']: row for row in group['instructions']}
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            offset = entries[row['slot']]['offset'] + row['offset']
            assert disk[offset:offset + len(raw)] == raw
            checked += 1
    registry_bytes = (reports / 'ModifiedCode.json').read_bytes()
    groups = defaultdict(list)
    for writer in json.loads(registry_bytes):
        region = writer.get('target_region', writer['region'])
        if region not in REGIONS:
            continue
        row = code[region].get(writer.get('target_instruction'))
        if row and row['operation'].startswith(('CALL ', 'JP ', 'JR ', 'DJNZ ')):
            assert writer['target_slot'] == row['slot']
            groups[(region, row['address'])].append(writer)
    assert len(groups) == 34
    full_words = full_word_targets(code)
    direction_writers = direction_word_writers(code)
    completed, pending = [], []
    for (region, pc), writers in sorted(groups.items()):
        row = code[region][pc]
        raw = bytes.fromhex(row['hex'])
        spans = {(writer['target'] - pc, writer['size']) for writer in writers}
        targets = None
        source = None
        if raw[0] in (0x18, 0x20, 0x28, 0x30, 0x38, 0x10) and spans == {(1, 1)}:
            targets = {(pc + 2 + value) & 65535 for value in range(-128, 128)}
            method = 'all_256_relative_displacements'
        elif raw[0] in (0xC3, 0xCD) and spans == {(1, 1)}:
            targets = {(raw[2] << 8) | low for low in range(256)}
            method = 'all_256_low_operand_bytes_fixed_high_byte'
        elif (region, pc) in full_words and spans == {(1, 2)}:
            source = full_words[(region, pc)]
            targets = set(source['targets'])
            method = 'original_writer_prefix_CPU_model'
        elif (region, pc) == ('Voxel', 0xEE4A) and spans == {(0, 1)}:
            targets = {0xEE4C, 0xEE53}
            method = 'JR_C_or_NC_from_original_ED26_ED30_prefix'
        item = dict(region=region, PC=pc, operation=row['operation'],
                    target_slot=row['slot'], target_offset=row['offset'],
                    writers=[dict(region=w['region'], PC=w['writer'],
                                  target=w['target'], size=w['size']) for w in writers])
        if targets is None:
            assert region in ('Action', 'ThreeD') and spans == {(0, 1)}
            item['reason'] = 'opcode_loaded_from_8D4F_value_domain_not_closed_here'
            pending.append(item)
            continue
        assert not targets.intersection(UNPACK), (region, pc)
        item.update(method=method, target_count=len(targets),
                    target_min=min(targets), target_max=max(targets),
                    UnpackResource_intersection=[])
        if source is not None:
            item['writer_proof'] = source
        completed.append(item)
    assert len(completed) == 26 and len(pending) == 8
    report = dict(passed=True, original_disk_sha256=sha256(disk).hexdigest(),
                  control_flow_sha256=sha256(flow_bytes).hexdigest(),
                  modified_code_sha256=sha256(registry_bytes).hexdigest(),
                  source_script_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                  instructions_verified=checked, completed=completed, pending=pending,
                  methods=dict(Counter(row['method'] for row in completed)),
                  direction_word_direct_writers=direction_writers,
                  original_instruction_families_and_registered_writers_required=True,
                  full_word_writer_prefixes_must_execute=True,
                  unregistered_writers_or_corruption_excluded=True,
                  all_runtime_entries_into_unpacker_proved=False,
                  assembly_executed=False, native_execution=False)
    (reports / 'UnpackModifiedControlTargetsInspection.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return dict(passed=True, control_sites=34, excluded_from_unpacker=26,
                pending_opcode_sites=8, CPU_cases=1281)


if __name__ == '__main__':
    print(json.dumps(inspect(), ensure_ascii=False))
