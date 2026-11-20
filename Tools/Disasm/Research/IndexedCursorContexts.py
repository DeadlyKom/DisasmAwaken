"""Проверенные контексты числового нулевого смещения, замечания исходного аудита сохраняются.

Документация: ../../../Docs/ConformancePlan.md#числовые-обращения-через-индексные-регистры
"""
from hashlib import sha256
import json
from pathlib import Path
from SourcePresentation import operation

ROOT=Path(__file__).resolve().parents[3]
# Хеш учитывает код и директивы без пробелов и комментариев, изменение алгоритма требует нового разбора.
CONTEXTS={
    'Source/Action/UnpackResource.asm':('6352facd4380bf4ec86e8860b860eb78817a21ecd1214dac4ce93daa09b8e611',5,'текущий байт общего упакованного потока'),
    'Source/Action/ReadWordFromIX.asm':('a19b0b8992f5d6efeeec5d022861decddbc7be54ef8a8e99c81a778dadd2db5f',2,'два последовательных байта слова с продвижением IX'),
    'Source/ActionBoot/BuildExponentialTable.asm':('927252e1cd613ed9d8941ca39324e530288ede0635c85f035c02acc9e2fa1979',1,'текущий выходной байт ActionExponentialTable.Values'),
    'Source/Controls/DrawSmallBody.asm':('c47675d14c64e0f5548bb5c8fd7434797d4a23fd28bd501e60ef5751c8527d6e',1,'текущая строковая маска ControlsSmallMaskRows'),
    'Source/Controls/BuildParameterTables.asm':('27372bf1db9609cb1d77445c3621ead83f81dee4612f1945fb0d26d2e8cabd82',1,'текущий выходной байт Parameters'),
    'Source/Intro/BuildTextureLookup.asm':('0b8a20c5c584dcd14ddd6333827f7ce080a0ff552e8781a6c366a9b0558346aa',1,'текущая координата с курсором на 64 байта впереди BC'),
    'Source/Intro/InitializeColumnEffect.asm':('2fa71e5c8ee73026822fb77da40774b675fb2147c9da3b704f5a2fa4f5806df2',1,'текущий элемент создаваемой страницы столбцов'),
    'Source/IntroUnpack/ScanAttributeCountTail.asm':('2f5cefddf5ff1cbe8b147224892da4d21436df844fa9958b0cd0c73cf77e5418',1,'первый счётчик по входному HL условного хвоста'),
    'Source/Station/UnpackResource.asm':('e629fecc94cf60c5e86429671a1475b4ce9ee9b47c0b18217249ffa22f9e4cb2',5,'текущий байт общего упакованного потока'),
    'Source/Station/RefillPackedBits.asm':('e11bdfdc169c4e888805e0aa3de99950850c1f33723e924625afb572d5a75ff1',2,'два последовательных байта слова с продвижением IX'),
}


def reviewed(path,register,displacement,digest):
    return path in CONTEXTS and register=='IX' and displacement==0 and digest==CONTEXTS[path][0]


def audit(indices,functions,flow):
    reports=ROOT/'Tools/Disasm/Reports'
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries={row['slot']:row for row in manifest['entries']}
    owners={row['path']:row for row in functions};rows=[];errors=[]
    for path in sorted({item['path'] for item in indices}):
        group=sorted((item for item in indices if item['path']==path),key=lambda item:item['line'])
        ops=[''.join(operation(line).split()) for line in (ROOT/path).read_text('utf-8').splitlines() if operation(line)]
        digest=sha256('\n'.join(ops).encode()).hexdigest()
        owner=owners[path];wanted={''.join(item['operation'].split()) for item in group}
        original=[item for region in flow if region['name']==owner['region'] for item in region['instructions']
                  if item['slot']==owner['slot'] and owner['offset']<=item['offset']<owner['end_offset']
                  and ''.join(item['operation'].split()) in wanted]
        if [''.join(item['operation'].split()) for item in group]!=[''.join(item['operation'].split()) for item in original]:
            errors.append(dict(path=path,kind='source_to_original_index_access_mapping_changed'));continue
        if path not in CONTEXTS or len(group)!=CONTEXTS[path][1]:
            errors.append(dict(path=path,kind='unreviewed_index_access_count'))
        for source,instruction in zip(group,original):
            raw=bytes.fromhex(instruction['hex']);start=entries[instruction['slot']]['offset']+instruction['offset']
            assert disk[start:start+len(raw)]==raw
            accepted=reviewed(path,source['register'],source['displacement'],digest)
            row=dict(source,region=owner['region'],address=instruction['address'],slot=instruction['slot'],
                offset=instruction['offset'],original_hex=instruction['hex'],source_operations_sha256=digest,
                status='reviewed_zero_cursor' if accepted else 'review_required',
                role=CONTEXTS[path][2] if path in CONTEXTS else 'не установлен')
            rows.append(row)
            if not accepted:errors.append(dict(path=path,line=source['line'],kind='cursor_context_changed'))
    # Контроль смещения и изменения окружающего кода, только входные значения классификатора.
    sample=next(iter(CONTEXTS));guard=CONTEXTS[sample][0]
    assert reviewed(sample,'IX',0,guard)
    assert not reviewed(sample,'IX',1,guard) and not reviewed(sample,'IX',0,'0'*64)
    return dict(passed=not errors,original_disk_sha256=manifest['sha256'],accesses=rows,
        physical_instructions_checked=len(rows),reviewed_accesses=sum(row['status']=='reviewed_zero_cursor' for row in rows),
        errors=errors,changed_displacement_rejected=True,changed_source_operations_rejected=True,
        raw_numeric_findings_retained=True,classification_basis='reviewed_source_algorithm_and_contract',
        complete_algorithm_or_model_not_proved_by_this_classification=True,assembly_executed=False,native_execution=False)
