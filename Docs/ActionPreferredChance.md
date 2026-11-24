# Продолжение выбора после потока 2

[CheckPreferredRandomWord](../Source/Action/CheckPreferredRandomWord.asm), F527..F534,
принимает младший байт нового слова в L и проверяет условия выбора PLAYER, индекс #1A.
[Полный алгоритм, контракт и проверка](ActionPreferredRecord.md).

При прямом входе R не читается и NextRandomWord2 не вызывается. Условия
состоят из L<#28 и полного полицейского StatusCode>=#50. При их выполнении
A получает существующий ActionRecordIndexConst.PlayerIndex. При отказе
исполняется обычный поиск опоры по классам 0, 7 и 5. Только внешний
UpdatePreferredClass18.Entry добавляет предварительную проверку R
и генерацию нового слова, эта оговорка не переносится на прямой вход.

[Фактическая передача связи к PLAYER](ActionPreferredRecord.md#код-1a-и-связь-с-player).
