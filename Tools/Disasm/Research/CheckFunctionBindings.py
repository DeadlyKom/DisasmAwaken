"""Проверка адресов и собственных обращений фрагментов без изменения документации.

Документация: ../../../Docs/Validation.md
"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def check_functions():
    base = ROOT / 'Tools/Disasm'
    def report(name):
        return json.loads((base / 'Reports' / (name+'.json')).read_bytes())

    manifest = json.loads((base/'Disk/Manifest.json').read_bytes())
    disk = (base/'Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    slots = {r['slot']:r for r in manifest['entries']}
    functions = report('Functions')
    owners = {f['path']:f for f in functions}
    assert len(owners)==len(functions)
    regions = Counter(f['region'] for f in functions)
    described = Counter(f['region'] for f in functions if f['semantic_status']=='described')
    index = (ROOT/'Docs/Functions.md').read_text('utf-8')
    paths = re.findall(r'\]\(\.\./(Source/[^)]+\.asm)\)',index)
    assert Counter(paths)==Counter(owners.keys()),'Пропуск или повтор в Docs/Functions.md'
    for region in regions:
        entry = f'| {region} | {regions[region]} | {described[region]} | [Факты](FunctionDetails/{region}.md) |'
        assert index.count(entry)==1, entry
    for line in index.splitlines():
        if '](../Source/' not in line:
            continue
        match = re.search(r'\[([^\]]+)\]\(\.\./(Source/[^)]+\.asm)\)',line)
        f = owners[match[2]]
        assert match[1] in (f['name'], f['region']+'.'+f['name']),line
        if line.startswith('|'):
            assert line.startswith('| #{address:04X}'.format(**f)),line
    # Адрес процессора и смещение в файле проверяются раздельно, в том числе для перенесённых блоков ACTION.
    flow = report('ControlFlow')
    positions = {}
    for area in flow:
        for row in area['instructions']:
            key=(area['name'],row['slot'],row['offset'])
            op=bytes.fromhex(row['hex'])
            start=slots[row['slot']]['offset']+row['offset']
            assert key not in positions and op and disk[start:start+len(op)]==op, key
            positions[key]=row
    from ActionPlacement import check as check_placement
    start = slots[17]['offset']
    assert check_placement(ROOT, disk[start:start+slots[17]['length']], functions)==379
    totals=Counter()
    facts={}
    for path,f in owners.items():
        pc,offset=f['address'],f['offset']
        calls,reads,writes,ports,jumps=set(),set(),set(),set(),set()
        read_r=False
        while offset<f['end_offset']:
            row=positions.pop((f['region'],f['slot'],offset))
            raw=bytes.fromhex(row['hex'])
            assert row['address']==pc,(path,pc)
            pc+=len(raw)
            offset+=len(raw)
            op=row['operation']
            # CALL безусловный и восемь условий. Цель берётся из самих байтов Z80.
            if raw[0]==0xCD or raw[0]&0xC7==0xC4:
                assert len(raw)==3 and op.startswith('CALL '), (path,op)
                calls.add(int.from_bytes(raw[1:],'little'))
            # Абсолютные LD с одним адресом памяти, включая пары и индексные регистры.
            if len(raw)==3 and raw[0] in (0x22,0x2A,0x32,0x3A):
                (reads if raw[0]&8 else writes).add(int.from_bytes(raw[1:],'little'))
            if len(raw)==4 and ((raw[0]==0xED and raw[1]&0xC7==0x43) or
                                (raw[0] in (0xDD,0xFD) and raw[1] in (0x22,0x2A))):
                (reads if raw[1]&8 else writes).add(int.from_bytes(raw[2:],'little'))
            if raw==b'\xED\x5F':
                read_r=True
            if op.startswith(('IN ','OUT ')):
                ports.add(op)
            if op in ('JP (HL)','JP (IX)','JP (IY)'):
                jumps.add(op)
            totals['instructions']+=1
        assert offset==f['end_offset'],path
        facts[path]=(calls,reads,writes,ports,jumps,read_r)
    assert not positions
    # Описания вручную дополнены после разделения процедур. Проверяются только заявленные строки.
    linked=set()
    for p in sorted((ROOT/'Docs/FunctionDetails').glob('*.md')):
        current=None
        for line in p.read_text('utf-8').splitlines():
            if line.startswith('## '):
                current=None
            link=re.search(r'\]\(\.\./\.\./(Source/[^)]+\.asm)\)',line)
            if link and link[1] in owners:
                current=link[1]
                f=owners[current]
                assert f['region']==p.stem,current
                linked.add(current)
            if line.startswith('Вход `#'):
                assert current
                match=re.fullmatch(r'Вход `#([0-9A-F]+)`, запись (\d+)(?:, смещени[ея] `#([0-9A-F]+)(?:\.\.#([0-9A-F]+))?`)?\.',line)
                assert match and (int(match[1],16),int(match[2]))==(f['address'],f['slot']), (current,line)
                if match[3]:
                    assert (int(match[3],16),int(match[4] or match[3],16)+1)==(f['offset'],f['end_offset']),(current,line)
                    totals['file_spans']+=1
                totals['entry_lines']+=1
            for i,title in enumerate(('Прямые вызовы','Непосредственные чтения','Непосредственные записи','Ввод и вывод','Косвенное завершение')):
                prefix='- '+title+': '
                if not line.startswith(prefix):
                    continue
                assert current
                expected=facts[current][i]
                if i<3:
                    values=', '.join('`#%04X`'%value for value in sorted(expected)) or 'нет непосредственных обращений'
                    if line==prefix+'R.' and i==1:
                        assert not expected and facts[current][5]
                        values='R'
                else:
                    values=', '.join('`'+op+'`' for op in sorted(expected)) or ('нет' if i==3 else 'нет в этом фрагменте')
                assert line==prefix+values+'.',(current,line,values)
                totals['fact_lines']+=1
    assert linked==set(owners),set(owners)-linked
    return dict(regions=len(regions),functions=len(owners),**totals)


if __name__=='__main__':
    print(check_functions())
