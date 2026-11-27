"""Возврат подготовки сцены и изменение альтернативных пар через ComposeCombatFrame.

Документация: ../../../Docs/ArchiveEngineStartup.md#договор-подготовки-первого-кадра
"""
from hashlib import sha256
import json
from pathlib import Path

import CheckFighterArchiveConsumer as model
from CheckArchiveEngineSource import compare_source, constants
from CheckTimerGlyphContract import subtract_flags
from skoolkit.simutils import PC, SP, R, T, H, L, D, E, B, C, A, F, IYh, IYl, I, IM, IFF, xA, xF, xH, xL, xD, xE, xB, xC

ROOT = model.ROOT


def main():
    disk = (ROOT / 'Tools/Disasm/Disk/original.trd').read_bytes()
    manifest = json.loads((ROOT / 'Tools/Disasm/Disk/Manifest.json').read_bytes())
    assert sha256(disk).hexdigest() == manifest['sha256'] and model.DISK == disk
    instructions=[]
    assert compare_source(disk[0x8B100:0x8C200],instructions_out=instructions)==(1325,653)
    code=dict(instructions)
    values = constants()
    assert values['ARCHIVEENGINECONST.EMPTYATTRIBUTE'] == 0x07
    assert values['ARCHIVEENGINECONST.METERATTRIBUTE'] == 0x14
    # Проверка всей палитры готового теневого экрана, 30 ячеек двух полос отличаются от фона.
    expected_attributes = bytearray([0x07] * 768)
    for column in (*range(15), *range(17, 32)):
        expected_attributes[2 * 32 + column] = 0x14

    class RecordedMemory(model.ExtendedMemory):
        events=None
        phase=None

        def __setitem__(self,address,value):
            super().__setitem__(address,value)
            if self.events is not None:
                page=(self.o7ffd&7)+(8 if self.o7ffd&0x40 else 0) if address>=0xC000 else None
                self.events.append((self.phase,page,address,value))

    memory = RecordedMemory()
    model.put(memory, 0x4000, disk[0x8B100:0x8C200])
    cpu = model.Simulator(memory, {'PC':0x4000}, config={'fast_ldir':False,'fast_djnz':False})
    memory.cpu = cpu
    ports = model.ArchivePorts(memory)
    cpu.set_tracer(ports)
    requests = [(40 + bank, 0x58 + bank, 0xC000) for bank in range(4)]
    requests += [(30,0x5B,0x7700),(39,0x18,0xC000),(39,0x18,0xD000)]
    loads = model.service_requests(cpu, requests)
    model.run_to(cpu, 0x4096)
    assert cpu.registers[SP] == 0x5FFE and model.word(memory, 0x5FFE) == 0x402D
    initial_registers = cpu.registers.copy()
    initial_banks = [bytes(bank) for bank in memory.banks]
    initial_page = memory.o7ffd
    profiles = []
    stages={0x4096:0x492D,0x4099:0x46C4,0x409C:0x4C8C,0x409F:0x4A8A,0x40A2:0x4236,0x40A5:0x405D}
    from CheckInsetFrame import bitmap_address
    meter_pixels={0xC000+(bitmap_address(y,0)-0x4000)+column+byte
                  for y in range(15,25) for column in (0,17) for byte in range(15)}
    meter_attrs=set(range(0xD840,0xD84F))|set(range(0xD851,0xD860))
    action_offsets={0,1,2,3,4,6,15,16,17,18,20,21,23,24,25,26,27,28,29,72,77,79,80,81,82}
    action_fields={state+offset for state in (0x4842,0x4895) for offset in action_offsets}
    previous_fields={state+offset for state in (0x4842,0x4895) for offset in (7,9,11,12,19,22)}
    for profile in ('original_entry','distinct_alternative_pairs'):
        for bank, data in zip(memory.banks, initial_banks):
            bank[:] = data
        memory.out7ffd(initial_page)
        ports.pages.clear()
        cpu.registers[:] = initial_registers
        if profile == 'distinct_alternative_pairs':
            for cells, value in (((xH,xL),0x3579),((xD,xE),0x468A),((xB,xC),0x579B)):
                cpu.registers[cells[0]], cpu.registers[cells[1]] = divmod(value, 256)
        before = cpu.registers.copy()
        assert model.word(memory,0x4A4B)==92 and model.word(memory,0x4A4D)==90 and memory[0x4A59]==11
        memory.phase=None
        memory.events=[]
        order=[]
        measured,bottom=0,before[SP]
        for _ in range(200000):
            pc=cpu.registers[PC]
            if pc==0x402D:break
            assert pc in code
            if pc in stages:
                assert memory[pc]==0xCD and model.word(memory,pc+1)==stages[pc]
                memory.phase=pc
                order.append(pc)
            measured+=2 if memory[pc] in (0xCB,0xDD,0xED,0xFD) else 1
            cpu.run()
            bottom=min(bottom,cpu.registers[SP])
        else:raise AssertionError('Подготовка сцены не вернулась')
        events,memory.events=memory.events,None
        after = cpu.registers.copy()
        assert order==list(stages) and before[SP]-bottom==10
        assert model.word(memory,before[SP])==0x402D and model.word(memory,before[SP]-2)==0x40A8
        assert after[R]==(before[R]&128)|((before[R]+measured)&127)
        stride,background=model.word(memory,0x4A4B),model.word(memory,0x4C88)
        last=(background+1-15*stride)&65535
        wanted=before.copy()
        wanted[H],wanted[L]=divmod((background+1-16*stride)&65535,256)
        wanted[D],wanted[E]=0x4C,0x68
        wanted[B],wanted[C],wanted[A],wanted[F]=stride>>8,stride&255,0,0x42
        wanted[xA],wanted[xF]=memory[last],subtract_flags(last,stride)
        wanted[8],wanted[9]=0x4C,0x89
        wanted[xH],wanted[xL],wanted[xD],wanted[xE],wanted[xB],wanted[xC]=0xC3,0xF0,0x76,0,0,0xAA
        wanted[PC],wanted[SP],wanted[R]=0x402D,before[SP]+2,after[R]
        assert all(value==wanted[i] for i,value in enumerate(after) if i!=T)
        assert model.word(memory,0x4A44)==60 and memory[0x5012]==8+memory[0x4842+23]
        # Проверка адресных областей каждого дочернего договора, значения всех байтов здесь не выводятся повторно.
        for phase,page,address,value in events:
            if before[SP]-10<=address<before[SP]:continue
            if phase==0x4096:
                allowed=(address in {0x5012,0x4A44,0x4A45,0x4A57,0x4A58}
                         or page==13 and 0xC000<=address<=0xFFFF or page==14 and 0xC054<=address<0xC9AC)
            elif phase==0x4099:allowed=0x7600<=address<0x7700
            elif phase==0x409C:allowed=address in {0x5012,0x4FA7,0x4FA8} or page==7 and address in meter_pixels|meter_attrs
            elif phase==0x409F:allowed=address in {0x4C8A,0x4C8B}
            elif phase==0x40A2:allowed=address in action_fields|{0x5012,0x4A57}
            else:
                assert phase==0x40A5
                allowed=address in previous_fields|{0x5012,0x4C88,0x4C89} or 0x4C68<=address<0x4C88 or 0x7700<=address<0xBFF4
            assert allowed,(profile,hex(phase),page,hex(address),value)
        pairs = {}
        for label, cells in (('HL', (xH,xL)), ('DE',(xD,xE)), ('BC',(xB,xC))):
            old = 256 * before[cells[0]] + before[cells[1]]
            new = 256 * after[cells[0]] + after[cells[1]]
            assert old != new
            pairs[label] = dict(before=old, after=new)
        assert all(before[cell] == after[cell] for cell in (IYh,IYl,I,IM,IFF))
        assert after[SP] == 0x6000 and bytes(memory[0x4C8A:0x4C8C]) == bytes.fromhex('9932')
        assert bytes(memory[0x7600:0x7700]) == bytes(int(f'{value:08b}'[::-1],2) for value in range(256))
        assert memory.o7ffd == 0x58 + memory[0x4842+0x17]
        assert bytes(memory.banks[7][0x1800:0x1B00]) == expected_attributes
        profiles.append(dict(profile=profile, alternative_pairs=pairs,
            fighter_sides=[memory[0x4842],memory[0x4895]], selected_page=memory.o7ffd,
            pages=ports.pages.copy(), entry_SP=before[SP], final_SP=after[SP],
            child_call_order=order,M1=measured,measured_base_T=after[T]-before[T],temporary_depth=before[SP]-bottom,
            RAM_writes_classified=len(events),all_registers_except_independent_T_checked=True,
            all_768_shadow_screen_attributes_checked=True,
            shadow_attribute_sha256=sha256(expected_attributes).hexdigest(),
            write_regions_checked_by_child_contract=True,
            frame_buffer_sha256=sha256(bytes(memory[0x7700:0x7700+len(model.payload(30))])).hexdigest()))
    assert profiles[0]['frame_buffer_sha256'] == profiles[1]['frame_buffer_sha256']
    result = dict(passed=True, original_disk_sha256=manifest['sha256'],
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        source_game_file_sha256=sha256((ROOT / 'Source/ArchiveEngine/PrepareCombatScene.asm').read_bytes()).hexdigest(),
        helpers_sha256={name:sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
            for name in ('CheckFighterArchiveConsumer.py','CheckBankStripArchiveConsumer.py','CheckTimerGlyphContract.py')},
        original_requests=loads, profiles=profiles,
        entry=0x4096, return_to_original_caller=0x402D,
        original_instruction_path_executed=True, TRDOS_calls_substituted=True,
        original_entry_profile_registers_not_reseeded=True,
        second_profile_only_alternative_pairs_reseeded=True,
        selector='Pentagon only', full_register_memory_or_gameplay_proof_not_claimed=True,
        screen_attributes=dict(default=0x07, meter=0x14, meter_attribute_row=2,
            meter_columns=[*range(15), *range(17, 32)], flash_and_bright_clear=True,
            default_ink=7, default_paper=0, meter_ink=4, meter_paper=2,
            scope='after PrepareCombatScene, before first ShowViewport, bank 7'),
        IRQ_executed=False, assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/PrepareCombatContractVerification.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(passed=True, profiles=profiles), ensure_ascii=False))


if __name__ == '__main__':
    main()
