"""Цены исходного рыночного суффикса после достигнутой продажи.

Документация: ../../../Docs/StationTransportTradeTables.md#доступность-покупки-в-достигнутом-списке
"""
from hashlib import sha256
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[3]


def inspect():
    reports = ROOT/'Tools/Disasm/Reports'
    parent_bytes = (reports/'ShipRepurchaseMouseOriginVerification.json').read_bytes()
    parent = json.loads(parent_bytes)
    assert parent['passed']
    assert parent['producer_sha256']==sha256((Path(__file__).parent/'CheckShipRepurchaseMouseOrigin.py').read_bytes()).hexdigest()
    disk = (ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest()==manifest['sha256']==parent['original_disk_sha256']
    entries = {e['slot']:e for e in manifest['entries']}
    state = parent['state']
    table = disk[entries[4]['offset']+0x3802:entries[4]['offset']+0x3839]
    assert table.hex()==state['table_before']==state['table_after']
    source = ROOT/'Source/D3D/Data/PreviewPrices.asm'
    rows = []
    for label,body in re.findall(r'^(\w+):\s+DB ([^\r\n]+)',source.read_text(encoding='utf-8'),re.M):
        if label=='Fervest':
            break
        rows.append((label,bytes(int(x.strip()[1:],16) for x in body.split(','))))
    assert len(rows)==7
    raw = b''.join(value for _,value in rows)
    offset = entries[6]['offset']+0x0E40
    assert disk[offset:offset+len(raw)]==raw
    assert all(value[0]==13 for _,value in rows[:6])
    assert rows[6][0]=='Karen' and rows[6][1][0]==10
    base,money = state['preview_base'],state['after_money']
    assert (base,state['hover_rows'],money)==(1,5,14000)
    candidates = []
    for index,(name,value) in enumerate(rows):
        text_price = int(value.split(bytes([2]),1)[1].rstrip(bytes([10])).decode('ascii'))
        trade_price = int.from_bytes(table[5*index+1:5*index+3],'little')
        candidates.append(dict(index=index,name=name,trade_price=trade_price,
            display_price=text_price,in_original_market_suffix=base<=index<6,
            affordable_at_observed_money=trade_price<=money))
    offered = [row for row in candidates if row['in_original_market_suffix']]
    assert len(offered)==state['hover_rows']
    assert min(row['trade_price'] for row in offered)==27000
    assert not any(row['affordable_at_observed_money'] for row in offered)
    assert candidates[6]['trade_price']==12000 and candidates[6]['display_price']==13000
    return dict(passed=True,producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        parent_report_sha256=sha256(parent_bytes).hexdigest(),
        original_disk_sha256=manifest['sha256'],
        price_source_sha256=sha256(source.read_bytes()).hexdigest(),
        original_text_and_trade_table_bytes_checked=True,
        observed_money=money,observed_base=base,candidates=candidates,
        minimum_offered_price=27000,affordable_offered_models=0,
        scope='original_market_suffix_with_observed_base_and_unchanged_money',
        all_UI_paths_or_future_income_excluded=False,
        CPU_execution=False,assembly_executed=False,native_execution=False)


if __name__=='__main__':
    result = inspect()
    (ROOT/'Tools/Disasm/Reports/ReachedShipMarketAffordabilityInspection.json').write_text(
        json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
