"""Независимая проверка E289, разность полуширины и смещения по модулю 256."""
import json

from CheckArcPreparation import ROOT, Simulator, get_registers, make_context
from skoolkit.simutils import A, B, C, F, PC, R, SP, T


def check_entries(source):
    """Адрес входа проверяется вместе с физическим файлом верхнего окна."""
    from hashlib import sha256
    import re
    base = ROOT/'Tools/Disasm'
    disk = (base/'Disk/original.trd').read_bytes()
    manifest = json.loads((base/'Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {r['slot']: r for r in manifest['entries']}
    def data(slot,offset,size):
        start = entries[slot]['offset'] + offset
        assert 0 <= offset and offset+size <= entries[slot]['allocated_length']
        return disk[start:start+size]
    assert bytes(source) == data(7,0,entries[7]['allocated_length'])
    flow = (base/'Reports/ControlFlow.json').read_bytes()
    changes = (base/'Reports/ModifiedCode.json').read_bytes()
    code = {}
    links = []
    checked = 0
    branch = re.compile(r'(?:JP|CALL|JR|DJNZ) (?:[A-Z]+,)?#([0-9A-F]{4})')
    for area in json.loads(flow):
        name = area['name']
        for item in area['instructions']:
            pc = item['address']
            operation = item['operation']
            op = bytes.fromhex(item['hex'])
            assert op == data(item['slot'],item['offset'],len(op))
            checked += 1
            code[name,pc] = (item['slot'],op,operation)
            if re.search(r'#E2(?:8[9A-F]|9[0-8])\b',operation):
                links.append((name,pc,operation))
    # Соседняя подпрограмма кончается безусловным RET, все четыре CALL указывают на #E299.
    kart = {pc:item for (name,pc),item in code.items() if name=='Map'}
    assert kart[0xE288] == (7,b'\xC9','RET')
    assert kart[0xE298] == (7,b'\xC9','RET')
    calls = [pc for pc,(_,op,text) in kart.items() if text=='CALL #E299']
    assert sorted(calls)==[0xE03E,0xE059,0xE18E,0xE1A6]
    assert all(kart[pc][1]==bytes.fromhex('cd99e2') for pc in calls)
    assert not any(branch.fullmatch(text) and 0xE289<=int(text[-4:],16)<0xE299 for _,_,text in kart.values())
    assert not any(0x89<=a<=0x98 and b==0xE2 for a,b in zip(source,source[1:]))
    protected = set(range(0xE288,0xE2AB))
    for pc in calls:
        protected.update(range(pc,pc+3))
    for w in json.loads(changes):
        if w['target_slot']==7:
            assert protected.isdisjoint(range(w['target'],w['target']+w['size']))
    # Все числовые совпадения вне KARTA, включая адреса данных.
    assert set(links)=={('Music',0xE28C,'JR NC,#E28F'),('Music',0xE2A9,'LD (#E296),HL'),
                       ('Music',0xE2C6,'LD (#E296),HL'),('Music',0xE3D8,'LD (#E296),HL'),
                       ('Action',0xAABB,'CALL #E291'),('D3D',0xE3D9,'JP M,#E28D')}
    assert code['Action',0xAABB][0:2]==(17,bytes.fromhex('cd91e2'))
    assert code['Controls',0xE291][0:2]==(23,bytes.fromhex('dd21c0a0'))
    assert kart[0xE291]==(7,b'\xD9','EXX')
    assert code['Music',0xE28F][0]==10 and code['D3D',0xE28D][0]==6
    # Индекс вычисленного JP в KARTA складывается из двух кодов положения точки.
    assert [(pc,op) for pc,(_,_,op) in kart.items() if re.match(r'JP \(|RST ',op)]==[(0xD4DC,'JP (HL)')]
    assert bytes(source[0x14D0:0x14DD])==bytes.fromhex('26de5e2456eb11ddd4d5d5d5e9')
    valid = (0,1,2,4,5,6,8,9,10)
    targets = [source[0x1E00+i*16+j]+256*source[0x1F00+i*16+j] for i in valid for j in valid]
    assert all(0xD4DD<=pc<0xDB63 for pc in targets)
    # Один и тот же результат RRA поступает в ReferenceX и HalfXLimit без промежуточного изменения A.
    assert kart[0xD136][2]=='OR A' and kart[0xD137][2]=='RRA'
    assert kart[0xD13B][2]=='LD (#DFBF),A' and kart[0xD15C][2]=='LD (#DFC1),A'
    assert all(kart[pc][1][0]==0x32 for pc in range(0xD138,0xD162,3))
    return dict(original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(flow).hexdigest(),
                modified_code_sha256=sha256(changes).hexdigest(),instructions_checked=checked,
                karta_instructions=len(kart),other_contexts=links,direct_calls_to_E299=sorted(calls),
                normal_clip_pairs=len(targets),unique_clip_targets=len(set(targets)),entry_words_in_karta=0,
                registered_writes_into_entries_or_calls=0,global_inaccessibility_proved=False)


def main():
    _, source, _ = make_context()
    bindings = check_entries(source)
    same = same_flags = same_after_setup = 0
    memory = bytearray(65536)
    memory[0xC000:0xC000 + len(source)] = source
    assert memory[0xE289:0xE299] == bytes.fromhex('ed4bafdf3ac1df90d94f3ab3df5fd9c9')
    memory[0x7FFE:0x8000] = bytes((255, 63))
    sim = Simulator(memory)
    initial = get_registers({'PC': 0xE289, 'SP': 0x7FFE, 'HL': 0x1357, 'DE': 0x247A,
                             'BC': 0x36C9, 'AF': 0x5A5D, 'IX': 0x2468, 'IY': 0x5C3A,
                             '^HL': 0x369C, '^DE': 0x47AD, '^BC': 0x58BE, '^AF': 0x69CF}, None, False)
    assert memory[0xE025:0xE02D] == bytes.fromhex('3ac1df90ed443c08')
    assert memory[0xE299:0xE2AB] == bytes.fromhex('ed4bafdf3abfdf80ed44d94f3ab3df5fd9c9')
    expected_memory = memory.copy()
    for half in range(256):
        for offset in range(256):
            vertical, start = (half + 19 * offset) & 255, (31 * half + offset) & 255
            for address, value in ((0xDFAF, vertical), (0xDFB0, offset), (0xDFB3, start), (0xDFC1, half), (0xDFBF, half)):
                memory[address] = expected_memory[address] = value
            result = (half - offset) & 255
            flags = (result & 0xA8) | 2 | int(half < offset)
            flags |= 0x40 if result == 0 else 0
            flags |= 0x10 if (half & 15) < (offset & 15) else 0
            flags |= 4 if (half ^ offset) & (half ^ result) & 0x80 else 0
            initial[R] = offset
            expected = initial.copy()
            expected[A], expected[F], expected[B], expected[C] = start, flags, offset, vertical
            expected[19], expected[21] = result, start
            expected[PC], expected[SP], expected[T] = 0x3FFF, 0x8000, 76
            expected[R] = (offset & 128) | ((offset + 10) & 127)
            sim.registers[:] = initial
            for _ in range(9):
                sim.run()
            assert sim.registers == expected, (half, offset, sim.registers, expected)
            assert memory == expected_memory
            # Контроль альтернативного C и флагов непосредственно вызываемой процедуры.
            sim.registers[:] = initial
            sim.run(start=0xE299, stop=0x3FFF)
            r = sim.registers
            assert r[19] == (-half-offset)&255 and r[21] == start and r[A] == start
            assert r[SP] == 0x8000 and memory == expected_memory
            assert (result-r[19])&255 == (2*half)&255
            assert (result==r[19]) == (half in (0,128))
            same += result==r[19]
            same_flags += result==r[19] and r[F]==flags
            same_after_setup += result==r[19] and half<128
            # Путь от #E025 вычисляет производный предел в A', без вызова #E289.
            sim.registers[:] = initial
            sim.registers[B] = offset
            sim.run(start=0xE025, stop=0xE02D)
            assert sim.registers[16] == (1-result)&255
            assert memory == expected_memory
    assert same==512 and same_after_setup==256
    bindings.update(equal_counter=same,equal_counter_and_flags=same_flags,
                    equal_counter_after_setup=same_after_setup,inline_threshold_cases=65536)
    proof = dict(passed=True, total_cases=65536, entry_analysis=bindings, exact_flags_r_sp_and_memory=True,
                 instructions_executed=9, t_states=76, normal_game_caller_proved=False,
                 irq_executed=False, native_execution=False, assembly_executed=False)
    path = ROOT / 'Tools/Disasm/Reports/ArcHalfLimitInputsVerification.json'
    path.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(proof, indent=2))


if __name__ == '__main__':
    main()
