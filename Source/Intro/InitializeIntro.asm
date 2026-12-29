                module Intro
                module InitializeIntro
                ; физические данные [два экранных ресурса](../../Docs/IntroScreenResources.md)
                ; документация [вступление и передача загрузчику](../../Docs/IntroStationTransition.md)
                ; документация [Intro](../../Docs/FunctionDetails/Intro.md)
                ; имена внутренних входов [алгоритмы вступления](../../Docs/IntroInternalLabels.md)
                ; -----------------------------------------
                ; перенос завершающего загрузчика, вывод экрана и создание таблиц вступления
                ; исходная запись 3, файловые смещения #0200..#02B2
                ; In:
                ;   загружены исходные 44 сектора по 6400..8FFF из файлового смещения 0100, экран и рабочие банки доступны
                ;   7FFD разблокирован, IM=1, I=3F, выбран проверенный ROM 48K, период IRQ в модели 69888
                ;   KSTATE по 5C00 и 5C04 равны FF, ROM-сканер модели получает отпущенные клавиши, проверка Space задаётся отдельно
                ;   в сквозных профилях FRAMES=0, входной IFF=0, код, временный стек 5FFF и рабочие области не перекрываются посторонними данными
                ; Out:
                ;   код загрузчика перенесён в 5D3B, распаковщик с потоком перенесён в 6E31, подготовлены эффекты и финальная прокрутка
                ;   после 300 шагов либо выхода по точному значению BE строки Space управление передаётся в 5D3B
                ;   SP=5FFF после штатного счётчика, SP=5FF9 при досрочном выходе из RunTimedEffect
                ;   BC=7FFE, AF=BE6A при выходе по Space в проверенных профилях N=0, 1 и 2, это не выход штатного счётчика N=300
                ;   AF' сохранён с ненулевым контрольным значением A55A, IX=0 на границе загрузчика
                ;   IY=5C0F, I=3F, IM=1 на границе загрузчика, его собственные команды ещё не исполнены
                ;   в четырёх профилях с N=0, 1, 2 и 300 кадрами FRAMES=45+3*N, IFF=1 для N=0 и 300, IFF=0 для N=1 и 2
                ; Corrupt:
                ;   HL, DE, BC, AF, HL', DE', BC', IX, IY, SP, IFF, R, FRAMES, экран, рабочие банки, цепочки, стек и 7FFD
                ; Note:
                ;   четыре сценария исполнили весь участок на исходных байтах с настоящим ROM, включая 300 кадров последнего эффекта
                ;   InitializeLookupEffect получает IY=5C29, BuildMirroredTexture, InitializeColumnEffect и InitializeScrolledTexture получают 5C0F
                ;   при N больше нуля DrawFinalTextureFrame и DrawScrolledTexture получают IY=5C0F, это проверено без подготовки внутренних входов
                ;   договоры самостоятельных процедур с IY=5C3A не переносятся на эти контексты без оговорок, системный перенос описан отдельно
                ;   Space опрашивается моделью отдельно от отпущенных клавиш ROM, иные KSTATE, начальный FRAMES, время и нативный запуск не доказаны
                ;   переносимый загрузчик самостоятельно сбрасывает SP и готовит обращение к TR-DOS, дальнейшее чтение не входит в договор этой границы
                ; -----------------------------------------
                ; -----------------------------------------
                ; перенос загрузчика и последовательное использование области экранного ресурса
Entry:          DI
                ; перенос 256 байтов завершающего загрузчика в фиксированную RAM до подготовки эффектов
                LD HL, Intro.LoadStation.Entry
                LD DE, IntroStationRuntime.Entry
                LD BC, #0100
                LDIR
                ; замена стека вступления, прежний адрес возврата загрузчика больше не используется
                LD SP, LoaderConst.StackTop
                ; установка чёрного бордюра и нулевых выходных битов ULA
                SUB A
                OUT (#FE), A
                ; вывод исходных 6912 байтов экрана, bitmap и атрибуты копируются вместе
                LD HL, IntroScreenConst.BitmapSource
                LD DE, ScreenUpdateConst.BaseScreen
                LD BC, ScreenUpdateConst.ScreenBytes
                LDIR
                ; перенос распаковщика и потока на место исходного экранного ресурса после его копирования
                ; длина включает RAM за загруженными секторами, граница самого потока установлена отдельно
                LD HL, IntroScreenConst.BitmapSource + ScreenUpdateConst.ScreenBytes
                LD DE, IntroUnpack.UnpackScreen.Entry
                LD BC, ScreenUpdateConst.ScreenBytes
                LDIR
                ; заполнение только первых 128 строк bitmap единицами, атрибуты сохраняются от исходного экрана
                LD C, #FF
                CALL Intro.FillBitmap.Entry
                ; подготовка исходного системного IY и сохранение существующего указателя CPU-стека для эффектов
                LD IY, LoaderConst.SystemIY
                LD (IntroStackSnapshot.Value.Stack), SP
                ; -----------------------------------------
                ; -----------------------------------------
                ; очистка исходных рабочих областей
                ; выбор банка 1 и распространение первого нуля на всё окно C000..FFFF
                CALL Intro.SelectIntroPage.Entry
                LD HL, ScreenUpdateConst.BankWindow
                LD DE, ScreenUpdateConst.BankWindow + 1
                LD BC, IntroLookupConst.BankBytes - 1
                LD (HL), L
                LDIR
                ; очистка фиксированного диапазона 6000..63FF, это не выбранный верхний банк
                LD HL, IntroScreenConst.TableArea
                LD DE, IntroScreenConst.TableArea + 1
                LD BC, IntroScreenConst.TableTail
                LD (HL), L
                LDIR
                ; -----------------------------------------
                ; очистка исходного окна от #8F93 до #BFFF после переноса распаковщика
                ; первый ноль распространяется вперёд, копия по #7493 и далее остаётся в банке 5
                LD HL, IntroScreenConst.SourceClearFrom
                LD DE, IntroScreenConst.SourceClearFrom + 1
                LD BC, IntroScreenConst.SourceClearRest
                LD (HL), #00
                LDIR
                ; -----------------------------------------
                ; очистка первых #1300 байтов банка 4, остальная часть этим LDIR не заполняется
                LD A, #14
                CALL Intro.SelectMemoryPage.Entry
                LD HL, ScreenUpdateConst.BankWindow
                LD DE, ScreenUpdateConst.BankWindow + 1
                LD BC, IntroLookupConst.TextureBytes - 1
                LD (HL), L
                LDIR
                ; очистка всего верхнего окна банка 6 перед построением текстур
                LD A, #16
                CALL Intro.SelectMemoryPage.Entry
                LD HL, ScreenUpdateConst.BankWindow
                LD DE, ScreenUpdateConst.BankWindow + 1
                LD BC, IntroLookupConst.BankBytes - 1
                LD (HL), L
                LDIR
                ; -----------------------------------------
                ; -----------------------------------------
                ; построение таблиц и последовательный показ эффектов
                ; создание экранных адресов и двух исходных текстур до входов эффектов
                CALL Intro.BuildScreenTables.Entry
                CALL Intro.BuildIntroTexture.Entry
                CALL Intro.BuildAlternatingTexture.Entry
                ; разрешение штатных прерываний перед процедурами с кадровым ожиданием
                EI
                ; инициализация и показ последовательных эффектов, IY может меняться исходным ROM и дочерними процедурами
                CALL Intro.InitializeLookupEffect.Entry
                CALL Intro.BuildMirroredTexture.Entry
                CALL Intro.InitializeColumnEffect.Entry
                CALL Intro.InitializeScrolledTexture.Entry
                ; заполнение первых 128 строк нулями перед заключительной прокруткой
                LD C, #00
                CALL Intro.FillBitmap.Entry
                ; заполнение первых 512 атрибутов кодом 88, нижние восемь строк атрибутов не затрагиваются этим LDIR
                LD HL, ScreenUpdateConst.BaseAttributes
                LD DE, ScreenUpdateConst.BaseAttributes + 1
                LD BC, IntroScreenConst.AttrTail
                LD (HL), #88
                LDIR
                ; запуск 300 шагов заключительного эффекта, досрочный выход по Space обрабатывает RunTimedEffect
                LD BC, #012C
                LD HL, Intro.DrawFinalTextureFrame.Entry
                CALL Intro.RunTimedEffect.Entry
                ; передача уже перенесённому загрузчику без нового адреса возврата
EnterStation:   JP IntroStationRuntime.Entry

                ; -----------------------------------------
                endmodule
                endmodule
