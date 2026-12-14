"""Два исходных шаблона по шесть широких векторов, выбираемые входом DD87."""
from struct import iter_unpack

from ActionWideVectorsData import NAMES, parse as parse_vectors, render as render_vectors


FIELDS = tuple((f'Component{index}', 4, 'исходная знаковая 32-битная компонента') for index in range(3))
TABLES = (
    (23, 0xDADE, ('ControlsVectorsNoDiablo', 'Source/Controls/Data/VectorsNoDiablo.asm',
                  0x04B3, 0x04FB, 'FActionWideVector', FIELDS, NAMES)),
    (23, 0xDADE, ('ControlsVectorsWithDiablo', 'Source/Controls/Data/VectorsWithDiablo.asm',
                  0x04FB, 0x0543, 'FActionWideVector', FIELDS, NAMES)),
)
BINDINGS = ()
REQUIRED_REPORTS = ('ControlsResetFlightContextVerification',)
DOCUMENT = 'ControlsResetFlightContext'
TAG = 'ControlsResetVectorTemplates'


def validate_sources(sources):
    control = sources[23]
    assert control[0x02C1:0x02D1] == bytes.fromhex('21 91 df 28 03 21 d9 df 11 27 9b 01 48 00 ed b0')
    initial = tuple(iter_unpack('<iii', sources[17][0x3B27:0x3B6F]))
    without_diablo = tuple(iter_unpack('<iii', control[0x04B3:0x04FB]))
    with_diablo = tuple(iter_unpack('<iii', control[0x04FB:0x0543]))
    assert len(initial) == len(without_diablo) == len(with_diablo) == len(NAMES)
    without_diablo_shifts = (0x007E0000, 0x00800000, 0, 0, 0, 0)
    for index, (x, y, depth) in enumerate(initial):
        assert without_diablo[index] == (x, y, depth + without_diablo_shifts[index])
        with_diablo_shift = 0x00020000 if index == 0 else 0x00040000
        assert with_diablo[index] == (x, y, depth + with_diablo_shift)
    return dict(templates=2, wide_records_per_template=6, bytes_per_template=72,
                existing_structure_reused=True, all_game_callers_proved=False)


def render(source, origin, table):
    return render_vectors(source, module=table[0], origin=origin + table[2], start=table[2], document=DOCUMENT)


def parse(text, origin, table):
    return parse_vectors(text, module=table[0], origin=origin + table[2])


def structures():
    return ''
