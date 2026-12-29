"""Физические исходные параметры, девять слов матрицы и пары указателей моделей."""
import re
SEED_FIELDS=(('InitialAngle0',1,'начальный первый угол Eye_a, копируется в AngleFirst до обхода записей'),
 ('PlanarAngleBase',1,'вычитаемый угловой отсчёт плоской модели, единица 1/256 оборота'),
 ('InitialAngle2',1,'начальный третий угол Eye_g, копируется в AngleThird до обхода записей'))
MATRIX_FIELDS=tuple(('Coeff'+str(row)+str(column),2,'исходный коэффициент строки '+str(row)+' при координате '+str(column)+', проход использует старший байт') for column in range(1,4) for row in range(1,4))
POINTER_FIELDS=(('BasePointer',2,'указатель модели при старшем байте третьего результата 31..127'),('AlternatePtr',2,'соседний указатель модели при старшем байте третьего результата 0..30'))
MODEL_NAMES=('Dominion','Sofist','Memfis','Firs','Orsan','Baros','Karen','Fervest','Kridon','Protos','Algol')
TABLES=(
 ('PreviewSharedSeed','Source/D3D/Data/PreviewSharedSeed.asm',0x200,0x203,'FPreviewSharedSeed',SEED_FIELDS,('Value',)),
 ('PreviewSceneMatrix','Source/D3D/Data/PreviewSceneMatrix.asm',0x20C,0x21E,'FPreviewSceneMatrix',MATRIX_FIELDS,('Value',)),
 ('PreviewModelPointers','Source/D3D/Data/PreviewModelPointers.asm',0x1000,0x102C,'FPreviewModelPointers',POINTER_FIELDS,MODEL_NAMES))


# заголовки физических групп в порядке строк DATA3D, у Карэна обе ссылки на Доминион
MODEL_HEADERS = {
 'PreviewModelDominion.Header':0xF163, 'PreviewModelSofist.Header':0xF2C0,
 'PreviewModelMemfis.Header':0xF0F6, 'PreviewModelFirs.Header':0xF271,
 'PreviewModelOrsan.Header':0xF056, 'PreviewModelBaros.Header':0xF1F6,
 'PreviewModelFervest.Header':0xF4D1, 'PreviewModelKridon.Header':0xF33F,
 'PreviewModelProtos.Header':0xF467, 'PreviewModelAlgol.Header':0xF3AB,
}


def parse(text,table,origin=0xC000):
 module,path,start,end,structure,fields,names=table
 clean='\n'.join(line.split(';',1)[0] for line in text.splitlines())
 records=re.findall(r'(\w+):\s+'+structure+r'\s*\{([^}]+)\}',clean);raw=bytearray();symbols={};size=sum(width for _,width,_ in fields)
 if len(records)!=len(names):raise ValueError('Изменилось число записей '+module)
 for index,((label,arguments),expected_label) in enumerate(zip(records,names)):
  if label!=expected_label:raise ValueError('Изменился порядок записей '+module)
  if module == 'PreviewModelPointers':
   wanted = 'PreviewModel' + ('Dominion' if label == 'Karen' else label) + '.Header'
   refs = [arg.strip() for arg in arguments.split(',')]
   if refs != [wanted, wanted]:raise ValueError('Неверное назначение пары моделей '+label)
   values=[MODEL_HEADERS[k] for k in refs]
  else:
   values=[int(v.strip().replace('#','0x'),0) for v in arguments.split(',')]
  if len(values)!=len(fields):raise ValueError('Изменилось число полей '+structure)
  address=origin+start+size*index;symbols[module+'.'+label]=address;offset=0
  for (field,width,_),value in zip(fields,values):
   raw.extend(value.to_bytes(width,'little'));symbols[module+'.'+label+'.'+field]=address+offset;offset+=width
 if len(raw)!=end-start:raise ValueError('Изменился размер '+module)
 return bytes(raw),symbols


def render(source,table,origin=0xC000):
 module,path,start,end,structure,fields,names=table;size=sum(width for _,width,_ in fields)
 lines=['                module '+module,'                ; документация [подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)','                assert $ == #'+format(origin+start,'04X')]
 for index,label in enumerate(names):
  blob=source[start+index*size:start+(index+1)*size];offset=0;lines+=['                ; -----------------------------------------','                ; исходная физическая запись '+label,(label+':').ljust(16)+structure+' {']
  for j,(field,width,meaning) in enumerate(fields):
   value=int.from_bytes(blob[offset:offset+width],'little');offset+=width
   if module == 'PreviewModelPointers':
    target=next(name for name,address in MODEL_HEADERS.items() if address==value)
   else:
    target='#'+format(value,'02X' if width==1 else '04X')
   line=' '*20+target+(',' if j+1<len(fields) else '')
   lines.append(line.ljust(80)+'; '+field+', '+meaning)
  lines.append('                }')
 lines+=['                assert $ == #'+format(origin+end,'04X'),'                endmodule'];text='\n'.join(lines)+'\n';raw,labels=parse(text,table,origin);assert raw==source[start:end]
 return text,labels
