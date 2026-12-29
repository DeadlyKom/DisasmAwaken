                module Intro
                module LoadStation
                ; физические параметры [источники и потребители](../../Docs/IntroPhysicalParameters.md)
                ; документация [переносимый загрузчик станции](../../Docs/IntroStationTransition.md)
                ; документация [Intro](../../Docs/FunctionDetails/Intro.md)
                ; -----------------------------------------
                ; переносимая завершающая стадия, поиск STATIONF.C и чтение #C0 секторов
                ; исходная запись 3, файловые смещения #02B7..#0314
                ; In:
                ;   этот код перенесён в #5D3B, распаковщик доступен в #6E31, 7FFD разблокирован
                ;   каталог TR-DOS содержит STATIONF.C, 4000..5AFF и экран банка 7 доступны
                ;   TrDosState.SearchKeyLength=9, в проверенном пути значение установлено обработчиком RUN выбранного TR-DOS 5.04T
                ; Out:
                ;   распакованный экран скопирован в банк 7, страница #18, I=#3F, IM 1, IFF=0, IY=#5C3A
                ;   на входе TR-DOS HL=#6000, DE содержит сектор и дорожку из заголовка, BC=#C005
                ;   SP=#5FFD содержит возврат #6300, управление передано через JP
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', AF', IX, IY, SP, I, IM, IFF, R, экран, системные поля TR-DOS и 7FFD
                ; Note:
                ;   LoadStation копирует FTrDosFileKey в TrDosState.Descriptor, длину поиска не меняет и наследует от RUN
                ;   отдельная сквозная модель исполняет RUN, BASIC, вступление, поиск и чтение станции исходным ROM без подмены функций TR-DOS
                ;   блок не проверяет результат поиска и чтения заголовка
                ;   модель исполняет экранную и банковую часть, две функции каталога подменены, секторное чтение не выполняется
                ;   сквозная модель подставляет 160 секторов STATIONF в #6000..#FFFF, адрес остальных 32 секторов оборачивается в ПЗУ
                ;   при готовом заголовке отдельная модель ROM подтверждает фактическое чтение всех #C0 секторов и возврат на #6300
                ;   [запуск из BASIC и переход к полёту](../../Docs/StationFlightCycle.md)
                ; -----------------------------------------
Entry:          CALL IntroUnpack.UnpackScreen.Entry
                LD A, #1F
                LD BC, Hardware.PagingPort
                OUT (C), A
                LD HL, ScreenUpdateConst.BankAttributes
                LD DE, ScreenUpdateConst.BankAttributes + 1
                LD BC, ScreenUpdateConst.AttributeBytes - 1
                LD (HL), L
                LDIR
                LD HL, ScreenUpdateConst.BaseScreen
                LD DE, ScreenUpdateConst.BankWindow
                LD BC, ScreenUpdateConst.ScreenBytes
                LDIR
                DI
                LD SP, LoaderConst.StackTop
                LD A, #3F
                LD I, A
                IM 1
                LD A, #18
                LD BC, Hardware.PagingPort
                OUT (C), A
                LD IY, LoaderConst.SystemIY
                LD HL, IntroStationFileKey.Entry
                LD DE, TrDosState.Descriptor
                LD BC, FTrDosFileKey
                LDIR
                LD C, TrDos.FindFile
                CALL TrDos.Dispatch
                LD A, C
                LD C, TrDos.ReadCatalog
                CALL TrDos.Dispatch
                LD HL, StationBoot.RelocateBootstrap.Entry
                PUSH HL
                LD HL, LoaderConst.StationBase
                LD DE, (TrDosState.Descriptor + FTrDosEntry.FirstSector)
                LD B, LoaderConst.StationRead
                LD C, TrDos.ReadSectors
                JP TrDos.Dispatch


                endmodule
                endmodule
