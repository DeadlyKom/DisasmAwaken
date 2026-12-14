"""Проверка каждого бита графического ресурса scene1po, без предположения о его игровом загрузчике."""
import hashlib,json,os,tempfile,sys
from pathlib import Path
from PIL import Image,ImageDraw
from CheckIntro import ROOT
import Scene1PixelPairs as facts


def main():
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry=next(e for e in manifest['entries'] if e['slot']==facts.SLOT)
    data=(ROOT/(entry['path']+'.bin')).read_bytes()
    allocated=(ROOT/(entry['path']+'.sectors.bin')).read_bytes()
    original=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert entry['length']==len(data)==facts.LOGICAL_BYTES and len(allocated)==18688
    assert allocated==original[entry['offset']:entry['offset']+len(allocated)] and allocated[:len(data)]==data
    planes=facts.unpack(data)
    assert facts.pack(planes)==data
    # Независимая адресация каждого пиксельного бита, а не только обратное применение того же прохода.
    for plane in range(2):
        for pixel,value in enumerate(planes[plane]):
            y,x=divmod(pixel,facts.WIDTH)
            offset=92*y+2*(x//8)+plane
            assert value==int(bool(data[offset]&(128>>(x&7))))
    assert planes[0][:8]==bytes((1,0,0,1,0,0,0,0)) and planes[1][:8]==bytes(8)
    # Сохранение отдельного исследовательского вида, палитра и смешивание не выдаются за игровой вывод.
    preview=Image.new('RGB',(facts.WIDTH,3*(facts.HEIGHT+18)),'white');draw=ImageDraw.Draw(preview)
    for plane in range(2):
        image=Image.frombytes('L',(facts.WIDTH,facts.HEIGHT),bytes(255*(1-bit) for bit in planes[plane]))
        y=plane*(facts.HEIGHT+18);draw.text((0,y),'Plane '+str(plane)+' - display convention 0=white 1=black',fill='black')
        preview.paste(image,(0,y+18))
    y=2*(facts.HEIGHT+18);draw.text((0,y),'Equal-weight average - research preview only',fill='black')
    values=bytes((255,128,0)[a+b] for a,b in zip(*planes))
    preview.paste(Image.frombytes('L',(facts.WIDTH,facts.HEIGHT),values),(0,y+18))
    path=ROOT/'Tools/Disasm/Research/Evidence/Scene1PixelPlanes.png'
    if path.exists():assert Image.open(path).convert('RGB').tobytes()==preview.tobytes()
    else:path.parent.mkdir(parents=True,exist_ok=True);preview.save(path)
    published=(ROOT/facts.PATH).is_file()
    if published:
        assert (ROOT/facts.PATH).read_bytes()==data and (ROOT/facts.TAIL_PATH).read_bytes()==allocated[len(data):]
    result=dict(passed=True,logical_bytes=len(data),allocated_bytes=len(allocated),sector_tail_bytes=len(allocated)-len(data),
        interpreted_width=facts.WIDTH,interpreted_height=facts.HEIGHT,byte_columns=facts.ROW_BYTES,
        interpreted_planes=2,pixel_bits_independently_checked=2*facts.WIDTH*facts.HEIGHT,
        all_bytes_roundtrip=True,sha256=hashlib.sha256(data).hexdigest(),published_source_checked=published,
        geometry_inferred_from_coherent_raster_and_byte_periodicity=True,geometry_from_runtime_metadata=False,
        runtime_loader_proved=False,runtime_palette_proved=False,runtime_plane_combination_proved=False,
        mask_pixel_format_asserted=False,assembly_executed=False,native_execution=False)
    target=ROOT/'Tools/Disasm/Reports/Scene1PixelPairsVerification.json'
    with tempfile.NamedTemporaryFile(dir=target.parent,prefix='scene-pixels-',suffix='.tmp',delete=False) as output:
        temporary=output.name;output.write((json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode('utf-8'))
    os.replace(temporary,target);print(json.dumps(result,indent=2))


def inspect_engine_layout():
    """Связь полезной ширины ENGINE, шага файла и исследовательских плоскостей."""
    import struct
    from CheckArchiveEngineSource import DISK_OFFSET, PHYSICAL_SIZE, ORIGIN, compare_source
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    entry=next(row for row in manifest['entries'] if row['slot']==facts.SLOT)
    data=disk[entry['offset']:entry['offset']+entry['length']]
    assert data==(ROOT/facts.PATH).read_bytes()
    engine=disk[DISK_OFFSET:DISK_OFFSET+PHYSICAL_SIZE]
    assert compare_source(engine)==(1325,653)
    fields=struct.unpack_from('<5H2BHBH',engine,0x4A4B-ORIGIN)
    pitch,width,max_x,height,max_y=fields[:5]
    assert (pitch,width,max_x,height,max_y)==(92,90,58,203,11)
    assert len(data)==pitch*height and max_x+32==width and max_y+192==height
    assert pitch==2*facts.ROW_BYTES and facts.WIDTH==368 and height==facts.HEIGHT
    trailing = b''.join(data[y * pitch + width:(y + 1) * pitch] for y in range(height))
    assert trailing == bytes((pitch - width) * height)
    prior_bytes=(ROOT/'Tools/Disasm/Reports/Scene1ArchiveConsumerVerification.json').read_bytes()
    prior=json.loads(prior_bytes)
    assert prior['passed'] and prior['original_sha256']==manifest['sha256']
    backgrounds=[profile['full_background'] for profile in prior['profiles'] if profile['full_background']]
    assert len(backgrounds)==1
    consumer=backgrounds[0]
    assert consumer['profiles']==708 and consumer['written_bitmap_bytes_per_profile']==5844
    # Объединение адресов всех окон учитывает десять строк с узким центральным проходом.
    selected=set()
    for view_y in range(max_y+1):
        for view_x in range(max_x+1):
            for screen_y in range(192):
                source_y=view_y+191-screen_y
                columns=range(15,17) if 15<=screen_y<=24 else range(32)
                selected.update(pitch*source_y+view_x+column for column in columns)
    assert selected=={pitch*y+column for y in range(height) for column in range(width)}
    assert len(selected)==consumer['distinct_source_bytes']==18270
    assert consumer['source_row_visible_bytes']==width and consumer['source_row_trailing_bytes_not_read']==pitch-width
    planes=facts.unpack(data)
    # Проверка всех используемых битов через независимое разложение на две плоскости.
    for offset in selected:
        y,column=divmod(offset,pitch)
        plane=column&1
        for bit in range(8):
            plane_x=8*(column//2)+bit
            assert planes[plane][y*facts.WIDTH+plane_x]==int(bool(data[offset]&(128>>bit)))
    report=dict(passed=True,original_disk_sha256=manifest['sha256'],
        source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        plane_decoder_sha256=hashlib.sha256(Path(facts.__file__).read_bytes()).hexdigest(),
        reused_consumer_report='Tools/Disasm/Reports/Scene1ArchiveConsumerVerification.json',
        reused_consumer_report_sha256=hashlib.sha256(prior_bytes).hexdigest(),
        original_ENGINE_source_comparison=[1325,653],scene_record_address=0x4A4B,
        pitch_bytes=pitch,useful_width_bytes=width,source_rows=height,
        linear_useful_width_bits=8*width,linear_pitch_bits=8*pitch,
        study_plane_width=facts.WIDTH,study_plane_consumed_width=4*width,
        camera_windows=(max_x+1)*(max_y+1),distinct_source_bytes=len(selected),
        selected_pixel_bits_checked=8*len(selected),row_trailing_bytes=pitch-width,
        all_original_row_trailing_bytes_zero=True,
        trailing_bytes_not_read_by_ShowViewport=(pitch-width)*height,
        screen_bit_formula='offset=92*(ViewY+191-y)+ViewX+(x//8), mask=0x80>>(x&7)',
        plane_formula='p=(ViewX+(x//8))&1, plane_x=8*((ViewX+(x//8))//2)+(x&7)',
        middle_screen_rows=[15,24],middle_screen_byte_columns=[15,16],
        trailing_bytes_globally_unused_proved=False,SourceRows_all_consumers_proved=False,
        CPU_consumer_reexecuted=False,runtime_palette_or_temporal_combination_proved=False,
        assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/Scene1EngineBitLayoutInspection.json').write_text(
        json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(passed=True,pitch=pitch,width=width,height=height,
        camera_windows=708,pixel_bits=8*len(selected))))
    return report


if __name__=='__main__':
    if sys.argv[1:]==['--engine-layout']:inspect_engine_layout()
    else:main()
