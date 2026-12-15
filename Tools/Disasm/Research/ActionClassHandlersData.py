"""Ровно 26 исходных адресов, следующие байты кода частью таблицы не объявляются."""
import re
from PreviewSceneTables import render as render_records,parse as parse_records

FIELDS=(('Handler',2,'адрес обработчика полного класса'),)
TABLE=('ActionClassHandlers','Source/Action/Data/ClassHandlers.asm',0x72D,0x761,
       'FClassHandler',FIELDS,tuple('Class'+format(i,'02X') for i in range(26)))
ORIGIN=0x5DC3
KNOWN_HANDLERS={26004:"Action.ConfigureClass1Link.Entry",25929:"Action.ConfigureClass2Link.Entry",26078:"Action.ConfigureClass3Link.Entry",26029:"Action.ConfigureClass4Link.Entry",25893:"Action.ConfigureClass5Link.Entry",25983:"Action.ConfigureClass6Link.Entry",25958:"Action.ConfigureClass7Link.Entry",25910:"Action.ConfigureClass8Link.Entry",0x6524:"Action.ReturnIgnoredRecordClass.Entry",0x65C6:"Action.ConfigureClass9Link.Entry",0x660E:"Action.ConfigureClass0Link.Entry"}
HANDLER_NOTES={
    'Action.ConfigureClass0Link.Entry': 'подстановка либо SelectLink по порогу Class0RLimit',
    'Action.ConfigureClass1Link.Entry': 'подстановка либо StateCode=01 и SelectLink при нулевом (R AND H) OR L',
    'Action.ConfigureClass2Link.Entry': 'подстановка либо StateCode=02, при R>=#70 поиск класса 6 или 7',
    'Action.ConfigureClass3Link.Entry': 'подстановка либо поиск класса 5 или #14, специальная ветвь допускает LinkedIndex=1A',
    'Action.ConfigureClass4Link.Entry': 'подстановка либо StateCode=02, при R>=#70 поиск класса 5 или #14',
    'Action.ConfigureClass5Link.Entry': 'подстановка либо StateCode=01, SelectLink только при нулевом новом слове Stream0',
    'Action.ConfigureClass6Link.Entry': 'подстановка либо общий SelectLink при ненулевом (R AND H) OR L, иначе поиск класса 6 или 7',
    'Action.ConfigureClass7Link.Entry': 'подстановка либо StateCode=02, при R>=#70 поиск класса кроме 6 и 7',
    'Action.ConfigureClass8Link.Entry': 'подстановка либо StateCode=12 и SelectLink при нулевом (R AND H) OR L',
    'Action.ConfigureClass9Link.Entry': 'восстановление StateCode=0D либо StateCode=01 и LinkedIndex=FF',
    'Action.ReturnIgnoredRecordClass.Entry': 'немедленный RET, поля записи сохраняются',
}


def render(source):
    text,labels=render_records(source,TABLE,ORIGIN)
    text=text.replace('[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
                        '[диспетчер класса записи](../../../Docs/ActionClassDispatch.md)')
    for address,name in KNOWN_HANDLERS.items():
        lines=[]
        for line in text.splitlines():
            code,sep,note=line.partition(';');code=code.rstrip()
            if code.strip().startswith('#') and '#'+format(address,'04X') in code:
                code=code.replace('#'+format(address,'04X'),'@'+name)
                note=' Handler, '+HANDLER_NOTES[name]
            if sep and code.strip():assert len(code)<80;line=code.ljust(80)+';'+note
            elif not sep:line=code
            lines.append(line)
        text='\n'.join(lines)+'\n'
    return text,labels


def parse(text):
    for address,name in KNOWN_HANDLERS.items():
        text=re.sub(r'@?'+re.escape(name)+r'(?![\w.])', '#'+format(address,'04X'), text)
    clean=[line.partition(';')[0].strip() for line in text.splitlines()];clean=[line for line in clean if line]
    assert clean.pop(0)=='module ActionClassHandlers' and clean.pop(0)=='assert $ == #64F0'
    for label in TABLE[6]:
        assert clean.pop(0)==(label+':').ljust(16)+'FClassHandler {'
        assert re.fullmatch(r'#[0-9A-F]{4}',clean.pop(0))
        assert clean.pop(0)=='}'
    assert clean==['assert $ == #6524','endmodule']
    return parse_records(text,TABLE,ORIGIN)
