                module Action
                module LoadLinkedRecordVectors
                ; документация [алгоритм и проверка](../../Docs/ActionLinkedVectors.md)
                ; -----------------------------------------
                ; подготовка двух трёхсловных наборов из связанной записи либо фиксированных значений связи 1A
                ; исходная запись 17, адреса E794..E803
                ; In:
                ;   HL, DE, BC и AF числовых аргументов не задают, IX указывает доступный LinkedIndex текущей FActionRecord
                ;   операнд RecordPointer по E796 предварительно установлен PrepareLinkedRecordContext, кроме особой связи 1A, которая игнорирует его
                ;   выбранная запись читается по Components и ViewPosition, старший байт X задаёт отказ при 80
                ;   ACTION банка 0 выбран, Input0..2 банка 2 и Output0..2 банка 0 доступны для записи, IRQ и повторный вход исключены
                ; Out:
                ;   сначала IY получает RecordPointer, при LinkedIndex=1A он заменяется A780 независимо от подготовленного адреса
                ;   при связи 1A Input0..2 и Output0 равны нулю, Output1=FFB0, Output2=FFFF, HL=FFB0, DE=FFFF, BC=0, AF=1A18
                ;   для остальных связей байт IY.ViewPosition.X.High=80 возвращает AF=8041 без изменения HL, DE, BC и всех шести подготовляемых слов
                ;   иначе Input0..2 получают Components выбранного IY, Output0..2 получают ViewPosition.X, Y и Depth
                ;   на обычном успехе HL=Output1, DE=Output2, BC=Output0, A равен ViewPosition.X.High и F соответствует AND A, Carry=0
                ;   HL', DE', BC', AF', IX, I/IM/IFF и paging сохраняются, SP после RET увеличен на два, CPU-стек не записывается
                ;   R добавляет 24 M1 для связи 1A, 11 при отказе и 44 при обычном копировании, бит 7 R сохраняется
                ; Corrupt:
                ;   HL, DE, BC, AF, IY, R, условно Input0..2 и Output0..2, SP внешним RET
                ; Note:
                ;   старший байт Components не проверяется, отказ относится к полному байту ViewPosition.X.High второго трёхсловного набора
                ;   прямой вход с исходным нулевым операндом RecordPointer не объявляется допустимым обычным вызовом
                ;   394240 сценариев покрыли полные домены шести слов, все адресные индексы и все байты текущей связи
                ;   сверены точные регистры, флаги, R, восемь банков и все записи, последующее преобразование здесь не исполняется
                ;   общее игровое имя второго набора, полное произведение входов, IRQ, сборка и нативный запуск не доказаны
                ; -----------------------------------------
                ; чтение ранее подготовленного адреса из изменяемого операнда, исходные нулевые байты инструкции сохранены.
Entry:          LD IY, #0000
                ; проверка особой связи 1A, её фиксированные наборы не зависят от подготовленной записи.
                LD A, (IX + FActionRecord.LinkedIndex)
                CP ActionLinkedVectorsConst.SpecialLink
                JR NZ, .ReadRecord                                              ; переход, если LinkedIndex отличается от 1A, читать два набора выбранной записи

                ; обнуление трёх входных компонент и первой выходной компоненты для особой связи.
                LD BC, #0000
                LD (ActionPatchedVectorState.Output0), BC
                LD (ActionPatchedVectorState.Input0), BC
                LD (ActionPatchedVectorState.Input1), BC
                LD (ActionPatchedVectorState.Input2), BC
                ; подготовка фиксированных Output1=FFB0 и Output2=FFFF, их физические единицы не назначаются.
                LD HL, ActionLinkedVectorsConst.FixedMiddle
                LD (ActionPatchedVectorState.Output1), HL
                LD DE, ActionLinkedVectorsConst.FixedLast
                LD (ActionPatchedVectorState.Output2), DE
                ; выбор специального IY=A780 и возврат Carry=0 через AND A.
                LD IY, ActionLinkedContextConst.SpecialRecord
                AND A
                RET

                ; проверка маркера актуальности преобразованной позиции в ViewPosition.X.High.
.ReadRecord     LD A, (IY + FActionRecord.ViewPosition.X.High)
                CP ActionReuseConst.ReusableHigh
                ; подготовка Carry=1 только для раннего отказа, обычный путь затем очищает его через AND A.
                SCF
                RET Z                                                           ; выход, если ViewPosition.X.High выбранной записи равен 80, сохранить шесть прежних подготовленных слов

                ; установка Carry=0 и смысловых флагов старшего байта на обычном пути подготовки.
                AND A
                ; подготовка трёх Components выбранной записи в существующие операнды Input0..2.
                LD L, (IY + FActionRecord.Components.Component0.Low)
                LD H, (IY + FActionRecord.Components.Component0.High)
                LD (ActionPatchedVectorState.Input0), HL
                LD L, (IY + FActionRecord.Components.Component1.Low)
                LD H, (IY + FActionRecord.Components.Component1.High)
                LD (ActionPatchedVectorState.Input1), HL
                LD L, (IY + FActionRecord.Components.Component2.Low)
                LD H, (IY + FActionRecord.Components.Component2.High)
                LD (ActionPatchedVectorState.Input2), HL
                ; подготовка первого слова второго набора, уже прочитанный ViewPosition.X.High становится B.
                LD C, (IY + FActionRecord.ViewPosition.X.Low)
                LD B, A
                LD (ActionPatchedVectorState.Output0), BC
                ; подготовка второго слова второго набора в HL и Output1.
                LD L, (IY + FActionRecord.ViewPosition.Y.Low)
                LD H, (IY + FActionRecord.ViewPosition.Y.High)
                LD (ActionPatchedVectorState.Output1), HL
                ; подготовка третьего слова второго набора в DE и Output2.
                LD E, (IY + FActionRecord.ViewPosition.Depth.Low)
                LD D, (IY + FActionRecord.ViewPosition.Depth.High)
                LD (ActionPatchedVectorState.Output2), DE
                RET

                endmodule
                endmodule
