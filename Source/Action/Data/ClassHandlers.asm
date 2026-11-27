                module ActionClassHandlers
                ; Документация [диспетчер класса записи](../../../Docs/ActionClassDispatch.md)
                assert $ == #64F0
                ; -----------------------------------------
                ; исходная физическая запись Class00
Class00:        FClassHandler {
                    @Action.ConfigureClass0Link.Entry                           ; Handler, подстановка либо SelectLink по порогу Class0RLimit
                }
                ; -----------------------------------------
                ; исходная физическая запись Class01
Class01:        FClassHandler {
                    @Action.ConfigureClass1Link.Entry                           ; Handler, подстановка либо StateCode=01 и SelectLink при нулевом (R AND H) OR L
                }
                ; -----------------------------------------
                ; исходная физическая запись Class02
Class02:        FClassHandler {
                    @Action.ConfigureClass2Link.Entry                           ; Handler, подстановка либо StateCode=02, при R>=#70 поиск класса 6 или 7
                }
                ; -----------------------------------------
                ; исходная физическая запись Class03
Class03:        FClassHandler {
                    @Action.ConfigureClass3Link.Entry                           ; Handler, подстановка либо поиск класса 5 или #14, специальная ветвь допускает LinkedIndex=1A
                }
                ; -----------------------------------------
                ; исходная физическая запись Class04
Class04:        FClassHandler {
                    @Action.ConfigureClass4Link.Entry                           ; Handler, подстановка либо StateCode=02, при R>=#70 поиск класса 5 или #14
                }
                ; -----------------------------------------
                ; исходная физическая запись Class05
Class05:        FClassHandler {
                    @Action.ConfigureClass5Link.Entry                           ; Handler, подстановка либо StateCode=01, SelectLink только при нулевом новом слове Stream0
                }
                ; -----------------------------------------
                ; исходная физическая запись Class06
Class06:        FClassHandler {
                    @Action.ConfigureClass6Link.Entry                           ; Handler, подстановка либо общий SelectLink при ненулевом (R AND H) OR L, иначе поиск класса 6 или 7
                }
                ; -----------------------------------------
                ; исходная физическая запись Class07
Class07:        FClassHandler {
                    @Action.ConfigureClass7Link.Entry                           ; Handler, подстановка либо StateCode=02, при R>=#70 поиск класса кроме 6 и 7
                }
                ; -----------------------------------------
                ; исходная физическая запись Class08
Class08:        FClassHandler {
                    @Action.ConfigureClass8Link.Entry                           ; Handler, подстановка либо StateCode=12 и SelectLink при нулевом (R AND H) OR L
                }
                ; -----------------------------------------
                ; исходная физическая запись Class09
Class09:        FClassHandler {
                    @Action.ConfigureClass9Link.Entry                           ; Handler, восстановление StateCode=0D либо StateCode=01 и LinkedIndex=FF
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0A
Class0A:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0B
Class0B:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0C
Class0C:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0D
Class0D:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0E
Class0E:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class0F
Class0F:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class10
Class10:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class11
Class11:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class12
Class12:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class13
Class13:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class14
Class14:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class15
Class15:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class16
Class16:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class17
Class17:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class18
Class18:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                ; -----------------------------------------
                ; исходная физическая запись Class19
Class19:        FClassHandler {
                    @Action.ReturnIgnoredRecordClass.Entry                      ; Handler, немедленный RET, поля записи сохраняются
                }
                assert $ == #6524
                endmodule
