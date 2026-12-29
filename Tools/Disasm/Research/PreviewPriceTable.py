"""Исходные ценовые строки и заголовок D3D, все управляющие байты сохраняются."""
from MarketScriptTable import parse as parse_stream
PATH='Source/D3D/Data/PreviewPrices.asm'
START=0xE40
END=0xEFA
RECORDS=(('Dominion','Доминион'),('Sofist','Софист'),('Memfis','Мемфис'),('Firs','Фирс'),('Orsan','Орсан'),('Baros','Барос'),('Karen','Карэн'),('Fervest','Фервест'),('Kridan','Кридан'),('Protos','Протос'),('Algol','Алгол'),('Heading','Модель'))


CONTROL = {'TextConst.CarriageReturn': 13, 'TextConst.LineFeed': 10, 'TextConst.Column2': 2}


def parse(text, origin):
 # разрешение только целого аргумента DB, цифры цены и текст комментариев не изменяются
 def expand(line):
  code = line.partition(';')[0].rstrip()
  if code[16:19] != 'DB ':
   return code
  args = (item.strip() for item in code[19:].split(','))
  return code[:19] + ', '.join('#%02X' % CONTROL[item] if item in CONTROL else item for item in args)
 return parse_stream('\n'.join(expand(line) for line in text.splitlines()), origin)


def verify_trade_prices(data, points, station):
 # привязка к реальным пятибайтовым строкам CNKR и CNSK, а не к коду события
 result = {}
 for index, (model, title) in enumerate(RECORDS[:-1]):
  address = points['PreviewPrices.' + model]
  start = address - 0xC000 - START
  name = title.encode('cp866')
  assert data[start] == (10 if model == 'Karen' else 13)
  assert data[start+1:start+1+len(name)] == name
  code = start + 1 + len(name)
  assert data[code] == CONTROL['TextConst.Column2']
  digits = data[code+1:code+6]
  assert len(digits) == 5 and digits.isdigit() and data[code+6] in (10,13)
  offset = 0x3803 + 5*index
  result[model] = (int(digits), int.from_bytes(station[offset:offset+2], 'little'))
 assert {name:pair for name,pair in result.items() if pair[0]!=pair[1]} == {'Karen':(13000,12000)}
 return result


def price_lines(name, title, blob):
 def byte_list(data):
  return ', '.join('#%02X' % value for value in data)
 label = (name + ':').ljust(16) + 'DB '
 line = ' '*16 + 'DB '
 text = title.encode('cp866')
 if name == 'Heading':
  assert blob == text + b'\x02' + 'Цена'.encode('cp866') + b'\r' + b'\xff'*31 + b'\n'
  return [label + byte_list(text),
          line + 'TextConst.Column2, ' + byte_list('Цена'.encode('cp866')) + ', TextConst.CarriageReturn',
          line + byte_list(b'\xff'*16), line + byte_list(b'\xff'*15), line + 'TextConst.LineFeed']
 code = 'TextConst.LineFeed' if name == 'Karen' else 'TextConst.CarriageReturn'
 prefix = bytes([CONTROL[code]]) + text + b'\x02'
 assert blob.startswith(prefix)
 digits, tail = blob[len(prefix):len(prefix)+5], blob[len(prefix)+5:]
 assert digits.isdigit() and len(digits) == 5
 assert tail == (b'\n' if name in ('Karen', 'Algol') else b'')
 return [label + code + ', ' + byte_list(text),
         line + 'TextConst.Column2, "' + digits.decode('ascii') + '"' + (', TextConst.LineFeed' if tail else '')]


def render(raw):
 assert raw[0xECE:0xEFA].count(255)==31
 starts=[]
 for name,russian in RECORDS:
  position=raw.index(russian.encode('cp866'),START,END)-(name!='Heading');starts.append((position,name,russian))
 assert starts[0][0]==START and starts[-1][0]==0xECE and all(a[0]<b[0] for a,b in zip(starts,starts[1:]))
 lines=['                module PreviewPrices','                ; документация [ценовые списки и временные разделители](../../../Docs/PreviewPrices.md)','                ; исходная кодировка CP866, код 02 задаёт колонку цены, CR и LF сохраняются','                assert $ == #CE40'];symbols={}
 for j,(start,name,russian) in enumerate(starts):
  end=starts[j+1][0] if j+1<len(starts) else END;blob=raw[start:end];symbols['PreviewPrices.'+name]=0xC000+start
  description = f'заголовок «{russian}»' if name == 'Heading' else f'цена модели «{russian}»'
  lines+=['                ; -----------------------------------------','                ; '+description+', исходные байты ценового потока']
  if name=='Karen':lines+=['                ; начальный LF отделяет Карэна от обычного рыночного списка, для собственного индекса 6 меняется на CR']
  if name=='Kridan':lines+=['                ; исходное имя Кридан сохранено, в описательном потоке исходник использует Кридон']
  if name=='Heading':lines+=['                ; 31 исходный байт FF после CR сохранены, они не заменяются пробелами ASCII']
  if name == 'Karen':
   lines.append('                ; в каталоге 13000, в StationShipTradeRows.Ship6.Price для расчёта сделки 12000')
  lines += price_lines(name, russian, blob)
 lines+=['                endmodule'];text='\n'.join(lines)+'\n';actual,labels=parse(text,0xC000+START);assert actual==raw[START:END] and labels==symbols
 return text,symbols
