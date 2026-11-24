"""Явные адресные употребления полётных индексов корабля и скиммера.

Документация: ../../../Docs/ActionTransferredPlayerFields.md#явные-обращения-к-полётным-индексам
"""
from hashlib import sha256
import json
from pathlib import Path

from InspectRenderHeaderAbsoluteAccesses import absolute_operand

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    folder = ROOT/'Tools/Disasm/Reports'
    raw_flow = (folder/'ControlFlow.json').read_bytes()
    flow = json.loads(raw_flow)
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert sha256(disk).hexdigest() == manifest['sha256']
    entries = {row['slot']:row for row in manifest['entries']}
    targets = {0x9BCB,0x9BCC,0xDBCB,0xDBCC}
    pointer_targets = targets | {address-1 for address in targets}
    controls = ((bytes.fromhex('ED43CA9B'),('write',0x9BCA,2)),
                (bytes.fromhex('FD2ACB9B'),('read',0x9BCB,2)),
                (bytes.fromhex('DD21CCDB'),('immediate_word',0xDBCC,0)),
                (bytes.fromhex('3ACA9B'),('read',0x9BCA,1)),
                (bytes.fromhex('C3CB9B'),None),(bytes.fromhex('EDB0'),None))
    for raw,expected in controls:
        assert absolute_operand(raw)==expected
    sites,neighbours = [],[]
    checked = 0
    for group in flow:
        for row in group['instructions']:
            raw = bytes.fromhex(row['hex'])
            start = entries[row['slot']]['offset']+row['offset']
            assert disk[start:start+len(raw)] == raw
            checked += 1
            operand = absolute_operand(raw)
            if operand is None:
                continue
            mode,address,width = operand
            selected = ({address} & pointer_targets if mode=='immediate_word' else
                        {(address+k)&65535 for k in range(width)} & targets)
            site = dict(region=group['name'],PC=row['address'],operation=row['operation'],
                        mode=mode,address=address,width=width,hex=row['hex'])
            if selected:
                sites.append(dict(**site,touched_or_pointer_addresses=sorted(selected)))
            if address in (0x9BCA,0xDBCA) and width:
                neighbours.append(site)
    assert not sites
    assert [(row['region'],row['PC'],row['width']) for row in neighbours] == [
        ('Action',0x6B2A,1),('Action',0x715C,1),('Action',0x7170,1),('Controls',0xDDF5,1)]
    symbols = json.loads((folder/'Symbols.json').read_bytes())
    assert symbols['ActionPlayerIndices.Initial.ShipIndex']==0x9BCB
    assert symbols['ActionPlayerIndices.Initial.SkimmerIndex']==0x9BCC
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],control_flow_sha256=sha256(raw_flow).hexdigest(),
        decoder_sha256=sha256((ROOT/'Tools/Disasm/Research/InspectRenderHeaderAbsoluteAccesses.py').read_bytes()).hexdigest(),
        original_instruction_positions_checked=checked,decoder_controls=len(controls),
        canonical_addresses=[0x9BCB,0x9BCC],upper_bank2_numeric_aliases=[0xDBCB,0xDBCC],
        explicit_memory_or_immediate_word_uses=sites,adjacent_byte_reads=neighbours,
        two_byte_overlaps_included=True,ports_and_control_targets_not_memory_accesses=True,
        numeric_upper_alias_does_not_prove_runtime_page=True,
        indirect_block_stack_generated_and_bytewise_pointer_uses_exhausted=False,
        flight_indices_globally_unused_or_unmodified_proved=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__ == '__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/TransferredPlayerIndexAccessesInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(result['original_instruction_positions_checked'],'инструкций, прямых обращений к индексам нет')
