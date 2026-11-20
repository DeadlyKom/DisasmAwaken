"""Все 29 строк через действительную очередь и потребитель, колонки и курсоры кольца."""
import hashlib,json
from pathlib import Path
from CheckIntro import ROOT
from CheckControlsTextQueue import base_memory,payload
from CheckActionTextQueueCalls import Memory
from CheckMusic import Simulator,get_registers,PC
from CheckScreenUpdate import put
from ReferenceControlsTextQueue import insert
import ReferenceControlsTextDisplay as text
import ControlsFlightMessages as facts


class TailWatchedMemory(Memory):
    """Наблюдает физический хвост банка 1 только во время исполнения CPU."""
    observing_tail=False

    def __getitem__(self,address):
        value=super().__getitem__(address)
        if (self.observing_tail and isinstance(address,int) and self.o7ffd&7==1
                and 0xF428<=address<0xF4DE):
            self.tail_accesses.append(('read',self.registers[PC],address,value))
        return value

    def __setitem__(self,address,value):
        if (self.observing_tail and isinstance(address,int) and self.o7ffd&7==1
                and 0xF428<=address<0xF4DE):
            self.tail_accesses.append(('write',self.registers[PC],address,value))
        super().__setitem__(address,value)


def main():
    source=payload(23);assert len(source)==facts.END
    manifest=json.loads((ROOT/'Tools/Disasm/Disk/Manifest.json').read_bytes())
    entry=next(e for e in manifest['entries'] if e['slot']==23)
    disk=(ROOT/'Tools/Disasm/Disk/original.trd').read_bytes()
    assert hashlib.sha256(disk).hexdigest()==manifest['sha256']
    assert source==disk[entry['offset']:entry['offset']+entry['length']]
    tail=disk[entry['offset']+entry['length']:entry['offset']+entry['allocated_length']]
    assert tail==(ROOT/facts.TAIL_PATH).read_bytes() and len(tail)==182
    assert facts.ORIGIN+entry['length']==0xF428 and facts.ORIGIN+entry['allocated_length']==0xF4DE
    # Проверка наблюдателя настоящими LD A,(nn) и LD (nn),A в отдельной RAM модели.
    probe=TailWatchedMemory(banks=[bytearray(16384) for _ in range(8)],out7ffd=17)
    probe.banks[5][:6]=bytes.fromhex('3a28f43229f4');probe.banks[1][0x3428]=0x5A
    probe_cpu=Simulator(probe);probe.registers=probe_cpu.registers;probe.registers[PC]=0x4000
    probe.tail_accesses=[];probe.observing_tail=True
    probe_cpu.run();probe_cpu.run();probe.observing_tail=False
    assert probe.tail_accesses==[('read',0x4000,0xF428,0x5A),('write',0x4003,0xF429,0x5A)]
    rows=facts.records(source);baseline=[bytearray([160+i]*16384) for i in range(8)]
    baseline[1]=bytearray(base_memory()[0xC000:]);baseline[1][0x3428:0x34DE]=tail
    memory=TailWatchedMemory(banks=[bytearray(b) for b in baseline],out7ffd=17);simulator=Simulator(memory)
    memory.registers=simulator.registers
    cases=0;glyphs=scrolls=0
    # Проверка каждого текста на трёх границах колонки и всех семнадцати возможных положениях курсора записи.
    for row in rows:
        for column in (0,23,255):
            for head in range(17):
                memory.recording=False
                memory.tail_accesses=[]
                for bank,raw in zip(memory.banks,baseline):bank[:]=raw
                virtual=[0]*65536;virtual[0x4000:0x8000]=memory.banks[5];virtual[0x8000:0xC000]=memory.banks[2];virtual[0xC000:]=memory.banks[1]
                text.initialize(virtual);virtual[text.COLUMN]=column;text.put_word(virtual,0xEC5D,0xEC80+2*head)
                queued=insert(virtual,row['address']);assert queued['accepted']
                for address,value in queued['writes']:virtual[address]=value
                text.put_word(virtual,text.READER,queued['writes'][0][0]-2)
                memory.banks[1][:]=bytes(virtual[0xC000:]);expected=list(virtual);events=[];calls=0
                while True:
                    text.consume(expected,events);calls+=1
                    put(memory,0xBFFE,[255,63]);initial=get_registers({'PC':0xECA2,'SP':0xBFFE,'AF':cases&65535,'HL':0x1357,'DE':0x2468,'BC':0x369C,'IX':0xABCD,'IY':0x5C3A},None,False)
                    simulator.registers[:]=initial
                    memory.observing_tail=True
                    for _ in range(30000):
                        if simulator.registers[PC]==0x3FFF:break
                        simulator.run()
                    else:raise AssertionError((row['name'],'нет возврата'))
                    memory.observing_tail=False
                    assert not memory.tail_accesses,(row['name'],column,head,memory.tail_accesses[:5])
                    assert simulator.registers[8:12]==initial[8:12]
                    if text.word(expected,text.ACTIVE)==0:break
                    assert calls<128
                expected_banks=[bytearray(b) for b in baseline];expected_banks[5][:]=bytes(expected[0x4000:0x8000]);expected_banks[2][:]=bytes(expected[0x8000:0xC000]);expected_banks[1][:]=bytes(expected[0xC000:])
                expected_banks[2][0x3FBE:]=memory.banks[2][0x3FBE:];expected_banks[1][0x2FC1:0x2FC3]=memory.banks[1][0x2FC1:0x2FC3]
                assert memory.banks==expected_banks,(row['name'],column,head)
                rendered=sum(e[0]=='glyph' for e in events)
                assert rendered==sum(value not in (10,13) for value in row['raw']),(row['name'],head,'текст не прочитан полностью')
                cases+=1;glyphs+=rendered;scrolls+=sum(e[0]=='scroll' for e in events)
    result=dict(passed=True,total_cases=cases,strings=29,classified_logical_bytes=facts.END-facts.START,
        all_write_cursor_positions=True,column_boundaries=[0,23,255],real_consumer_glyphs_scroll_executed=True,
        glyph_events=glyphs,scroll_events=scrolls,all_eight_banks_except_stack_66_and_scroll_saved_SP_compared=True,
        source_script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        original_disk_sha256=manifest['sha256'],original_sector_tail_sha256=hashlib.sha256(tail).hexdigest(),
        original_sector_tail_loaded_in_bank1=True,watched_sector_tail_interval=[0xF428,0xF4DE],
        CPU_read_and_write_watch_positive_control=True,sector_tail_CPU_accesses_in_checked_profiles=0,
        all_possible_queue_pointers_writers_and_game_phases_exhausted=False,
        IX_IY_preserved=True,exact_registers_R_T_and_write_multiplicity_proved=False,assembly_executed=False,native_execution=False)
    (ROOT/'Tools/Disasm/Reports/ControlsFlightMessagesVerification.json').write_text(json.dumps(result,indent=2)+'\n','utf-8');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
