                ; Документация [списки ключей карты](../../../Docs/StoredMapPoints.md)
                module StoredMapPointsA
                assert $ == #990A
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point00:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point01:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point02:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point03:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point04:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point05:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point06:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point07:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point08:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point09:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; ограничитель не является пятибайтовой записью
EndByte:        db #80
                assert $ == #993D
                endmodule

                module StoredMapPointsB
                assert $ == #993D
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point00:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point01:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point02:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point03:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point04:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point05:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point06:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point07:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point08:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; исходная пустая запись, FirstWord, SecondWord и Variant сохранены без нормализации
Point09:        FStoredMapPoint { #FFFF, #FFFF, #FF }
                ; ограничитель не является пятибайтовой записью
EndByte:        db #80
                assert $ == #9970
                endmodule

