                module ArchiveEngine
                module LoadScenePixels
                ; документация [загрузка растра сцены](../../Docs/Scene1PixelPairs.md#код-во-внекаталожных-секторах)
                ; -----------------------------------------
                ; чтение scene1po в фиксированную память перед разбиением по страницам
                ; In:
                ;   TR-DOS и диск доступны, по #7700 доступно место для логической длины scene1po
                ;   для исходной записи это #7700..#BFF3, область назначения не перекрывает код и CPU-стек
                ; Out:
                ;   при успешном чтении по #7700 лежит логическое содержимое файла
                ;   для исходного каталога загружается 18676 байтов, 203 строки по 92 байта
                ;   после возврата TR-DOS статус находится по #5D0F, DI сбрасывает IFF1 и IFF2
                ; Corrupt:
                ;   HL, DE, BC, AF, дополнительно состояние TR-DOS согласно ПЗУ
                ; Note:
                ;   объём чтения задаёт каталог, [сверка SourceRows и длины](../../Docs/Scene1PixelPairs.md#длина-файла-при-чтении-через-tr-dos)
                ;   собственный код возвращается после DI и оставляет проверку статуса вызывающему
                ; -----------------------------------------
                ; перенос исходного ключа без терминатора в буфер TR-DOS
Entry:          LD HL, ArchiveSceneKey.Value
                LD DE, TrDosState.Descriptor
                LD BC, FTrDosFileKey
                LDIR

                ; чтение файла с явно заданным адресом назначения
                LD C, TrDos.LoadFile
                LD A, ArchiveEngineConst.LoadByName
                LD HL, ArchiveEngineConst.ScenePixels
                CALL TrDos.Dispatch
                DI
                RET

                endmodule
                endmodule
