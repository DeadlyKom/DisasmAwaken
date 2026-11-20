"""Композиция явных решений отсечения и независимых растровых моделей полного DBE9."""
from PreviewFaceOrientationOracle import orientation
from PreviewPolygonOracle import raster as polygon,registers as polygon_registers
from PreviewEdgeRasterOracle import raster as edge,registers as edge_registers,arithmetic
from CheckPreviewClipCaseSemantics import expected
from CheckClipGeometry import classify
from PreviewFaceProductOracle import signed,product


def special_segment_de(entry,first,second,profile):
 """DE двух прямых специальных выходов, после последнего производителя разность и снятие кадра его сохраняют."""
 c0,r0=first;c1,r1=second
 if entry==0xE497:
  # CaseT_L вызывает Top, затем Left, сравнение Top-Left не меняет младшее слово Left в DE.
  return product((r0-r1)&65535,c0&65535,initial_bc=r1&65535)['de']
 if entry==0xE2C1:
  # CaseL_B вызывает Left, затем Bottom, сравнение Bottom-Left сохраняет младшее слово Bottom.
  return product((r0-profile[1])&65535,(c0-c1)&65535,initial_bc=profile[1])['de']
 return None


def skipped_registers(initial,stream,initial_flag,return_pc=0x3FFF):
 """Полный контекст пустого потока или только подавленных условных полилиний, без дочерних процедур."""
 position=0;count=None;records=0
 while stream[position]:
  header=stream[position]
  if header&0xC0!=0xC0 or initial_flag==0:return None
  count=header&15
  assert 2<=count<=15
  position+=count+1;records+=1
 result=list(initial);pointer=(initial[6]*256+initial[7]+position)&65535
 result[0:2]=[0,0x54];result[6:8]=[pointer>>8,pointer&255]
 if count is not None:result[2:4]=[0,count+1]
 result[12]=(initial[12]+2)&65535;result[24]=return_pc
 m1=3+17*records;result[15]=(initial[15]&128)|((initial[15]+m1)&127)
 return dict(registers=result,position=position,records=records,M1=m1,commands=3+16*records)


def undrawn_registers(initial,stream,vertices,initial_flag,return_pc=0x3FFF):
 """Композиция полного контекста только до ранних отказов, R проверяется отдельной трассой M1."""
 return _stream_registers(initial,stream,vertices,initial_flag,None,return_pc)


def direct_registers(initial,stream,vertices,initial_flag,source,return_pc=0x3FFF):
 """Ранние отказы, прямые заливки и сегменты без вызова геометрических отсекателей."""
 return _stream_registers(initial,stream,vertices,initial_flag,source,return_pc)


def polygon_clipped_registers(initial,stream,vertices,initial_flag,source,profile,decisions,return_pc=0x3FFF):
 """Прямые потребители и принятые отсечённые контуры, заливка заменяет рабочий контекст отсекателя."""
 return _stream_registers(initial,stream,vertices,initial_flag,source,return_pc,profile,decisions)


def clipped_registers(initial,stream,vertices,initial_flag,source,profile,decisions,return_pc=0x3FFF):
 """Композиция с отсечением линий, неизвестный AF' допустим только до доказанной перезаписи."""
 return _stream_registers(initial,stream,vertices,initial_flag,source,return_pc,profile,decisions,True)


def _stream_registers(initial,stream,vertices,initial_flag,source,return_pc,profile=None,decisions=None,clip_lines=False):
 result=list(initial);position=0;face_flag=initial_flag;reasons=[];calls=[]
 clip_seen=0xA7
 origin=initial[6]*256+initial[7];bitmap=bytes(source) if source is not None else None
 def pair(index,value):result[index],result[index+1]=value>>8,value&255
 def vertex_word(index):return vertices[index&255]+256*vertices[(index+1)&255]
 while stream[position]:
  header=stream[position];count=header&15;indices=stream[position+1:position+count+1]
  assert len(indices)==count
  if header&128:
   assert 2<=count<=15
   if header&64 and face_flag:reasons.append('gated_line');pair(2,count+1)
   else:
    if bitmap is None:return None
    mode={0:'and',16:'or',32:'xor',48:'xor'}[header&48];saved_c=result[3];line_clipped=False
    for number,(first_index,second_index) in enumerate(zip(indices,indices[1:])):
     first=(vertex_word(first_index+2),vertex_word(first_index));second=(vertex_word(second_index+2),vertex_word(second_index))
     c0,c1=vertices[(first_index+4)&255],vertices[(second_index+4)&255];combined=c0|c1
     pair(4,second[0]);pair(8,0xC600|second_index)
     if c0==0 or c1==0 or (combined^255)&0xF0:continue
     edge_hl=vertex_word(first_index+2)
     if combined&15:
      if not clip_lines:return None
      calls.append(('clip_line',second[0]));line_clipped=True
      a,b=(signed(first[1]),signed(first[0])),(signed(second[1]),signed(second[0]))
      if c0==0xF0:a,b=b,a
      decision=decisions[classify(a,profile),classify(b,profile)]
      contour,clip_seen,exit,path_index=expected(decision,a,b,clip_seen,1,profile)
      # Только пересечение заменяет AF', производители, разности, отметки, углы и выходы сохраняют его.
      if any(action[0]=='intersection' for action in decision['paths'][path_index]['actions']):
       result[16:18]=[None,None]
      if exit=='special':
       value=special_segment_de(decision['entry'],a,b,profile)
       if value is None:result[4:6]=[None,None]
       else:pair(4,value)
       continue
      pair(4,0xEB08)
      if len(contour)!=2:continue
      first,second=tuple((row,col) for col,row in contour);edge_hl=0xC803
     else:
      first=tuple(value&255 for value in first);second=tuple(value&255 for value in second)
     calls.append(('edge',edge_hl));bitmap=edge(bitmap,first,second,mode)
     if first==second:pair(4,second[0]*256+second[1])
     else:
      dy=abs(second[0]-first[0]);dx=abs(second[1]-first[1]);pair(4,max(dx,dy)*256+min(dx,dy))
      result[16:18]=edge_registers(first,second,mode,bitmap)['alt_af']
    pair(2,saved_c);reasons.append('clipped_polyline' if line_clipped else 'polyline')
  else:
   assert 3<=count<=15
   selected=indices[:3] if count<5 else indices[::2][:3]
   if result[17] is None:return None
   facing=orientation(vertices,selected,count,result[17]&1,result[8]*256+result[9])
   pointer=(origin+position)&65535;calls.append(('orientation',pointer))
   pair(4,facing['low']);pair(8,facing['ix']);result[16:18]=facing['alt_af']
   first=facing['first_product'];pair(18,first['bc']);pair(20,first['de']);pair(22,first['hl'])
   face_flag=0 if facing['af'][1]&128 else 1
   if face_flag:reasons.append('orientation')
   else:
    calls.append(('codes',pointer));combined=0;visited=0;zero=False
    for index in indices:
     visited+=1;code=vertices[(index+4)&255]
     if code==0:zero=True;break
     combined|=code
    pair(4,(pointer+1+visited)&65535);result[9]=count
    if zero:reasons.append('zero_code')
    elif (combined^255)&0xF0:reasons.append('common_side')
    else:
     if bitmap is None:return None
     mode=(header>>4)&7
     if mode>4:return None
     clipped=False
     if combined&15:
      if profile is None or decisions is None:return None
      contour=[];seen=0;special=False
      polygon_points=[(signed(vertex_word(i)),signed(vertex_word(i+2))) for i in indices]
      # Геометрия задаётся явными решениями исходных обработчиков, регистры CPU отсекателя не используются.
      for first,second in zip([polygon_points[-1],*polygon_points[:-1]],polygon_points):
       decision=decisions[classify(first,profile),classify(second,profile)]
       added,seen,exit,_=expected(decision,first,second,seen,0,profile);contour+=added
       if exit=='special':special=True;break
      if special or len(contour)<3:return None
      clip_seen=seen
      points=tuple((row,col) for col,row in contour)
      if min(row for row,col in points)==max(row for row,col in points):return None
      calls.append(('clip_polygon',(pointer+1)&65535));clipped=True
     else:points=tuple((vertices[(i+2)&255],vertices[i]) for i in indices)
     calls.append(('polygon',(pointer+count+1)&65535));bitmap=polygon(bitmap,points,mode)
     output=polygon_registers(points,mode);pair(2,output['bc']);pair(4,output['de'])
     if output['degenerate']:
      _,flags=arithmetic(count*2,1,True);result[16:18]=[count*2-1,flags&254]
     else:
      for key,index in (('ix',8),('iy',10),('alt_bc',18),('alt_de',20),('alt_hl',22)):pair(index,output[key])
      result[16:18]=output['alt_af']
     reasons.append('clipped_polygon' if clipped else 'polygon')
   if reasons[-1] not in ('polygon','clipped_polygon'):pair(2,count+1)
  position+=count+1
 result[0:2]=[0,0x54];pair(6,(origin+position)&65535)
 result[12]=(initial[12]+2)&65535;result[24]=return_pc
 if any(value is None for value in result):return None
 return dict(registers=result,position=position,face_flag=face_flag,reasons=reasons,calls=calls,bitmap=bitmap)


def render(source,stream,vertices,points,initial_flag,profile,cases,*,polygon_raster=None,edge_raster=None):
 draw_polygon=polygon_raster or polygon;draw_edge=edge_raster or edge
 bitmap=bytes(source);events=[];position=0;face_flag=initial_flag;fill_mode=0x5A;size=0xF1;line_mode=None;seen=0xA7;block=0x5A;clipped_polygons=clipped_segments=0;line_state=None
 def point(i):return vertices[i],vertices[(i+2)&255]
 def clip(first,second,corner_seen,mode):
  a,b=classify(first,profile),classify(second,profile)
  return expected(cases[a,b],first,second,corner_seen,mode,profile)
 while stream[position]:
  header=stream[position];count=header&15;indices=stream[position+1:position+count+1];position+=count+1
  if not header&128:
   assert 3<=count<=15
   selected=indices[:3] if count<5 else indices[::2][:3]
   facing=orientation(vertices,selected,count,0)['af'][1]&128;face_flag=0 if facing else 1
   if not facing:continue
   codes=[vertices[(i+4)&255] for i in indices];combined=0
   for code in codes:combined|=code
   if 0 in codes or (combined^255)&0xF0:continue
   fill_mode=(header>>4)&7
   if combined&15:
    seen=0;block=0;contour=[];special=False;clipped_polygons+=1
    for first,second in zip([points[indices[-1]],*[points[i] for i in indices[:-1]]],[points[i] for i in indices]):
     added,seen,exit,_=clip(first,second,seen,0);contour+=added
     if exit=='special':special=True;break
    size=len(contour)*2
    if special or size<6:continue
   else:contour=[point(i) for i in indices];size=count*2
   plotted=tuple((row,col) for col,row in contour);events.append(('polygon',fill_mode,plotted));bitmap=draw_polygon(bitmap,plotted,fill_mode)
  else:
   assert 2<=count<=15
   if header&64 and face_flag:continue
   operator=header&48;line_mode='and' if operator==0 else 'or' if operator==16 else 'xor'
   for i,j in zip(indices,indices[1:]):
    c0,c1=vertices[(i+4)&255],vertices[(j+4)&255];combined=c0|c1;line_state=(points[i],points[j],c0,c1)
    if not c0 or not c1 or (combined^255)&0xF0:continue
    if combined&15:
     a,b=points[i],points[j]
     if c0==0xF0:a,b=b,a
     contour,seen,exit,_=clip(a,b,seen,1);block=1;size=2*len(contour);clipped_segments+=1
     if exit=='special' or size!=4:continue
     first,second=contour
    else:first,second=point(i),point(j)
    first=(first[1],first[0]);second=(second[1],second[0]);events.append(('edge',line_mode,first,second));bitmap=draw_edge(bitmap,first,second,line_mode)
 return dict(bitmap=bitmap,events=events,position=position,face_flag=face_flag,fill_mode=fill_mode,contour_size=size,line_mode=line_mode,
  seen=seen,block=block,clipped_polygons=clipped_polygons,clipped_segments=clipped_segments,line_state=line_state)
