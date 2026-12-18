"""Сверка всех байтов ACTION-случаев с картой и всех абстрактных путей, без геометрической подмены."""
import inspect,json,re
from hashlib import sha256
from ClassifyControlsTextDisplay import ROOT
from CheckActionParameterActivation import flat_action
from InspectZ80 import decoder
from InspectFlightIndexedAccesses import indexed_access
from CheckMapCharacterTextIdentity import constant_HL_candidates
from InspectActionRecordByte11Accesses import constant_pair_candidates
import CheckClipCasePaths as paths
import DescribeClipDecisions as decisions


def inspect_seen_flags_pointer_forms(flow):
    reports = ROOT/'Tools/Disasm/Reports'
    functions = json.loads((reports/'Functions.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']
    entries = {row['slot']:row for row in manifest['entries']}
    code = {}
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)] == raw
            code[group['name'],row['address']] = row

    targets = {0xCF07,0xC24F}
    exact_targets = targets|{address-1 for address in targets}
    hl = constant_HL_candidates(flow,functions,exact_targets)['candidates']
    for region,address in (('Action',0xCF07),('ThreeD',0xCF07),('D3D',0xC24F)):
        literal_sites = [row['address'] for (phase,_),row in code.items()
                         if phase==region and row['operation']==f'LD HL,#{address:04X}']
        assert len(literal_sites)==20
        assert [hit['instruction_prefix'][-1]['address'] for hit in hl
                if hit['region']==region and hit['value']==address]==literal_sites
    assert len(hl)==60
    assert all(not constant_pair_candidates(flow,functions,exact_targets,pair)['candidates'] for pair in ('DE','BC'))
    bases = {(address-displacement)&0xFFFF for address in targets for displacement in range(-128,128)}
    ix = constant_HL_candidates(flow,functions,bases,observed_pair='IX')['candidates']
    iy = constant_HL_candidates(flow,functions,bases,observed_pair='IY')['candidates']
    assert not ix and [(hit['region'],hit['value'],hit['instruction_prefix'][-1]['address']) for hit in iy]==[
        ('D3D',0xCEFA,0xD54E)]
    # От базы Flags до CF07 нужен сдвиг +13, но матрица читает только IY+0.
    functions_d3d = next(fn for fn in functions if fn['region']=='D3D' and fn['name']=='ComposePreviewMatrix')
    matrix = [row for (phase,_),row in code.items() if phase=='D3D' and row['slot']==functions_d3d['slot']
              and functions_d3d['offset']<=row['offset']<functions_d3d['end_offset'] and 'IY' in row['operation']]
    assert [row['operation'] for row in matrix]==['LD IY,#CEFA']+['BIT 0,(IY+#00)']*8
    assert all(indexed_access(bytes.fromhex(row['hex']))==('IY',0,2,'read') for row in matrix[1:])
    return dict(original_instructions_checked=sum(len(group['instructions']) for group in flow),
        direct_HL_prefixes=hl, signed_index_base_count=len(bases),
        matrix_base_candidate=iy[0], matrix_indexed_reads=[row['address'] for row in matrix[1:]],
        candidate_touches_working_clipping_bytes=False, computed_runtime_pointers_exhausted=False)


def translated(address):
    if 0xD4E5<=address<0xD9A9:return address-0x146B
    if 0xD9A9<=address<0xDA52:return address-0x146C
    if 0xDA52<=address<0xDAB0:return address-0x146E
    if 0xDAB0<=address<=0xDB59:return address-0x146F
    if address==0xDE39:return 0xCF07
    raise AssertionError(('неустановленное соответствие',hex(address)))


def adapted(function):
    namespace=dict(function.__globals__)
    for name in ('PRODUCT','APPEND','DIFFERENCE','CORNERS'):
        if name in namespace:namespace[name]={translated(a):v for a,v in namespace[name].items()}
    text=inspect.getsource(function)
    for old,new in ((0xDAB0,0xC641),(0xDABB,0xC64C),(0xDAC6,0xC657),(0xDAD1,0xC662),
        (0xDB2C,0xC6BD),(0xDB37,0xC6C8),(0xDB42,0xC6D3),(0xDB59,0xC6EA),(0xD4DD,0xC993),(0xDE39,0xCF07)):
        text=re.sub('0x'+format(old,'04X')+r'\b','0x'+format(new,'04X'),text)
    text=text.replace('#DE39','#CF07')
    exec(compile(text,'<verified_action_case_adapter>','exec'),namespace)
    return namespace[function.__name__]


def main():
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_text('utf-8'))
    original={i['address']:i for g in flow if g['name']=='Map' for i in g['instructions'] if i['slot']==7 and 0xD4E5<=i['address']<0xD8E2}
    flat=flat_action();rows=[dict(address=i.address,operation=i.operation,hex=i.bytes.hex()) for i in decoder(flat).disassemble(0xC07A,0xC477,'h')]
    ops={i['address']:i for i in rows};assert len(original)==len(ops)
    changed_words=0
    # Сверка каждой инструкции, допустимы только явно установленные абсолютные адреса.
    for address,item in original.items():
        wanted=bytearray.fromhex(item['hex']);operation=item['operation'];match=re.search(r'#([0-9A-F]{4})',operation)
        if match:
            target=translated(int(match[1],16))
            assert len(wanted)==3 and wanted[0] in (0xCD,0xC4,0xC3,0xFA,0xF2,0xC2,0x21)
            wanted[1:]=target.to_bytes(2,'little');operation=operation[:match.start(1)]+format(target,'04X')+operation[match.end(1):];changed_words+=1
        actual=ops[translated(address)]
        assert actual['hex']==wanted.hex() and actual['operation']==operation,(hex(address),item,actual)
    pairs=json.loads((ROOT/'Tools/Disasm/Reports/ActionClipDispatchTable.json').read_text('utf-8'))['rows']
    map_pairs=json.loads((ROOT/'Tools/Disasm/Reports/MapClipDispatch.json').read_text('utf-8'))['pairs']
    original_targets={(p['first'],p['second']):p['target'] for p in map_pairs}
    for p in pairs:assert p['target']==translated(original_targets[p['first_code']&15,p['second_code']&15])
    trace,expand=adapted(paths.paths),adapted(decisions.expand)
    roots=[]
    for target in sorted({p['target'] for p in pairs}):
        checked,ends=trace(target,ops);roots.append(dict(entry=target,abstract_states=checked,terminal_outcomes=sorted(ends)))
    cases=[dict(first=p['first_code']&15,second=p['second_code']&15,entry=p['target'],paths=expand(p['target'],ops)) for p in pairs]
    report=dict(passed=True,handler_bytes=1021,handler_instructions=len(rows),absolute_words_relocated=changed_words,
        physical_pairs=81,distinct_roots=len(roots),semantic_paths=sum(len(c['paths']) for c in cases),
        all_instruction_bytes_compared=True,initialized_products_proved=True,conditions_provenance_explained=True,
        special_exits_have_no_nested_case_calls=True,maximum_output_points_with_corner_block_1=2,
        seen_flag_pointer_forms=inspect_seen_flags_pointer_forms(flow),
        independent_geometry_proof=False,all_final_registers_proved=False,assembly_executed=False,native_execution=False,roots=roots)
    for name,value in (('ActionClipCasePathsVerification',report),('ActionClipDecisionPaths',dict(cases=cases,independent_geometry_proof=False))):
        (ROOT/('Tools/Disasm/Reports/'+name+'.json')).write_bytes((json.dumps(value,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    print(json.dumps({k:v for k,v in report.items() if k!='roots'},indent=2))


if __name__=='__main__':main()
