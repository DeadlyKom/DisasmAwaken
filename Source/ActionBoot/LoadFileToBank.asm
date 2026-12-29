                module ActionBoot
                module LoadFileToBank
                ; проверка [чтение всех физических секторов](../../Docs/ActionBootFileKeys.md#обычная-загрузка-и-возврат-tr-dos)
                ; документация [ActionBoot](../../Docs/FunctionDetails/ActionBoot.md)
                ; -----------------------------------------
                ; загрузка выбранного файла по адресу #C000 в уже подключённый банк
                ; исходная запись 17, файловые смещения #0109..#010B
                ; In:
                ;   имя файла находится в системном буфере TR-DOS, подключён требуемый банк, системные переменные и стек доступны
                ; Out:
                ;   файл загружается по #C000 через общий LoadFileAtAddress, итоговый HL определяется TR-DOS, обычный возврат снимает исходное слово стека
                ; Corrupt:
                ;   HL, DE, BC, AF, R, память файла, буферы и остальные побочные эффекты определяются TR-DOS
                ; Note:
                ;   этот вход задаёт HL=C000 до передачи в LoadFileAtAddress, вызова между фрагментами нет, исходный HL не является адресом возврата результата
                ; -----------------------------------------
Entry:          LD HL, ScreenUpdateConst.BankWindow
                ; JP ActionBoot.LoadFileAtAddress.Entry, продолжение в LoadFileAtAddress.asm

                endmodule
                endmodule
