"""Физические указатели состояний EF50..EF7B перед кодом EF7C."""
import re

from PreviewSceneTables import render as render_records, parse as parse_records

FIELDS = (('Handler', 2, 'адрес обработчика состояния'),)
TABLE = ('ActionObjectStateHandlers', 'Source/Action/Data/ObjectStateHandlers.asm', 0x8F50, 0x8F7C,
         'FObjectStateHandler', FIELDS, tuple(f'State{index:02X}' for index in range(22)))
KNOWN_HANDLERS = {0xF57F: 'Action.ApproachTargetRecordAndResolve.Entry',
                  0xF289: 'Action.HandleLinkedPhaseState.Entry',
                  0xF138: 'Action.HandleLinkedTargetState.Entry',
                  0xF3C8: 'Action.StepTimedLinkedOverlay.Entry',
                  0xF0BE: 'Action.StepSelectedWideVector.Entry',
                  0xF49C: 'Action.SweepClass17AndPrepareSpawn.Entry',
                  0xF6EC: 'Action.StartSmallRecordEffect.Entry',
                  0xF009: 'Action.HandleLinkedRecordProximity.Entry',
                  0xF3F0: 'Action.SpawnPeriodicClass3Record.Entry',
                  0xF6BD: 'Action.AcquireLinkAndApplyOffsets.Entry',
                  0xF3A1: 'Action.StepTimedPhasePattern.Entry',
                  0xF6AB: 'Action.StepFastRecordPhases.Entry',
                  0xF67F: 'Action.StepIdleObjectOffset.Entry',
                  0xF66A: 'Action.StepTimedRecordDecay.Entry',
                  0xF07C: 'Action.UpdatePhaseAndNearVector.Entry',
                  0xF081: 'Action.UpdateLinkedOrNearPhase.Entry',
                  0xF04A: 'Action.HandleSelectedRecordProximity.Entry',
                  0xF356: 'Action.HandleClass18Proximity.Entry',
                  0xF51E: 'Action.UpdatePreferredClass18.Entry',
                  0xEFB5: 'Action.AdvanceObjectPhaseWait.Entry',
                  0xEF7D: 'Action.AdvanceObjectOffsetRise.Entry',
                  0xEF9A: 'Action.AdvanceObjectOffsetFall.Entry'}
HANDLER_NOTES = {
    'Action.StepIdleObjectOffset.Entry': 'условный расчёт смещений State00 после двойного декремента управляющего байта',
    'Action.StepSelectedWideVector.Entry': 'шаг к выбранному широкому вектору и проверка переходов состояния',
    'Action.HandleLinkedTargetState.Entry': 'сопровождение связи, дочерние действия и геометрический шаг State02',
    'Action.UpdateLinkedOrNearPhase.Entry': 'проверка перехода к связи и условная обработка близкого вектора',
    'Action.StepFastRecordPhases.Entry': 'увеличение второй и третьей фаз на 2 и 3, затем локальные смещения',
    'Action.HandleLinkedPhaseState.Entry': 'обновление связи, отдельное случайное окно и шаг третьей фазы',
    'Action.StartSmallRecordEffect.Entry': 'создание малого эффекта и перевод текущей записи в StateCode=07',
    'Action.StepTimedRecordDecay.Entry': 'таймер затухания, освобождение при истечении и деление управляющего байта на два',
    'Action.ApproachTargetRecordAndResolve.Entry': 'сближение с целью, условные уведомления и завершение большим эффектом',
    'Action.UpdatePreferredClass18.Entry': 'выбор опоры, обновление класса #12 и обнуление Base0..2',
    'Action.SweepClass17AndPrepareSpawn.Entry': 'обход до трёх записей класса #11 и подготовка порождения',
    'Action.SpawnPeriodicClass3Record.Entry': 'периодическая попытка создания класса 3 и обнуление Base0..2',
    'Action.HandleClass18Proximity.Entry': 'поиск класса #12 и освобождение текущей записи при близости',
    'Action.HandleSelectedRecordProximity.Entry': 'обработка близости выбранной записи с резервным поиском класса 8',
    'Action.HandleLinkedRecordProximity.Entry': 'проверка связанной записи и условный эффект при близости',
    'Action.UpdatePhaseAndNearVector.Entry': 'фазовый переход, затем обязательная обработка близкого широкого вектора',
    'Action.StepTimedLinkedOverlay.Entry': 'таймер возврата, обновление связанного сегмента либо создание класса #11',
    'Action.StepTimedPhasePattern.Entry': 'таймер и две фазы с переходом в StateCode=#10 при истечении',
    'Action.AcquireLinkAndApplyOffsets.Entry': 'выбор связи, попытка дочернего создания и обязательные локальные смещения',
    'Action.AdvanceObjectPhaseWait.Entry': 'фазовый счётчик и завершение ожидания по классу и компонентам',
    'Action.AdvanceObjectOffsetRise.Entry': 'увеличение байта смещения и переход к обратному ходу по таймеру',
    'Action.AdvanceObjectOffsetFall.Entry': 'уменьшение байта смещения и возврат сохранённого состояния по таймеру',
}
STRUCT = ('\n                ; Физический указатель обработчика состояния объекта\n'
          '                struct FObjectStateHandler\n'
          + 'Handler'.ljust(16) + 'dw #0000'.ljust(64) + '; адрес в банке ACTION\n'
          + '                ends\n                assert FObjectStateHandler == 2\n\n')


def render(source):
    text, labels = render_records(source, TABLE, 0x6000)
    text = text.replace('[подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)',
                        '[выбор обработчика состояния](../../../Docs/ActionObjectStateDispatch.md)')
    lines = []
    for line in text.splitlines():
        code, separator, note = line.partition(';')
        for address, name in KNOWN_HANDLERS.items():
            literal = '#'+format(address, '04X')
            if code.strip() == literal:
                assert separator
                line = code.rstrip().replace(literal, '@'+name).ljust(80)+'; Handler, '+HANDLER_NOTES[name]
                break
        lines.append(line)
    return '\n'.join(lines)+'\n', labels


def parse(text):
    for address, name in KNOWN_HANDLERS.items():
        text = re.sub(r'@?' + re.escape(name) + r'(?![\w.])', '#'+format(address, '04X'), text)
    return parse_records(text, TABLE, 0x6000)
