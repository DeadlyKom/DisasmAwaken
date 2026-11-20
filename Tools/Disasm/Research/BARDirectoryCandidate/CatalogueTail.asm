                ; Кандидат, не подключён к обычной сборке.
                ; Документация [каталог в хвосте BAR](../../../../Docs/AllocatedSectorSuffixes.md#кандидат-физической-разметки-каталога-bar)
                module BARCatalogueFragment
                assert $ == #0C04
PartialRecord:  FTrDosPartialEntry {
                { "m   " },                                                     ; NameSuffix, исходные пробелы сохранены
                #42,                                                            ; Extension, исходное значение
                #00FA,                                                          ; Parameter, исходное значение
                #002E,                                                          ; Length, исходное значение
                #43,                                                            ; SectorCount, исходное значение
                #00,                                                            ; FirstSector, исходное значение
                #01                                                             ; FirstTrack, исходное значение
                }
FileSts51a:     FTrDosEntry {
                { "sts5.1a " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #DB00,                                                          ; Parameter, исходное значение
                #2500,                                                          ; Length, исходное значение
                #25,                                                            ; SectorCount, исходное значение
                #03,                                                            ; FirstSector, исходное значение
                #05                                                             ; FirstTrack, исходное значение
                }
FileBgeSys:     FTrDosEntry {
                { "bgesys  " },                                                 ; Name, исходные пробелы сохранены
                #73,                                                            ; Extension, исходное значение
                #7075,                                                          ; Parameter, исходное значение
                #0009,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #08,                                                            ; FirstSector, исходное значение
                #07                                                             ; FirstTrack, исходное значение
                }
FileSpr2Scr:    FTrDosEntry {
                { "SPR2SCR " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #00E4,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #09,                                                            ; FirstSector, исходное значение
                #07                                                             ; FirstTrack, исходное значение
                }
FileConcat:     FTrDosEntry {
                { "CONCAT  " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #00CB,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #0A,                                                            ; FirstSector, исходное значение
                #07                                                             ; FirstTrack, исходное значение
                }
FileBst:        FTrDosEntry {
                { "bst     " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #8000,                                                          ; Parameter, исходное значение
                #0498,                                                          ; Length, исходное значение
                #05,                                                            ; SectorCount, исходное значение
                #0B,                                                            ; FirstSector, исходное значение
                #07                                                             ; FirstTrack, исходное значение
                }
FileScr2Spr:    FTrDosEntry {
                { "SCR2SPR " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #00EB,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #00,                                                            ; FirstSector, исходное значение
                #08                                                             ; FirstTrack, исходное значение
                }
FileNamesS:     FTrDosEntry {
                { "names   " },                                                 ; Name, исходные пробелы сохранены
                #73,                                                            ; Extension, исходное значение
                #7263,                                                          ; Parameter, исходное значение
                #1B00,                                                          ; Length, исходное значение
                #1B,                                                            ; SectorCount, исходное значение
                #01,                                                            ; FirstSector, исходное значение
                #08                                                             ; FirstTrack, исходное значение
                }
FileBarnameS:   FTrDosEntry {
                { "barname " },                                                 ; Name, исходные пробелы сохранены
                #73,                                                            ; Extension, исходное значение
                #7263,                                                          ; Parameter, исходное значение
                #1B00,                                                          ; Length, исходное значение
                #1B,                                                            ; SectorCount, исходное значение
                #0C,                                                            ; FirstSector, исходное значение
                #09                                                             ; FirstTrack, исходное значение
                }
FileTimeS:      FTrDosEntry {
                { "time    " },                                                 ; Name, исходные пробелы сохранены
                #73,                                                            ; Extension, исходное значение
                #7263,                                                          ; Parameter, исходное значение
                #1B00,                                                          ; Length, исходное значение
                #1B,                                                            ; SectorCount, исходное значение
                #07,                                                            ; FirstSector, исходное значение
                #0B                                                             ; FirstTrack, исходное значение
                }
FileMBlock:     FTrDosEntry {
                { "MBLOCK  " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #01D0,                                                          ; Length, исходное значение
                #02,                                                            ; SectorCount, исходное значение
                #02,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
FileBarnameC:   FTrDosEntry {
                { "barname " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #8000,                                                          ; Parameter, исходное значение
                #012C,                                                          ; Length, исходное значение
                #02,                                                            ; SectorCount, исходное значение
                #04,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
FileBJump:      FTrDosEntry {
                { "BJUMP   " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #0052,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #06,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
FileBSit:       FTrDosEntry {
                { "BSIT    " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #0046,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #07,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
FileBJumps:     FTrDosEntry {
                { "BJUMPS  " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #C00B,                                                          ; Parameter, исходное значение
                #0065,                                                          ; Length, исходное значение
                #01,                                                            ; SectorCount, исходное значение
                #08,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
FileTimeC:      FTrDosEntry {
                { "time    " },                                                 ; Name, исходные пробелы сохранены
                #43,                                                            ; Extension, исходное значение
                #8000,                                                          ; Parameter, исходное значение
                #0140,                                                          ; Length, исходное значение
                #02,                                                            ; SectorCount, исходное значение
                #09,                                                            ; FirstSector, исходное значение
                #0D                                                             ; FirstTrack, исходное значение
                }
                assert $ == #0D00
                endmodule
