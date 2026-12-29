                module FighterPoseData
                ; документация [таблицы и кадры бойцов](../../../Docs/FighterAssets.md)
                ; метки являются смещениями BAR, исполнительный адрес этому файлу не назначается.
                assert $ == #0000
IdlePtr:        FFighterPosePointer {
                    #0048                                                       ; FileOffset, смещение начала группы в BAR
                }
WalkFwdPtr:     FFighterPosePointer {
                    #00D8                                                       ; FileOffset, смещение начала группы в BAR
                }
WalkBackPtr:    FFighterPosePointer {
                    #015A                                                       ; FileOffset, смещение начала группы в BAR
                }
JumpUpPointer:  FFighterPosePointer {
                    #01DC                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckEnterPtr:   FFighterPosePointer {
                    #02CE                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckResumePtr:  FFighterPosePointer {
                    #02E0                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckExitPtr:    FFighterPosePointer {
                    #0304                                                       ; FileOffset, смещение начала группы в BAR
                }
JumpFwdPtr:     FFighterPosePointer {
                    #0316                                                       ; FileOffset, смещение начала группы в BAR
                }
JumpBackPtr:    FFighterPosePointer {
                    #03D0                                                       ; FileOffset, смещение начала группы в BAR
                }
BlockStandPtr:  FFighterPosePointer {
                    #048A                                                       ; FileOffset, смещение начала группы в BAR
                }
BlockExitPtr:   FFighterPosePointer {
                    #04AA                                                       ; FileOffset, смещение начала группы в BAR
                }
BlockDuckPtr:   FFighterPosePointer {
                    #04BC                                                       ; FileOffset, смещение начала группы в BAR
                }
LowPunchPtr:    FFighterPosePointer {
                    #04EE                                                       ; FileOffset, смещение начала группы в BAR
                }
HighPunchPtr:   FFighterPosePointer {
                    #0520                                                       ; FileOffset, смещение начала группы в BAR
                }
LowKickPtr:     FFighterPosePointer {
                    #0540                                                       ; FileOffset, смещение начала группы в BAR
                }
HighKickPtr:    FFighterPosePointer {
                    #058A                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckLowKickPtr: FFighterPosePointer {
                    #05D4                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckHiKickPtr:  FFighterPosePointer {
                    #0602                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckHoldPtr:    FFighterPosePointer {
                    #02F2                                                       ; FileOffset, смещение начала группы в BAR
                }
DuckPunchPtr:   FFighterPosePointer {
                    #0630                                                       ; FileOffset, смещение начала группы в BAR
                }
BackHiKickPtr:  FFighterPosePointer {
                    #065E                                                       ; FileOffset, смещение начала группы в BAR
                }
BackLowKickPtr: FFighterPosePointer {
                    #069A                                                       ; FileOffset, смещение начала группы в BAR
                }
PunchRecPtr:    FFighterPosePointer {
                    #050E                                                       ; FileOffset, смещение начала группы в BAR
                }
ChainLowPtr:    FFighterPosePointer {
                    #06D6                                                       ; FileOffset, смещение начала группы в BAR
                }
ChainRecPtr:    FFighterPosePointer {
                    #0732                                                       ; FileOffset, смещение начала группы в BAR
                }
ChainLoInitPtr: FFighterPosePointer {
                    #0744                                                       ; FileOffset, смещение начала группы в BAR
                }
ChainHighPtr:   FFighterPosePointer {
                    #0704                                                       ; FileOffset, смещение начала группы в BAR
                }
ChainHiInitPtr: FFighterPosePointer {
                    #0756                                                       ; FileOffset, смещение начала группы в BAR
                }
AirPunchUpPtr:  FFighterPosePointer {
                    #0768                                                       ; FileOffset, смещение начала группы в BAR
                }
AirPunchFwdPtr: FFighterPosePointer {
                    #084C                                                       ; FileOffset, смещение начала группы в BAR
                }
AirPunchBkPtr:  FFighterPosePointer {
                    #08F8                                                       ; FileOffset, смещение начала группы в BAR
                }
AirKickUpPtr:   FFighterPosePointer {
                    #09A4                                                       ; FileOffset, смещение начала группы в BAR
                }
AirKickFwdPtr:  FFighterPosePointer {
                    #0A88                                                       ; FileOffset, смещение начала группы в BAR
                }
AirKickBackPtr: FFighterPosePointer {
                    #0B34                                                       ; FileOffset, смещение начала группы в BAR
                }
TurnBeginPtr:   FFighterPosePointer {
                    #0BE0                                                       ; FileOffset, смещение начала группы в BAR
                }
TurnFinishPtr:  FFighterPosePointer {
                    #0BF2                                                       ; FileOffset, смещение начала группы в BAR
                }
                assert $ == #0048
                ; действие 0, исходная неподвижная последовательность без нажатий
Idle:           FFighterPoseHeader {
                    #0A,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
IdleStep00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #54                                                         ; Height, число строк
                }
IdleStep01:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C3F0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #55                                                         ; Height, число строк
                }
IdleStep02:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C7EC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
IdleStep03:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CBF4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
IdleStep04:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CFFC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
IdleStep05:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D41C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
IdleStep06:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CFFC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
IdleStep07:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CBF4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
IdleStep08:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C7EC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
IdleStep09:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C3F0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #55                                                         ; Height, число строк
                }
                assert $ == #00D8
                ; действие 1, девять шагов MoveX=+1 относительно стороны бойца
WalkFwd:        FFighterPoseHeader {
                    #09,                                                        ; FrameCount, число кадров группы
                    #40,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
WalkFwdStep00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5B                                                         ; Height, число строк
                }
WalkFwdStep01:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C4FA,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5A                                                         ; Height, число строк
                }
WalkFwdStep02:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C9E6,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5B                                                         ; Height, число строк
                }
WalkFwdStep03:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CEE0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkFwdStep04:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D3B0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkFwdStep05:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D880,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
WalkFwdStep06:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD5E,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
WalkFwdStep07:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E23C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkFwdStep08:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E70C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
                assert $ == #015A
                ; действие 2, девять шагов MoveX=-1 относительно стороны бойца
WalkBack:       FFighterPoseHeader {
                    #09,                                                        ; FrameCount, число кадров группы
                    #40,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
WalkBackStep00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E70C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkBackStep01: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E23C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkBackStep02: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD5E,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
WalkBackStep03: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D880,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
WalkBackStep04: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D3B0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkBackStep05: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CEE0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
WalkBackStep06: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C9E6,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5B                                                         ; Height, число строк
                }
WalkBackStep07: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C4FA,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5A                                                         ; Height, число строк
                }
WalkBackStep08: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5B                                                         ; Height, число строк
                }
                assert $ == #01DC
                ; действие 3, прыжок на месте, 17 шагов без смещения X и с нулевой суммой MoveY
JumpUp:         FFighterPoseHeader {
                    #11,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
JumpUpStep00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0006,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #54                                                         ; Height, число строк
                }
JumpUpStep01:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpUpStep02:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0010,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpUpStep03:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0029,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep04:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep05:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0007,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep06:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep07:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0002,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep08:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0004,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep09:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep10:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFE,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep11:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep12:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF9,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep13:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DD60,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #41                                                         ; Height, число строк
                }
JumpUpStep14:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFD2,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpUpStep15:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFE7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpUpStep16:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #02CE
                ; действие #04, вход в приседание
DuckEnter:      FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.DuckHold                               ; NextAction, код DuckHold при выключенном повторе
                }
DuckEnter00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EBDC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #39                                                         ; Height, число строк
                }
                assert $ == #02E0
                ; действие #05, возврат от нижнего блока к удержанию приседания
DuckResume:     FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.DuckHold                               ; NextAction, код DuckHold при выключенном повторе
                }
DuckResume00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #ECCE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #39                                                         ; Height, число строк
                }
                assert $ == #02F2
                ; действие #12, удержание приседания
DuckHold:       FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #40,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
DuckHold00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EE88,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #32                                                         ; Height, число строк
                }
                assert $ == #0304
                ; действие #06, выход из приседания
DuckExit:       FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
DuckExit00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EBDC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #39                                                         ; Height, число строк
                }
                assert $ == #0316
                ; действие 7, вертикальная последовательность с MoveX=+1
JumpFwd:        FFighterPoseHeader {
                    #0D,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
JumpFwdStep00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000A,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpFwdStep01:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep02:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep03:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #21                                                         ; Height, число строк
                }
JumpFwdStep04:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #21                                                         ; Height, число строк
                }
JumpFwdStep05:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F410,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep06:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F410,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep07:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpFwdStep08:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpFwdStep09:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep10:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpFwdStep11:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #21                                                         ; Height, число строк
                }
JumpFwdStep12:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #54                                                         ; Height, число строк
                }
                assert $ == #03D0
                ; действие 8, вертикальная последовательность с MoveX=-1
JumpBack:       FFighterPoseHeader {
                    #0D,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
JumpBackStep00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000A,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
JumpBackStep01: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpBackStep02: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpBackStep03: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F410,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpBackStep04: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F410,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpBackStep05: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #21                                                         ; Height, число строк
                }
JumpBackStep06: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #21                                                         ; Height, число строк
                }
JumpBackStep07: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpBackStep08: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F0E0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpBackStep09: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpBackStep10: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F5B4,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #20                                                         ; Height, число строк
                }
JumpBackStep11: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F410,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
JumpBackStep12: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #54                                                         ; Height, число строк
                }
                assert $ == #048A
                ; действие #09, блок в стойке с повтором второго шага
BlockStand:     FFighterPoseHeader {
                    #02,                                                        ; FrameCount, число кадров группы
                    #40,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #01,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
BlockStand00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E4D0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #5D                                                         ; Height, число строк
                }
BlockStand01:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E92C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #05,                                                        ; WidthBytes, число пар в строке
                    #5D                                                         ; Height, число строк
                }
                assert $ == #04AA
                ; действие #0A, выход из блока в стойке
BlockExit:      FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
BlockExit00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E4D0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #5D                                                         ; Height, число строк
                }
                assert $ == #04BC
                ; действие #0B, блок в приседании с повтором второго шага
BlockDuck:      FFighterPoseHeader {
                    #02,                                                        ; FrameCount, число кадров группы
                    #40,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #01,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
BlockDuck00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #ECCE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #39                                                         ; Height, число строк
                }
BlockDuck01:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EF7A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #3C                                                         ; Height, число строк
                }
                assert $ == #04DC
                ; группа без указателя использует кадр приседания DuckResume00 и BlockDuck00
                ; при завершении единственного шага заголовок выбирает Idle
                ; группа не используется при выборе позы из исходной таблицы BAR
                ; при сохранных записях бойцов продвижение кадров также обходит этот диапазон
                ; в 1620 кадрах с исходным вводом обращений к обеим физическим копиям группы не было
                ; [область чтения шагов](../../../Docs/FighterAssets.md#область-шагов-при-произвольной-смене-действия)
                ; [наблюдение в кадровых циклах](../../../Docs/FighterAssets.md#группа-04dc-при-вводе-обоих-бойцов)
Group04DC:      FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
R04DC_00:       FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #ECCE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #39                                                         ; Height, число строк
                }
                assert $ == #04EE
                ; действие #0C, нижний удар рукой, исходная последовательность без перемещения позиции
LowPunch:       FFighterPoseHeader {
                    #02,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.PunchRecover                           ; NextAction, общий возврат после удара рукой
                }
LowPunch00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #57                                                         ; Height, число строк
                }
LowPunch01:     FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFE,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C570,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #52                                                         ; Height, число строк
                }
                assert $ == #050E
                ; действие #16, общий заключительный кадр ударов LowPunch и HighPunch перед Idle
PunchRecover:   FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
PunchRecover00: FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #57                                                         ; Height, число строк
                }
                assert $ == #0520
                ; действие #0D, верхний удар рукой, исходная последовательность без перемещения позиции
HighPunch:      FFighterPoseHeader {
                    #02,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.PunchRecover                           ; NextAction, общий возврат после удара рукой
                }
HighPunch00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #57                                                         ; Height, число строк
                }
HighPunch01:    FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFE,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CBD8,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
                assert $ == #0540
                ; действие #0E, нижний удар ногой, исходная последовательность без перемещения позиции
LowKick:        FFighterPoseHeader {
                    #05,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
LowKick00:      FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D290,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #04,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
LowKick01:      FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D558,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #50                                                         ; Height, число строк
                }
LowKick02:      FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DAF8,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #45                                                         ; Height, число строк
                }
LowKick03:      FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D558,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #50                                                         ; Height, число строк
                }
LowKick04:      FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D290,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #04,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
                assert $ == #058A
                ; действие #0F, верхний удар ногой, исходная последовательность без перемещения позиции
HighKick:       FFighterPoseHeader {
                    #05,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
HighKick00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D290,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #04,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
HighKick01:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D558,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #50                                                         ; Height, число строк
                }
HighKick02:     FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E05C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #55                                                         ; Height, число строк
                }
HighKick03:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D558,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #50                                                         ; Height, число строк
                }
HighKick04:     FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0001,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D290,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #04,                                                        ; WidthBytes, число пар в строке
                    #59                                                         ; Height, число строк
                }
                assert $ == #05D4
                ; действие #10, нижний удар ногой из приседания
DuckLowKick:    FFighterPoseHeader {
                    #03,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.DuckHold                               ; NextAction, код DuckHold при выключенном повторе
                }
DuckLowKick00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F24A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #30                                                         ; Height, число строк
                }
DuckLowKick01:  FFighterPoseStep {
                    #03,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F87A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #32                                                         ; Height, число строк
                }
DuckLowKick02:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F24A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #30                                                         ; Height, число строк
                }
                assert $ == #0602
                ; действие #11, верхний удар ногой из приседания
DuckHighKick:   FFighterPoseHeader {
                    #03,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.DuckHold                               ; NextAction, код DuckHold при выключенном повторе
                }
DuckHighKick00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F24A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #30                                                         ; Height, число строк
                }
DuckHighKick01: FFighterPoseStep {
                    #03,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F48A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
DuckHighKick02: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFF,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F24A,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #30                                                         ; Height, число строк
                }
                assert $ == #0630
                ; действие #13, удар рукой из приседания
DuckPunch:      FFighterPoseHeader {
                    #03,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.DuckHold                               ; NextAction, код DuckHold при выключенном повторе
                }
DuckPunch00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5A                                                         ; Height, число строк
                }
DuckPunch01:    FFighterPoseStep {
                    #03,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C4EC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #69                                                         ; Height, число строк
                }
DuckPunch02:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C000,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5A                                                         ; Height, число строк
                }
                assert $ == #065E
                ; действие #14, верхний удар ногой из выполняющегося шага назад
BackHighKick:   FFighterPoseHeader {
                    #04,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
BackHighKick00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E656,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #4D                                                         ; Height, число строк
                }
BackHighKick01: FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EA8C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #51                                                         ; Height, число строк
                }
BackHighKick02: FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #EF9C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #4D                                                         ; Height, число строк
                }
BackHighKick03: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F338,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #55                                                         ; Height, число строк
                }
                assert $ == #069A
                ; действие #15, нижний удар ногой из выполняющегося шага назад
BackLowKick:    FFighterPoseHeader {
                    #04,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
BackLowKick00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFD,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #C9D8,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #2A                                                         ; Height, число строк
                }
BackLowKick01:  FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFB,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CBD0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0C,                                                        ; WidthBytes, число пар в строке
                    #28                                                         ; Height, число строк
                }
BackLowKick02:  FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFF9,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #CF90,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #36                                                         ; Height, число строк
                }
BackLowKick03:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFD,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D284,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #4A                                                         ; Height, число строк
                }
                assert $ == #06D6
                ; действие #17, продолжение после PunchRecover по запросу нижнего удара рукой
ChainLow:       FFighterPoseHeader {
                    #03,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.ChainRecover                           ; NextAction, код ChainRecover при выключенном повторе
                }
ChainLow00:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D690,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
ChainLow01:     FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DBF0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
ChainLow02:     FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFE,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E1FC,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0B,                                                        ; WidthBytes, число пар в строке
                    #51                                                         ; Height, число строк
                }
                assert $ == #0704
                ; действие #1A, продолжение после PunchRecover по запросу верхнего удара рукой
ChainHigh:      FFighterPoseHeader {
                    #03,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.ChainRecover                           ; NextAction, код ChainRecover при выключенном повторе
                }
ChainHigh00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D690,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
ChainHigh01:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DBF0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
ChainHigh02:    FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFE,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E8F2,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #57                                                         ; Height, число строк
                }
                assert $ == #0732
                ; действие #18, общий заключительный кадр ChainLow и ChainHigh
ChainRecover:   FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
ChainRecover00: FFighterPoseStep {
                    #02,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #DBF0,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #09,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
                assert $ == #0744
                ; действие #19, переход от ChainRecover к LowPunch
ChainLowInit:   FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.LowPunch                               ; NextAction, код LowPunch при выключенном повторе
                }
ChainLowInit00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D690,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
                assert $ == #0756
                ; действие #1B, переход от ChainRecover к HighPunch
ChainHiInit:    FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.HighPunch                              ; NextAction, код HighPunch при выключенном повторе
                }
ChainHiInit00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #FFFF,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #03,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D690,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #08,                                                        ; WidthBytes, число пар в строке
                    #56                                                         ; Height, число строк
                }
                assert $ == #0768
                ; действие #1C, удар рукой в прыжке без горизонтального смещения
AirPunchUp:     FFighterPoseHeader {
                    #10,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirPunchUp00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
AirPunchUp01:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0010,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
AirPunchUp02:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0029,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp03:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp04:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0007,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp05:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp06:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0002,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp07:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0004,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp08:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp09:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFE,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp10:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp11:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF9,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp12:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp13:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp14:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchUp15:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCD,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #084C
                ; действие #1D, удар рукой в прыжке по направлению стороны
                ; при [переносе индекса](../../../Docs/FighterAssets.md#перенос-индекса-прыжка-в-удар) 16 из JumpUp в AirPunchUp этот заголовок задаёт задержку 12 и MoveX=0
AirPunchFwd:    FFighterPoseHeader {
                    #0C,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirPunchFwd00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd01:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd02:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd03:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd04:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd05:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd06:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd07:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd08:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd09:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd10:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchFwd11:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #08F8
                ; действие #1E, удар рукой в прыжке против направления стороны
                ; при переходе из JumpFwd в AirPunchFwd с индексом 12 отсюда читаются задержка 12 и MoveX=0
AirPunchBack:   FFighterPoseHeader {
                    #0C,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirPunchBack00: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack01: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack02: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack03: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack04: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack05: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack06: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack07: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack08: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack09: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack10: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFA,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FBFE,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0D,                                                        ; WidthBytes, число пар в строке
                    #23                                                         ; Height, число строк
                }
AirPunchBack11: FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #09A4
                ; действие #1F, удар ногой в прыжке без горизонтального смещения
                ; при переходе из JumpBack в AirPunchBack с индексом 12 отсюда читаются задержка 16 и MoveX=0
AirKickUp:      FFighterPoseHeader {
                    #10,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirKickUp00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
AirKickUp01:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0010,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #D83C,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #07,                                                        ; WidthBytes, число пар в строке
                    #5E                                                         ; Height, число строк
                }
AirKickUp02:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0029,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp03:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp04:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0007,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp05:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0008,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp06:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0002,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp07:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0004,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp08:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp09:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFFE,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp10:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp11:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF9,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp12:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp13:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp14:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFC,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0008,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F734,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #38                                                         ; Height, число строк
                }
AirKickUp15:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCD,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #0A88
                ; действие #20, удар ногой в прыжке по направлению стороны
                ; при переходе из JumpUp в AirKickUp с индексом 16 отсюда читаются задержка 12 и MoveX=0
AirKickFwd:     FFighterPoseHeader {
                    #0C,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirKickFwd00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd01:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd02:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd03:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd04:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd05:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd06:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd07:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd08:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd09:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd10:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0001,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickFwd11:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #0B34
                ; действие #21, удар ногой в прыжке против направления стороны
                ; при переходе из JumpFwd в AirKickFwd с индексом 12 отсюда читаются задержка 12 и MoveX=0
AirKickBack:    FFighterPoseHeader {
                    #0C,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
AirKickBack00:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0035,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack01:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack02:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000F,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack03:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #000D,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack04:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0009,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack05:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack06:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF7,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack07:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF8,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack08:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFEC,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack09:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF1,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack10:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #FFFF,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFF6,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFD,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #01,                                                        ; BankIndex, индекс файла BD0..BD3
                    #FB94,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #0A,                                                        ; WidthBytes, число пар в строке
                    #2D                                                         ; Height, число строк
                }
AirKickBack11:  FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #FFCB,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #00,                                                        ; BankIndex, индекс файла BD0..BD3
                    #E170,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #48                                                         ; Height, число строк
                }
                assert $ == #0BE0
                ; действие #22, начальный кадр немедленного разворота
                ; при переходе из JumpBack в AirKickBack с индексом 12 отсюда читаются задержка 1 и MoveX=0
TurnBegin:      FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.TurnFinish                             ; NextAction, код TurnFinish при выключенном повторе
                }
TurnBegin00:    FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F888,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
                assert $ == #0BF2
                ; действие #23, заключительный кадр с переключением стороны при подключении
TurnFinish:     FFighterPoseHeader {
                    #01,                                                        ; FrameCount, число кадров группы
                    #00,                                                        ; RepeatFlags, флаг, бит 6 задаёт повтор с RepeatIndex, ноль выбирает NextAction
                    #00,                                                        ; RepeatIndex, индекс кадра после окончания группы при повторе
                    ArchiveFighterAction.Idle                                   ; NextAction, код Idle при выключенном повторе
                }
TurnFinish00:   FFighterPoseStep {
                    #01,                                                        ; Ticks, задержка до продвижения кадра
                    #0000,                                                      ; MoveX, приращение горизонтальной позиции с учётом стороны
                    #0000,                                                      ; MoveY, приращение вертикальной позиции по модулю 256
                    #FFFE,                                                      ; DrawX, смещение рисунка по горизонтали относительно новой позиции
                    #0000,                                                      ; DrawY, смещение рисунка по вертикали относительно новой позиции
                    #02,                                                        ; BankIndex, индекс файла BD0..BD3
                    #F888,                                                      ; SpriteAddress, адрес пары маски и пикселей в окне C000
                    #06,                                                        ; WidthBytes, число пар в строке
                    #58                                                         ; Height, число строк
                }
                assert $ == #0C04
                endmodule
