                module Station
                module HandleMissionHover
                ; Документация [Station](../../Docs/FunctionDetails/Station.md)
                ; Подробный разбор [номер строки, Z и отдельный вход нажатия](../../Docs/MissionHover.md)
                ; -----------------------------------------
                ; Вход наведения области миссии, хвостовое обновление подсветки двух строк
                ; исходная запись 4, файловые смещения #1145..#1147
                ; In:
                ;   тот же входной контекст и предусловия, что у UpdateMissionRowHover
                ; Out:
                ;   хвостовой переход UpdateMissionRowHover с исходным адресом возврата, дальнейшие выходы по его договору
                ; Corrupt:
                ;   HL, DE, BC, AF, AF', R
                ;   bitmap полосы, MapHighlightState.WidthSkip банка 1, StationState.CurrentPage, управление 7FFD и временные слова CPU-стека
                ;   PointerState.UpdateBlocked, PointerState.RestoredFlag, PointerState.SpriteBase, PointerState.BackgroundAddr и PointerState.VisibleRows
                ;   InterfaceState.HoverItem, InterfaceState.HoverCallback и строки PointerBackground
                ;   MissionHoverState.Row при возвращённом Z=0
                ; Note:
                ;   это только трёхбайтовый вход наведения из EventHandler элемента 31
                ;   диспетчер нажатия использует EventHandler+3, это отдельный ProcessMissionAction.Entry по 6E9C
                ;   описание наведения не считается разбором принятия или отмены миссии
                ; -----------------------------------------
Entry:          JP @Station.UpdateMissionRowHover.Entry

                endmodule
                endmodule
