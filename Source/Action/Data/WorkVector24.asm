                module ActionWorkVector
                ; документация [координаты станции и вычитание](../../../Docs/ActionSubtractWorkVector.md)
                assert $ == #9B78
Value:          FActionWorkVector24 {
                    {                                                           ; Component0, координата X станции, авторская SSX
                        #0000,                                                  ; LowWord, исходные разряды 15..0
                        #00                                                     ; High, исходные разряды 23..16 со знаком в бите 7
                    },
                    {                                                           ; Component1, координата Y станции, авторская SSY
                        #0000,                                                  ; LowWord, исходные разряды 15..0
                        #00                                                     ; High, исходные разряды 23..16 со знаком в бите 7
                    },
                    {                                                           ; Component2, координата Z станции, авторская SSZ
                        #F7FF,                                                  ; LowWord, исходные разряды 15..0
                        #FF                                                     ; High, исходные разряды 23..16 со знаком в бите 7
                    }
                }
                assert $ == #9B81
                endmodule
