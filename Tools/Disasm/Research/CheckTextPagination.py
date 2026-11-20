"""Проверка подсчёта выровненных строк и пропуска строк перед печатью."""

from pathlib import Path
import argparse
import hashlib
from CheckPreviewFrame import FrameRefreshTrace
from CheckGlyphRenderer import compare_flags
import json
import random
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Tools/Disasm/Research/vendor/skoolkit-10.1"))
from skoolkit.simulator import Simulator
from skoolkit.simutils import get_registers, A, F, B, C, D, E, H, L, PC, SP
from CheckJustifiedText import reference as layout


def reference(start, text, widths, coords, width, height, skip, initial_d=0x24, positions=None, origin=(0, 0)):
    x, y, bc, d, e, pointer, calls = 0, coords >> 8, coords, initial_d, skip, 0, []
    if start == 0xA82D:
        count = 0
        for _ in range(1000):
            result = layout(0xAD35, text[pointer:], widths, x, 8, width, height, bc, count >> 8, count & 255, origin=origin)
            consumed, x, y, a, f, bc, _, _, attempted = result
            pointer += consumed
            calls.extend(attempted)
            count = (count+1) & 65535
            if f & 1:
                return pointer, x, y, a, f, bc, count >> 8, count & 255, calls
        raise ValueError("Подсчёт строк не достиг завершения")
    x, y = coords & 255, coords >> 8
    for _ in range(skip):
        result = layout(0xAD35, text[pointer:], widths, x, y, width, height, coords, d, e, origin=origin)
        consumed, _, _, a, f, _, _, _, attempted = result
        pointer += consumed
        calls.extend(attempted)
        if f & 1:
            return pointer, x, y, a, f, coords, d, e, calls
        e = (e-1) & 255
    result = layout(0xADCD, text[pointer:], widths, x, y, width, height, coords, d, e, positions=positions, origin=origin)
    consumed, x, y, a, f, bc, d, e, attempted = result
    calls.extend(attempted)
    return pointer+consumed, x, y, a, f, bc, d, e, calls


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--count-only",action="store_true");args=parser.parse_args()
    manifest = json.loads((ROOT / "Tools/Disasm/Disk/Manifest.json").read_text(encoding="utf-8"))
    entry = next(e for e in manifest["entries"] if e["slot"] == 4)
    source = (ROOT / (entry["path"]+".sectors.bin")).read_bytes()
    memory = [0]*65536
    memory[0x6000:] = source
    simulator = Simulator(memory)
    widths = source[0x2900:0x2A00]
    initial = get_registers({"SP": 0x7FFE, "HL": 0x8000, "DE": 0x247A, "BC": 0x36C9,
                             "IX": 0x2468, "IY": 0x5C3A, "^HL": 0x369C,
                             "^DE": 0x47AD, "^BC": 0x58BE, "^AF": 0x69CF}, None, False)
    cases, kinds = 0, {}
    flow=json.loads((ROOT/'Tools/Disasm/Reports/ControlFlow.json').read_bytes())
    own_rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xA82D<=row['address']<0xA843]
    print_rows=[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xA843<=row['address']<0xA85F]
    early_rows=own_rows+[row for region in flow if region['name']=='Station' for row in region['instructions'] if 0xAD35<=row['address']<0xAD3B]
    for row in early_rows+print_rows:
        raw=bytes.fromhex(row['hex']);assert source[row['offset']:row['offset']+len(raw)]==raw
    own_costs=set();stalled_costs=set();print_costs={"direct":set(),"early":set(),"after_skip":set()}

    def execute(start, raw, coords=0x0803, width=100, height=192, skip=0, kind="pagination"):
        nonlocal cases
        text = list(raw)+[10]*1024
        expected = reference(start, text, widths, coords, width, height, skip)
        memory[0x8000:0x8000+len(text)] = text
        memory[0x6320:0x6322] = [127, 250]
        for address, value in ((0xAEAB, height), (0xAEB3, width), (0xAEBB, 0), (0xAEBF, 0), (0xAEC7, 0), (0xAECB, 0)):
            memory[address] = value
        memory[0xAED5:0xAED8] = [0xC3, 0x14, 0xB5]
        memory[0x7FFE:0x8000] = [0xFF, 0x3F]
        simulator.registers[:] = initial
        simulator.registers[B], simulator.registers[C] = coords >> 8, coords & 255
        simulator.registers[E] = skip
        simulator.registers[PC] = start
        calls = []
        seed=(cases*73+19)&255;simulator.registers[15]=seed;proof=FrameRefreshTrace(print_rows if start==0xA843 else own_rows,seed);skip_calls=0;printed=False
        for _ in range(300000):
            pc = simulator.registers[PC]
            if pc == 0x3FFF:
                break
            own=pc in proof.instructions
            if own:proof.before(memory,pc,simulator.registers[15])
            if pc == 0xAD35:
                skip_calls+=1
                # Вход сухого прохода требует исходного префикса, затем сам восстанавливает его.
                memory[0xAED5:0xAED8] = list(source[0x4ED5:0x4ED8])
            if pc == 0xADCD:
                printed=True
                # Пиксели проверены отдельно, в этой модели измеряется поток и курсор.
                memory[0xAED5:0xAED8] = [0xC3, 0x14, 0xB5]
            if pc == 0xAE8D:
                calls.append(simulator.registers[A])
                sp = simulator.registers[SP]
                simulator.run(stop=memory[sp]+256*memory[sp+1])
            else:
                simulator.run()
            if own:proof.after(simulator.registers[15])
        else:
            raise ValueError("Исходная пагинация не завершилась")
        actual = (simulator.registers[H]*256+simulator.registers[L]-0x8000,
                  *memory[0x6320:0x6322], simulator.registers[A], simulator.registers[F],
                  simulator.registers[B]*256+simulator.registers[C], simulator.registers[D], simulator.registers[E], calls)
        if actual != expected:
            raise ValueError(f"Не совпала пагинация #{start:04X}, size={width}/{height}, coords={coords:04X}, skip={skip}: {actual} != {expected}")
        for reg in (*range(8, 12), *range(16, 24)):
            if simulator.registers[reg] != initial[reg]:
                raise ValueError("Пагинация изменила сохраняемый регистр")
        if simulator.registers[SP] != 0x8000:
            raise ValueError("Нарушен стек пагинации")
        if start==0xA82D:
            count=simulator.registers[D]*256+simulator.registers[E]
            assert proof.m1==proof.steps==4+7*count
            own_costs.add(proof.m1)
        else:
            path="direct" if skip==0 else "after_skip" if printed else "early"
            expected_own=5 if skip==0 else 6+10*skip if printed else 13+10*(skip_calls-1)
            assert proof.m1==expected_own
            print_costs[path].add(proof.m1)
        cases += 1
        kinds[kind] = kinds.get(kind, 0)+1

    for width in (9, 17, 32, 64, 128, 255):
        for height in (0, 13, 17, 24, 192, 255):
            for text in (b"A\n", b"ONE TWO THREE FOUR FIVE\n", b"ONE\rTWO\rTHREE\n", b" ", b"A"*100+b"\n"):
                execute(0xA82D, text, width=width, height=height, kind="count")
    for skip in (() if args.count_only else range(256)):
        for coords in (0, 0x0803, 0xB8FE, 0xFF00):
            execute(0xA843, b"ONE TWO THREE FOUR FIVE SIX SEVEN\n", coords=coords, skip=skip, kind="skip_byte")
    generator = random.Random(0xA843)
    for _ in (() if args.count_only else range(1000)):
        text = bytes(generator.choice([32, 32, 13, 10, 65, 66, 128, 255])
                     for _ in range(generator.randrange(1, 70)))+b"\n"
        execute(0xA843, text, coords=generator.randrange(65536), width=generator.randrange(256),
                height=generator.randrange(193), skip=generator.randrange(16), kind="mixed_skip")
    # Проверка полного допуска 255 успешных пропусков на достаточно длинном источнике, ширина шрифта не перекрывается.
    for skip in (() if args.count_only else (0,1,2,127,128,254,255)):
        execute(0xA843,b"A "*300+b"\n",coords=0,width=9,height=192,skip=skip,kind="long_skip")
    # Проверка отсутствия продвижения при нулевой ширине либо отказавшем переносе высоты 14.
    stalled = 0
    for width, height in ((0, 192), (9, 14)):
        memory[0x6000:] = source
        memory[0x8000:0x8000+1125] = [65]*100+[10]*1025
        for address, value in ((0xAEAB, height), (0xAEB3, width), (0xAEBB, 0), (0xAEBF, 0), (0xAEC7, 0), (0xAECB, 0)):
            memory[address] = value
        memory[0x7FFE:0x8000] = [0xFF, 0x3F]
        simulator.registers[:] = initial
        simulator.registers[PC] = 0xA82D
        states, counts = [], []
        proof=FrameRefreshTrace(own_rows,(width+height)&255);simulator.registers[15]=(width+height)&255
        for _ in range(100000):
            pc = simulator.registers[PC]
            own=pc in proof.instructions
            if own:proof.before(memory,pc,simulator.registers[15])
            if pc == 0xAD35:
                states.append((simulator.registers[H]*256+simulator.registers[L],
                               tuple(memory[0x6320:0x6322]), simulator.registers[B]*256+simulator.registers[C]))
                counts.append(simulator.registers[D]*256+simulator.registers[E])
                if len(states) == 34:
                    break
            if pc == 0xAE8D:
                sp = simulator.registers[SP]
                simulator.run(stop=memory[sp]+256*memory[sp+1])
            else:
                simulator.run()
            if own:proof.after(simulator.registers[15])
        else:
            raise ValueError("Не воспроизведён ожидаемый повтор подсчёта без продвижения")
        if any(state != states[2] for state in states[2:]) or counts != list(range(34)):
            raise ValueError("Повтор подсчёта изменил положение текста либо счётчик")
        assert proof.m1==238;stalled_costs.add(proof.m1)
        stalled += 1
    # Проверка малого Height со всеми F и R, единственные записи курсора и четырёх байтов CPU-стека.
    for seed in range(256):
        height=seed%14;memory[0xAEAB]=height;memory[0x6320:0x6322]=[127,250];memory[0x7FFE:0x8000]=[255,63]
        simulator.registers[:]=initial;r=simulator.registers;r[A:F+1]=[seed,seed^0xA5];r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;r[PC]=0xA82D;wanted=r.copy();before=memory[:];proof=FrameRefreshTrace(early_rows,seed)
        while r[PC]!=0x3FFF:
            proof.before(memory,r[PC],r[15]);simulator.run();proof.after(r[15])
        proof.finish(r[15]);assert proof.m1==14
        wanted[A:F+1]=[height,compare_flags(height,14)];wanted[D:E+1]=[0,1];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+14)&127)
        assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
        expected=before[:];expected[0x6320:0x6322]=[0,8];expected[0x7FFA:0x7FFE]=[0x3D,0xA8,0,0];assert memory==expected
    # Проверка полного раннего возврата PrintFromRow с малой высотой и ненулевым E.
    print_early_cases=0
    for seed in (() if args.count_only else range(256)):
        height=seed%14;memory[0xAEAB]=height;memory[0x6320:0x6322]=[127,250];memory[0x7FFE:0x8000]=[255,63]
        simulator.registers[:]=initial;r=simulator.registers;r[A:F+1]=[seed,seed^0xA5];r[B:C+1]=[seed,(seed*73)&255];r[E]=1+seed%255;r[15]=seed;r[14]=seed^0x5A;r[26]=seed&1;r[27]=seed%3;r[PC]=0xA843;wanted=r.copy();before=memory[:];proof=FrameRefreshTrace(print_rows+early_rows[len(own_rows):],seed)
        while r[PC]!=0x3FFF:
            proof.before(memory,r[PC],r[15]);simulator.run();proof.after(r[15])
        proof.finish(r[15]);assert proof.m1==16
        wanted[A:F+1]=[height,compare_flags(height,14)];wanted[SP]=0x8000;wanted[PC]=0x3FFF;wanted[15]=(seed&128)|((seed+16)&127)
        assert all(r[index]==value for index,value in enumerate(wanted) if index!=25)
        expected=before[:];expected[0x6320:0x6322]=[wanted[C],wanted[B]];expected[0x7FF8:0x7FFE]=[0x51,0xA8,wanted[C],wanted[B],wanted[E],wanted[D]];assert memory==expected
        print_early_cases+=1
    report = dict(method="original_text_pagination_against_composed_row_contracts", passed=True,
                  print_own_original_full_bytes_each_R_checked=not args.count_only,print_own_M1_by_path={key:sorted(value) for key,value in print_costs.items()},print_independent_M1_formulas_checked=not args.count_only,print_low_height_full_M1=16,print_low_height_full_context_except_time_and_all_RAM_cases=print_early_cases,print_long_255_skip_path_checked=not args.count_only,count_own_original_full_bytes_each_R_checked=True,count_own_M1=sorted(own_costs),count_independent_4_plus_7N_M1_formula=True,stalled_34_call_prefix_own_M1=sorted(stalled_costs),low_height_full_M1=14,low_height_all_R_full_context_except_time_and_all_RAM_cases=256,child_layout_and_print_justified_R_not_checked=True,
                  cases=cases, by_kind=kinds, source_sha256=hashlib.sha256(source).hexdigest(),
                  full_renderer_pixels_disabled_in_fixture=True, original_glyph_executed=True,
                  glyph_prefix_adjusted_at_layout_entries=True, demonstrated_nonprogress_cases=stalled,
                  irq_enabled=False, native_execution_verified=False, assembly_executed=False)
    (ROOT / ("Tools/Disasm/Reports/TextRowCountRefreshVerification.json" if args.count_only else "Tools/Disasm/Reports/TextPaginationVerification.json")).write_text(
        json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
