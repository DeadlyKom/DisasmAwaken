"""Исходный запуск ENGINE, экран, IM2, сохранение регистров и таймер."""
import json

from CheckBankStripArchiveConsumer import ArchivePorts, ExtendedMemory
from CheckFighterArchiveConsumer import word
from CheckStationFlightCycle import DISK, put, run_to
from TraceFlight import A, IFF, PC, ROOT, SP, T, Simulator
from skoolkit.simutils import B, C, D, E, H, HALT, I, IM, L


ENGINE = DISK[0x8B100:0x8C15B]
RETURN = 0x5BFF
STACK = 0x6000


class EngineMemory(ExtendedMemory):
    stack_writes = None
    instruction_pc = None

    def observe_instruction(self, pc):
        self.instruction_pc = pc

    def __setitem__(self, address, value):
        super().__setitem__(address, value)
        if self.stack_writes is not None and 0x4500 <= address < 0x463F:
            self.stack_writes.setdefault(address, set()).add(self.instruction_pc)


def enter_call(cpu, address):
    put(cpu.memory, STACK - 2, RETURN.to_bytes(2, 'little'))
    cpu.registers[SP] = STACK - 2
    cpu.registers[PC] = address


def call(cpu, address):
    enter_call(cpu, address)
    run_to(cpu, RETURN)
    assert cpu.registers[SP] == STACK


def init_prefix(mode):
    memory = EngineMemory()
    put(memory, 0x4000, ENGINE)
    memory[0x5F5E] = mode
    cpu = Simulator(memory, {'PC': 0x4000, 'SP': 0x6790},
                    config={'fast_ldir': False, 'fast_djnz': False})
    memory.cpu = cpu
    cpu.set_tracer(ArchivePorts(memory))
    run_to(cpu, 0x4024)
    assert cpu.registers[SP] == STACK
    assert word(memory, 0x503E) == 0x4842 ^ 0x4895
    assert word(memory, 0x4FB6) == (0x4FB8, 0x4FCF, 0x4FE5)[mode]
    return cpu


def check_clear_contract(cpu, mode, rom):
    """Очистка в трёх режимах, ../../../Docs/ArchiveEngineStartup.md#договор-очистки-экрана."""
    from hashlib import sha256
    from pathlib import Path
    from CheckMusic import get_registers
    from CheckStartArchiveMenu import PagingPorts
    from CheckControlsLegacySectorRead import run_with_rom
    from skoolkit.simutils import R
    memory,registers = cpu.memory,cpu.registers
    original_ports = cpu.tracer
    ports = PagingPorts(memory)
    cpu.set_tracer(ports)
    basic,dos,_ = rom
    original_type = type(memory)

    class RecordedMemory(original_type):
        events = None

        def __setitem__(self,address,value):
            super().__setitem__(address,value)
            if self.events is not None:self.events.append((address,value))

    memory.__class__ = RecordedMemory
    cases = 0
    try:
        for flags in range(256):
            memory.events = None
            memory.banks[7][:] = bytes((index*29+flags)&255 for index in range(0x4000))
            put(memory,STACK-2,RETURN.to_bytes(2,'little'))
            expected_banks = [bytearray(bank) for bank in memory.banks]
            expected_banks[7][:0x1800] = bytes(0x1800)
            expected_banks[7][0x1800:0x1B00] = b'\x07'*0x300
            expected_banks[5][0x1012] = 7
            initial = get_registers(dict(PC=0x4072,SP=STACK-2,HL=0x1357,DE=0x247A,BC=0x36C9,
                AF=(((flags*73)&255)<<8)|flags,IX=0x2468,IY=0x5C3A,
                **{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
            initial[R],initial[T],initial[I],initial[IM],initial[IFF] = flags,flags*17,flags^0x55,flags%3,flags&1
            wanted = initial.copy()
            wanted[H],wanted[L],wanted[D],wanted[E],wanted[B],wanted[C] = 0xDA,0xFF,0xDB,0,0,0
            wanted[A],wanted[1] = (0xF8,(flags&0xC1)|0x28) if mode==2 else (0x1F,0x20)
            m1,cycles,depth = ((13854,145356,4),(13851,145367,6),(13862,145465,10))[mode]
            wanted[R] = (initial[R]&128)|((initial[R]+m1)&127)
            wanted[T],wanted[PC],wanted[SP] = initial[T]+cycles,RETURN,STACK
            expected_nonstack = [(0x5012,7)] + [(0xC000+index,0) for index in range(0x1801)]
            expected_nonstack += [(0xD800+index,7) for index in range(0x300)]
            registers[:] = initial
            ports.writes.clear()
            memory.memory[0] = basic
            memory.events = []
            measured,bottom = 0,initial[SP]
            original_run = cpu.run

            def observed_run(*args,**kwargs):
                nonlocal measured,bottom
                opcode = memory[registers[PC]]
                measured += 2 if opcode in (0xCB,0xDD,0xED,0xFD) else 1
                result = original_run(*args,**kwargs)
                bottom = min(bottom,registers[SP])
                return result

            cpu.run = observed_run
            try:
                visited,_ = run_with_rom(cpu,basic,dos,lambda image:memory.memory.__setitem__(0,image),RETURN)
            finally:
                cpu.run = original_run
            events,memory.events = memory.events,None
            assert list(registers)==list(wanted) and measured==m1,(mode,flags)
            low,high = initial[SP]-depth,initial[SP]
            assert initial[SP]-bottom==depth
            assert [(address,value) for address,value in events if not low<=address<high]==expected_nonstack
            assert all(address==0x5012 or 0xC000<=address<0xDB00 or low<=address<high for address,_ in events)
            assert len(events)==(6918,6920,6926)[mode]
            assert word(memory,initial[SP]-2)==0x4077
            expected_ports = ([(0x7FFD,0x1F)],[(0x1FFD,0),(0x7FFD,0x1F)],[(0x7FFD,0x1F),(0xFFF7,0xF8)])[mode]
            assert ports.writes==expected_ports and memory.o7ffd==0x1F
            assert (visited[0x3D2F],visited[0x2A53])==((1,1) if mode==2 else (0,0))
            for index,(bank,expected) in enumerate(zip(memory.banks,expected_banks)):
                if index==5:
                    assert bank[:low-0x4000]==expected[:low-0x4000] and bank[high-0x4000:]==expected[high-0x4000:]
                else:assert bank==expected
            cases+=1
    finally:
        memory.events=None
        memory.__class__=original_type
        cpu.set_tracer(original_ports)
    return dict(mode=mode,cases=cases,all_input_F_values=True,M1=m1,base_T=cycles,temporary_depth=depth,
        RAM_writes=(6918,6920,6926)[mode],nonstack_writes=6914,
        all_registers_R_T_exact_nonstack_writes_and_physical_RAM_except_frame_checked=True,
        original_ATM_ROM_bridge_executed=mode==2,physical_extended_hardware_mapping_not_proved=True,
        source_sha256=sha256((ROOT/'Source/ArchiveEngine/ClearShadowScreen.asm').read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())


def check_screen_and_vector(cpu):
    memory, registers = cpu.memory, cpu.registers
    shadow = memory.banks[7]
    shadow[:] = b'\xA5' * len(shadow)
    main = bytearray(memory.banks[5][:0x1B00])
    # Код селектора расположен в основном экране и сохраняет выбранную страницу.
    main[0x5012 - 0x4000] = 7
    call(cpu, 0x4072)
    assert memory.o7ffd == 0x1F and cpu.tracer.pages == [0x1F]
    assert bytes(shadow) == bytes(0x1800) + b'\x07' * 0x300 + b'\xA5' * 0x2500
    assert bytes(memory.banks[5][:0x1B00]) == main
    assert tuple(registers[i] for i in (H, L, D, E, B, C)) == (0xDA, 0xFF, 0xDB, 0x00, 0, 0)

    memory[0x5DFF], memory[0x5F01], memory[0x5F5E], memory[0x5F62] = 0xB1, 0xB2, 0xB3, 0xB4
    call(cpu, 0x40B1)
    assert (registers[I], registers[IM], registers[IFF]) == (0x5E, 2, 1)
    assert tuple(registers[i] for i in (H, L, D, E, B, C, A)) == (0x46, 0x3F, 0x5F, 1, 0, 0, 0x5E)
    assert bytes(memory[0x5E00:0x5F01]) == b'\x5F' * 257
    assert bytes(memory[0x5F5F:0x5F62]) == bytes.fromhex('C3 3F 46')
    assert [memory[a] for a in (0x5DFF, 0x5F01, 0x5F5E, 0x5F62)] == [0xB1, 0xB2, 0xB3, 0xB4]


def check_vector_contract(cpu):
    """Все входные AF и полный договор настройки IM2, ../../../Docs/ArchiveEngineStartup.md#договор-настройки-im2."""
    from hashlib import sha256
    from pathlib import Path
    from CheckMusic import get_registers
    from skoolkit.simutils import R
    memory,registers = cpu.memory,cpu.registers
    put(memory,STACK-2,RETURN.to_bytes(2,'little'))
    expected_writes = [(address,0x5F) for address in range(0x5E00,0x5F01)]
    expected_writes += [(0x5F5F,0xC3),(0x5F60,0x3F),(0x5F61,0x46)]
    expected_banks = [bytearray(bank) for bank in memory.banks]
    for address,value in expected_writes:
        expected_banks[5][address-0x4000] = value
    original_type = type(memory)

    class RecordedMemory(original_type):
        events = None

        def __setitem__(self,address,value):
            super().__setitem__(address,value)
            if self.events is not None:self.events.append((address,value))

    memory.__class__ = RecordedMemory
    cases = 0
    try:
        for af in range(65536):
            old_a,old_f = divmod(af,256)
            initial = get_registers(dict(PC=0x40B1,SP=STACK-2,HL=0x1357,DE=0x247A,BC=0x36C9,
                AF=af,IX=0x2468,IY=0x5C3A,**{'^HL':0x369C,'^DE':0x47AD,'^BC':0x58BE,'^AF':0x69CF}),None,False)
            initial[R],initial[T],initial[I],initial[IM],initial[IFF] = (old_a^old_f)&255,af%1000,(37*old_a+17*old_f)&255,af%3,af&1
            wanted = initial.copy()
            total = (old_a+0x5F)&255
            wanted[H],wanted[L],wanted[D],wanted[E],wanted[B],wanted[C] = 0x46,0x3F,0x5F,1,0,0
            wanted[A],wanted[1] = 0x5E,(old_f&0xC1)|(total&8)|((total&2)<<4)
            wanted[I],wanted[IM],wanted[IFF] = 0x5E,2,1
            wanted[R] = (initial[R]&128)|((initial[R]+530)&127)
            wanted[T],wanted[PC],wanted[SP] = initial[T]+5503,RETURN,STACK
            registers[:] = initial
            memory.events = []
            run_to(cpu,RETURN)
            events,memory.events = memory.events,None
            assert list(registers)==list(wanted),(old_a,old_f)
            assert events==expected_writes
            cases += 1
    finally:
        memory.events = None
        memory.__class__ = original_type
    assert cases==65536 and all(bank==expected for bank,expected in zip(memory.banks,expected_banks))
    return dict(cases=cases,all_A_F_byte_pairs=True,exact_registers_R_base_T_and_write_sequence=True,
        all_physical_RAM_checked_by_write_induction=True,M1=530,base_T=5503,RAM_writes=260,
        own_stack_writes=0,source_sha256=sha256((ROOT/'Source/ArchiveEngine/EnableSceneInterrupts.asm').read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        asynchronous_IRQ_NMI_EI_boundary_acceptance_and_native_execution_not_exercised=True)


def check_interrupts(cpu):
    memory, registers, ports = cpu.memory, cpu.registers, cpu.tracer
    call(cpu, 0x4A8A)
    assert bytes(memory[0x4C8A:0x4C8C]) == b'\x99\x32'
    locations = {}
    for page in range(16):
        registers[A] = page
        call(cpu, 0x4FB1)
        selector = 0x18 | (page & 7) | ((page & 8) << 3)
        assert memory.o7ffd == selector
        for index in (*range(12), *range(16, 24)):
            registers[index] = (page * 53 + index * 37) & 255
        preserved = tuple(registers[index] for index in (*range(12), *range(16, 24)))
        registers[PC] = RETURN
        registers[T] = (registers[T] // cpu.frame_duration + 1) * cpu.frame_duration
        assert registers[IFF]
        ports.pages.clear()
        memory.stack_writes = {}
        assert cpu.accept_interrupt(registers, memory, 0x4048) and registers[PC] == 0x5F5F
        assert registers[SP] == 0x5FFE and word(memory, 0x5FFE) == RETURN
        run_to(cpu, RETURN, memory.observe_instruction)
        assert word(memory, 0x4669) == 0x5FFE and registers[SP] == STACK
        assert tuple(registers[index] for index in (*range(12), *range(16, 24))) == preserved
        assert registers[IFF] and registers[IM] == 2 and registers[I] == 0x5E
        assert ports.pages == [0x1F, selector] and memory.o7ffd == selector
        assert memory[0x5012] == memory[0x5013] == page
        assert memory[0x4C8B] == 49 - page and memory[0x4C8A] == 0x99
        start = min(memory.stack_writes)
        assert set(memory.stack_writes) == set(range(start, 0x463F))
        for address, writers in memory.stack_writes.items():
            locations.setdefault(address, set()).update(writers)
        memory.stack_writes = None
    assert set(locations) == set(range(0x4627, 0x463F))
    assert ENGINE[0x0627:0x063F] == bytes(24)
    word_writers = {f'{address:04X}': sorted(locations[address]) for address in range(0x4627, 0x463F, 2)}
    assert all(locations[address] == locations[address + 1] for address in range(0x4627, 0x463F, 2))
    assert list(word_writers.values()) == [
        [0x4FB4], [0x442E, 0x4435, 0x4CDF, 0x4CE2, 0x4CE5, 0x4CEB], [0x4653, 0x4656, 0x4659],
        [0x4652], [0x4651], [0x4650], [0x464F], [0x464C], [0x464B], [0x464A], [0x4649], [0x4647]]
    return dict(logical_pages=16, stack_start=0x4627, stack_end_exclusive=0x463F,
                stack_word_writers=word_writers,
                return_stack_operand=0x4669, main_and_alternate_registers_preserved=True)


def check_timer(cpu):
    memory, registers = cpu.memory, cpu.registers
    stopped = 0
    for seconds in range(100):
        for ticks in range(1, 51):
            memory[0x4C8A] = int(f'{seconds:02d}', 16)
            memory[0x4C8B] = ticks
            registers[IFF] = 1
            if seconds == 0 and ticks == 1:
                enter_call(cpu, 0x4A5C)
                run_to(cpu, 0x4A83)
                assert registers[IFF] == 0
                cpu.run()
                assert registers[HALT] and registers[PC] == 0x4A83
                registers[HALT] = 0
                stopped += 1
            else:
                call(cpu, 0x4A5C)
                assert registers[IFF] == 1
            expected = max(0, seconds - (ticks == 1))
            assert memory[0x4C8A] == int(f'{expected:02d}', 16)
            assert memory[0x4C8B] == (ticks - 1 or 50)
    assert stopped == 1
    call(cpu, 0x4A8A)
    for irq in range(1, 5000):
        call(cpu, 0x4A5C)
        assert (memory[0x4C8A] == 0) == (irq >= 4950)
    enter_call(cpu, 0x4A5C)
    run_to(cpu, 0x4A83)
    cpu.run()
    assert registers[HALT] and registers[PC] == 0x4A83 and registers[IFF] == 0
    return dict(seconds_values=100, irq_subticks=50, cases=5000, stopped_cases=stopped,
                zero_reached_after_irqs=4950, halt_after_irqs=5000, halt_pc=0x4A83)


def check_separate_transfer():
    cpu = init_prefix(0)
    memory, registers = cpu.memory, cpu.registers
    marker = bytes(range(0x91, 0xA1))
    put(memory, 0x5C26, marker)
    memory.out7ffd(0x5D)
    registers[PC] = 0x40A9
    run_to(cpu, 0x5C26)
    assert cpu.tracer.pages == [0x18] and memory[0x5012] == 0 and registers[SP] == STACK
    assert bytes(memory[0x5C26:0x5C36]) == marker
    assert b'\xA9\x40' not in ENGINE
    return dict(entry=0x40A9, destination=0x5C26, incoming_literal_in_engine=False,
                destination_untouched=True, destination_execution_proved=False)


def main():
    modes = [init_prefix(mode) for mode in range(3)]
    from CheckAwakenBasicRun import model_rom_context
    rom = model_rom_context(ROOT/'Tools/Disasm/Research/Runtime/Unreal/rom/trdos504t.rom')
    clear_contracts = [check_clear_contract(current,mode,rom) for mode,current in enumerate(modes)]
    cpu = modes[0]
    check_screen_and_vector(cpu)
    vector_contract = check_vector_contract(cpu)
    irq = check_interrupts(cpu)
    timer = check_timer(cpu)
    result = dict(passed=True, memory_mode_targets=[word(cpu.memory, 0x4FB6) for cpu in modes],
                  shadow_bitmap_bytes=6144, shadow_attribute_bytes=768, im2_vector_bytes=257,
                  irq=irq, timer=timer, vector_initialization_contract=vector_contract,
                  clear_contracts=clear_contracts,
                  separate_transfer=check_separate_transfer(),
                  assembly_executed=False, native_execution=False)
    (ROOT / 'Tools/Disasm/Reports/ArchiveEngineStartupVerification.json').write_text(
        json.dumps(result, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
