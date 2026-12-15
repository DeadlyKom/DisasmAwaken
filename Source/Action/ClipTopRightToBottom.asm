                module Action
                module ClipTopRightToBottom
                ; документация [алгоритм и проверка](../../Docs/ActionClipCases.md)
                ; -----------------------------------------
                ; отсечение ребра, первая точка сверху справа, вторая снизу
                ; исходная запись 17, банковое окно ACTION банка 0, смещения #63B1..#63CF
                ; In:
                ;   FirstPoint и SecondPoint содержат согласованные signed16 координаты и парные ClipCode зон имени функции
                ;   SeenFlags по CF07 содержит прежние отметки углов, полный CornerBlock задаёт запрет фактического вывода углов
                ;   OutputSize=0, выходная страница 90 доступна, на CPU-стеке три слова C993 и внешний возврат
                ;   для каждого достигнутого деления d ненулевой, U=N для N>=0 либо -N-1, требуется U<abs(d)*65536
                ;   ACTION находится в банке 0, CPU-стек допускает временные слова вложенных вызовов, IRQ не вмешиваются
                ; Out:
                ;   порядок пересечений, углов, второй точки и отметок задаётся всеми явными условиями этого входа в ActionClipCases.md
                ;   OutputSize увеличен на два за каждую добавленную точку, SeenFlags меняется только установкой младших четырёх битов
                ;   при обычном полном возврате через C993 A=OutputSize, F от CP размера, 4, DE=C993
                ;   при специальном возврате через ExitClipContour HL=CA5B, BC=00C8, AF=C989
                ;   при обычном возврате HL, BC, AF' и IX определяются точной последовательностью договоров помощников, числовая композиция приведена в ReferenceActionClipping.py
                ;   HL', DE', BC', IY, I, IM, IFF и paging сохраняются, SP после полного возврата равен входному SP+8, R меняется
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', IX по достигнутым помощникам, R, младшие отметки углов, достигнутые произведения, выходные точки, размер и временные слова CPU-стека
                ; Note:
                ;   это договор цепочки данного Case с общей рамкой C993, отдельная граница файла не является отдельным CALL-договором
                ;   241 путь для 81 пары выполнен в 176640 сценариях с настоящими помощниками, проверены все регистры кроме R, вся RAM и кратность записей
                ;   независимое геометрическое доказательство не заявляется, числовой эталон является композицией проверенных помощников по исходному графу
                ;   точное приращение R и время, все совместные входы, IRQ, сборка и нативный вывод не доказаны
                ; -----------------------------------------
                ; вход таблицы, первая точка сверху справа, вторая снизу
                ; вычисление кэшированного числителя TopProduct для верхней границы
Entry:          CALL Action.ComputeTopClipProduct.Entry
                ; вычисление кэшированного числителя RightProduct для правой границы
                CALL Action.ComputeRightClipProduct.Entry
                ; проверка порядка пересечений по разности TopProduct минус RightProduct
                CALL Action.CompareTopRightProducts.Entry
                JP M, Action.ClipTopRightToBottom.TopToBottom                   ; переход, если бит 31 разности TopProduct минус RightProduct установлен

                LD HL, ActionClipCasesState.SeenFlags
                ; проверка прежней отметки, верхний правый угол
                BIT ActionClipSeenBits.TopRight, (HL)
                ; сохранение отметки этого угла, условие от предыдущего BIT остаётся действительным
                SET ActionClipSeenBits.TopRight, (HL)
                CALL NZ, Action.AppendTopRightClipCorner.Entry                  ; вызов, если верхний правый угол уже отмечен, запросить его добавление
                JP Action.ClipRightToBottom.FinishRtoB

TopToBottom:    CALL Action.AppendTopClipIntersection.Entry
                JP Action.ClipInsideToBottom.Entry

                endmodule
                endmodule
