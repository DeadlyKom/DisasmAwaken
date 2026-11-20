"""Физические каталожные записи секторного хвоста BAR, метки являются смещениями файла.

Документация: ../../../Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar
"""
import re


START,END=0xC04,0xD00
PATH='Source/Resources/39_BAR/CatalogueTail.asm'
BINARY_PATH='Source/Resources/39_BAR/SectorTail.bin'
MODULE='BARCatalogueFragment'
LABELS=('PartialRecord','FileSts51a','FileBgeSys','FileSpr2Scr','FileConcat','FileBst','FileScr2Spr',
        'FileNamesS','FileBarnameS','FileTimeS','FileMBlock','FileBarnameC','FileBJump','FileBSit','FileBJumps','FileTimeC')
TAIL_FIELDS=(('Extension',1),('Parameter',2),('Length',2),('SectorCount',1),('FirstSector',1),('FirstTrack',1))


def validate_layout(symbols):
    """Сопоставление схемы сериализации с реальными STRUCT и размерами их полей."""
    for structure,name_field,name_size in (('FTRDOSENTRY','NAME',8),('FTRDOSPARTIALENTRY','NAMESUFFIX',4)):
        assert symbols[structure+'.'+name_field]==0
        offset=name_size
        for field,width in TAIL_FIELDS:
            assert symbols[structure+'.'+field.upper()]==offset
            offset+=width
        assert symbols[structure]==offset


def parse(text):
    """Восстановление байтов и файловых смещений экземпляров и их физических полей."""
    code='\n'.join(line.partition(';')[0] for line in text.splitlines())
    assert re.search(r'^\s*module\s+'+MODULE+r'\s*$',code,re.M)
    pattern=re.compile(r'(\w+):\s+(FTrDos(?:Partial)?Entry)\s*\{\s*\{\s*"([^"]*)"\s*\}\s*,(.*?)\}',re.S)
    records=pattern.findall(code)
    assert len(records)==len(LABELS)
    # Проверка всего оставшегося текста, дополнительные DB/INCBIN не должны скрыться между записями.
    remainder=[line.strip() for line in pattern.sub('',code).splitlines() if line.strip()]
    assert remainder==['module '+MODULE,'assert $ == #0C04','assert $ == #0D00','endmodule']
    result=bytearray();symbols={};cursor=START
    for index,((label,structure,name,arguments),expected_label) in enumerate(zip(records,LABELS)):
        assert label==expected_label
        assert structure==('FTrDosPartialEntry' if index==0 else 'FTrDosEntry')
        assert len(name)==(4 if index==0 else 8) and all(32<=ord(c)<127 for c in name)
        values=[value.strip() for value in arguments.split(',')]
        assert len(values)==len(TAIL_FIELDS)
        prefix=MODULE+'.'+label
        symbols[prefix]=cursor
        symbols[prefix+('.NameSuffix' if index==0 else '.Name')]=cursor
        result.extend(name.encode('ascii'));cursor+=len(name)
        for (field,width),value in zip(TAIL_FIELDS,values):
            assert re.fullmatch(r'#[0-9A-F]{'+str(width*2)+'}',value)
            symbols[prefix+'.'+field]=cursor
            result.extend(int(value[1:],16).to_bytes(width,'little'));cursor+=width
    assert cursor==END and len(result)==END-START
    return bytes(result),symbols


def render(data,*,candidate=False):
    """Построение отдельного текста из исходных 252 байтов, без записи поверх файлов."""
    assert len(data)==END-START
    lines=[]
    if candidate:lines.append('                ; Кандидат, не подключён к обычной сборке.')
    document=('../../../../' if candidate else '../../../')+'Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar'
    lines+=['                ; Документация [каталог в хвосте BAR]('+document+')',
            '                module '+MODULE,'                assert $ == #0C04']
    offset=0
    for index,label in enumerate(LABELS):
        name_size=4 if index==0 else 8
        name=data[offset:offset+name_size].decode('ascii');offset+=name_size
        assert '"' not in name
        structure='FTrDosPartialEntry' if index==0 else 'FTrDosEntry'
        lines.append((label+':').ljust(16)+structure+' {')
        name_field='NameSuffix' if index==0 else 'Name'
        lines.append(('                { "'+name+'" },').ljust(80)+'; '+name_field+', исходные пробелы сохранены')
        for i,(field,width) in enumerate(TAIL_FIELDS):
            value=int.from_bytes(data[offset:offset+width],'little');offset+=width
            expression='                #'+format(value,'04X' if width==2 else '02X')+(',' if i<5 else '')
            lines.append(expression.ljust(80)+'; '+field+', исходное значение')
        lines.append('                }')
    assert offset==len(data)
    lines+=['                assert $ == #0D00','                endmodule','']
    text='\n'.join(lines)
    actual,symbols=parse(text)
    assert actual==data
    return text,symbols
