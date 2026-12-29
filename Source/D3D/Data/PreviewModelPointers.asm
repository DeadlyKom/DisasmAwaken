                module PreviewModelPointers
                ; документация [подготовка и обход объектов](../../../Docs/PreviewQueueBuild.md)
                assert $ == #D000
                ; -----------------------------------------
                ; исходная физическая запись Dominion
Dominion:       FPreviewModelPointers {
                    PreviewModelDominion.Header,                                ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelDominion.Header                                 ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Sofist
Sofist:         FPreviewModelPointers {
                    PreviewModelSofist.Header,                                  ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelSofist.Header                                   ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Memfis
Memfis:         FPreviewModelPointers {
                    PreviewModelMemfis.Header,                                  ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelMemfis.Header                                   ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Firs
Firs:           FPreviewModelPointers {
                    PreviewModelFirs.Header,                                    ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelFirs.Header                                     ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Orsan
Orsan:          FPreviewModelPointers {
                    PreviewModelOrsan.Header,                                   ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelOrsan.Header                                    ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Baros
Baros:          FPreviewModelPointers {
                    PreviewModelBaros.Header,                                   ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelBaros.Header                                    ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; обе проекции Карэна используют геометрию Доминиона, цена и описание выбираются отдельно
Karen:          FPreviewModelPointers {
                    PreviewModelDominion.Header,                                ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelDominion.Header                                 ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Fervest
Fervest:        FPreviewModelPointers {
                    PreviewModelFervest.Header,                                 ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelFervest.Header                                  ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Kridon
Kridon:         FPreviewModelPointers {
                    PreviewModelKridon.Header,                                  ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelKridon.Header                                   ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Protos
Protos:         FPreviewModelPointers {
                    PreviewModelProtos.Header,                                  ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelProtos.Header                                   ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                ; -----------------------------------------
                ; исходная физическая запись Algol
Algol:          FPreviewModelPointers {
                    PreviewModelAlgol.Header,                                   ; BasePointer, указатель модели при старшем байте третьего результата 31..127
                    PreviewModelAlgol.Header                                    ; AlternatePtr, соседний указатель модели при старшем байте третьего результата 0..30
                }
                assert $ == #D02C
                endmodule
