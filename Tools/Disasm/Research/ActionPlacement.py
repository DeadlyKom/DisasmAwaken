"""Размещение функций ACTION по данным трёх пересылок Z80.

Документация ../../../Docs/Validation.md#размещение-процедур-action
"""
from collections import Counter
import re


def location(f):
    # выбор интервала выполняется по месту в файле и стадии, два разных входа по #4200
    assert f['slot']==17 and f['region'] in ('Action','ActionBoot')
    off, end = f['offset'], f['end_offset']
    if f['region']=='ActionBoot':
        if off<0x43:
            assert end<=0x43
            return 0x6000+off,5,'начальная загрузка в банке 5'
        assert end<=0x23D
        return 0x4200+off-0x43,5,'перенесённый загрузчик банка 5'
    if 0x1408<=off<0x146B:
        assert end<=0x146B
        return 0x4200+off-0x1408,5,'загрузчик гиперперехода в банке 5'
    if off<0x21CC:
        assert 0x23D<=off and end<=0x21CC
        return 0x6000+off-0x23D,5,'перенесённое ядро 6000..7F8E'
    if off<0x6000:
        assert end<=0x6000
        return 0x6000+off,2,'общий код фиксированного банка 2'
    assert end<=0xA000
    return 0x6000+off,0,'банковое окно ACTION банка 0'


def check(root, raw, functions):
    # HL=#6043 переносит #01FA байтов и указывает на #623D при входе по #4200
    assert raw[0x36:0x43]==bytes.fromhex('214360 110042 d5 01fa01 edb0 c9')
    assert raw[0x43:0x4F]==bytes.fromhex('3100c0 e5 110060 018f1f edb0')
    assert 0x43+0x1FA==0x23D and 0x23D+0x1F8F==0x21CC
    # перед повторной загрузкой #71CB уже указывает в сдвинутую часть ядра
    assert 0x71CB-0x6000+0x23D==0x1408
    assert raw[0x13FA:0x1408]==bytes.fromhex('21cb71 110042 016300 edb0 c30042')
    # проверка физических смещений, в одном DISP могут следовать несколько включённых процедур
    expected={f['path']:f for f in functions if f['slot']==17}
    checked=set()
    offset=pc=None
    banks=Counter()
    order=[]
    for line in (root/'Source/Files/17_ACTION.inc').read_text('utf-8').splitlines():
        op=line.partition(';')[0].strip()
        if m:=re.fullmatch(r'assert \$ == #([0-9a-fA-F]{4})',op):
            offset=int(m[1],16)
        elif op.startswith('disp '):
            pc=int(op.split('#')[1],16)
        elif op=='ent':
            offset=pc=None
        elif m:=re.fullmatch(r'include "\.\./(Action(?:Boot)?/[^/"]+\.asm)"',op):
            path='Source/'+m[1]
            f=expected[path]
            address,bank,where=location(f)
            assert path not in checked and offset==f['offset'] and pc==f['address']==address,(path,pc,offset)
            source=(root/path).read_text('utf-8')
            if 'перенесённое ядро 6000..7F8E' in source:
                assert bank==5 and 0x6000<=pc<0x7F8F
            if pc in (0xF075,0xADB7):
                assert 'исходная запись 17, '+where+', смещения' in source
            banks[bank]+=1
            if pc==0x4200:
                order.append(offset)
            checked.add(path)
            pc+=f['end_offset']-offset
            offset=f['end_offset']
    assert checked==set(expected) and order==[0x43,0x1408]
    assert banks=={5:119,2:24,0:236}
    return len(checked)
