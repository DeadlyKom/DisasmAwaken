"""Именованные обращения к SETUP в авторских исходниках.

Документация: ../../../Docs/ActionObjectRecords.md#полный-поиск-имени-setup-в-авторских-текстах
"""

from hashlib import sha256
import json
import re

from ArchivedSourceInventory import ARCHIVE, ARCHIVE_SHA256, load_sources
from CheckIntro import ROOT
from InspectUnresolvedAuthorSymbols import inspect as inspect_storm


def inspect():
    sources, _, _ = load_sources(ARCHIVE)
    assert len(sources) == 129
    assert sha256(ARCHIVE.read_bytes()).hexdigest() == ARCHIVE_SHA256
    name = re.compile(rb'(?<![A-Z0-9_])SETUP(?![A-Z0-9_])', re.I)
    indexed_bit = re.compile(rb'^\x06[\x80-\x8f]\x05([?@A])\x06\x82([0-7]),\x03[\x83\x84]\+SETUP\)$')
    operations = {b'?': 'BIT', b'@': 'RES', b'A': 'SET'}
    hits = []
    for source in sources:
        for number, line in enumerate(source['content'].split(b'\r'), 1):
            code, _, comment = line.partition(b';')
            if not name.search(line):
                continue
            match = indexed_bit.fullmatch(code)
            hits.append(dict(member=source['member'], slot=source['slot'], file=source['name'],
                             line=number, raw_line_hex=line.hex(),
                             comment_only=bool(name.search(comment) and not name.search(code)),
                             indexed_operation=operations[match[1]] if match else None,
                             indexed_bit=int(match[2]) if match else None))

    assert len(hits) == 33 and sum(row['comment_only'] for row in hits) == 1
    assert [(row['line'], row['indexed_operation'], row['indexed_bit'])
            for row in hits if row['indexed_operation']] == [
                (474, 'BIT', 2), (483, 'SET', 2), (702, 'BIT', 4),
                (153, 'BIT', 4), (179, 'RES', 2), (356, 'BIT', 2),
                (460, 'BIT', 3), (538, 'BIT', 2),
            ]
    storm = inspect_storm({'SETUP'})
    assert storm['source_entries'] == 31
    assert [(row['slot'], row['line'], row['kind']) for row in storm['mentions']] == [
        (26, 222, 'operand_symbol'), (26, 229, 'operand_symbol'), (26, 343, 'operand_symbol'),
        (49, 72, 'definition'), (64, 1654, 'operand_symbol'), (64, 1661, 'operand_symbol'),
        (67, 759, 'operand_symbol'),
    ]
    return dict(passed=True, archive_sha256=ARCHIVE_SHA256,
                text_sources_checked=len(sources), text_mentions=hits,
                named_indexed_bit_operations=8, named_indexed_bits=[2, 3, 4],
                structured_storm_inspection=storm,
                numeric_offsets_and_indirect_references_covered=False,
                independent_high_bit_roles_established=False)


if __name__ == '__main__':
    result = inspect()
    path = ROOT / 'Tools/Disasm/Reports/ArchivedReuseSetupInspection.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print('SETUP: 33 упоминания в текстах, 7 в STORM, отдельные индексные операции по битам 2, 3 и 4')
