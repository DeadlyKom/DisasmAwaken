"""Сохранённые неиспользуемые промежутки BANK, отдельно от читаемых хвостов LDIR.

Документация: ../../../Docs/BankStripArchiveConsumer.md#неиспользуемое-содержимое-промежутков-bank
"""
from hashlib import sha256

from CheckIntro import ROOT


FORMAT = 'BANK_UNUSED_GAP'
RANGES = {
    33: (0x1DF7,0x1E40),
    34: (0x1E76,0x23DA),
    35: (0x1EDA,0x242E),
    36: (0x1BD5,0x221E),
    37: (0x1FA2,0x221E),
    38: (0x2006,0x221E),
}


def path_for(slot):
    return f'Source/Resources/{slot}_BANK{slot-33}/UnusedGap.bin'


def verify_published(sources,source_map):
    """Проверка классифицированных физических экземпляров, без вывода о произвольных читателях."""
    rows = [row for row in source_map if row.get('format')==FORMAT]
    if not rows:
        return 0
    assert len(rows)==6 and {row['slot'] for row in rows}==set(RANGES)
    total = 0
    for row in rows:
        begin,end = RANGES[row['slot']]
        assert (row['offset'],row['length'],row['kind'],row['path'])==(
            begin,end-begin,'binary_resource',path_for(row['slot']))
        assert row['usage_status']=='unused_in_current_version'
        raw = (ROOT/row['path']).read_bytes()
        assert raw==sources[row['slot']][begin:end]==bytes(end-begin)
        assert sha256(raw).hexdigest()==row['sha256']
        total += len(raw)
    assert total==5598
    return total
