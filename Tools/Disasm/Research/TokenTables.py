"""Физические записи известных таблиц токенов LANG.C, без интерпретации неизвестных полей."""

from collections import Counter

BEGIN = 0x935
END = 0xA67
PATH = "Source/Text/Data/TokenBindings.asm"
# Смещения даны внутри LANG. Каждая строка задаёт отдельное окно поиска FindToken.
# Порядок свойств совпадает с физическим порядком трёхбайтовых записей.
WINDOWS = (
    (0x935, 'Commands', 'CommandCount', (), ('SkipLine',)),
    (0x962, 'Operators', 'OperatorCount', (), ('EmitOperator',)),
    (0x983, 'Fields', 'ReaderCount', (), ('DispatchReadField',)),
    (0x9EF, 'ShipStock', 'ShipStockCount', ('Threshold', 'Neighbor'), ('ReadEquipmentQuantity',)),
    (0x9F5, 'SkimmerStock', 'SkimStockCount', ('Threshold', 'Neighbor'), ('ReadSecondQuantity',)),
    (0x9FB, 'ShipGear', 'ShipGearCount', ('Price', 'Weight', 'MissingType', 'Limit'),
     ('CheckEquipmentThreshold',)),
    (0xA07, 'SkimmerGear', 'SkimGearCount', ('Price', 'Weight', 'MissingType', 'Limit'),
     ('CheckSecondEntryThreshold',)),
    (0xA13, 'Cargo', 'CargoCount', ('Price',), ('ReadCargoField',)),
    (0xA16, 'Market', 'MarketCount', ('Price', 'LegalSale', 'Load'), ('ReadMarketField',)),
    (0xA1F, 'Ships', 'ShipCount', ('Price', 'Capacity', 'SaleField'),
     ('ReadSelectedPrimaryFields', 'ReadBank4PrimaryFields')),
    (0xA28, 'KeyParts', 'KeyPartCount', ('Major', 'Minor', 'KeySize'), ('ReadCurrentKeyParams', 'ReadOtherKeyParams')),
    (0xA31, 'KeyCodes', 'KeyCodeCount', ('Fingerprint', 'Region'), ('ReadCurrentKeyCodes', 'ReadOtherKeyCodes')),
    (0xA37, 'Skimmers', 'SkimmerCount', ('Price', 'LoadAddend'),
     ('ReadSelectedSecondaryFields', 'ReadBank4SecondaryFields')),
    (0xA3D, 'Writers', 'WriterCount', ('WordC', 'ByteU', 'Cargo', 'Market', 'ShipStock', 'SkimmerStock', 'ByteJ'),
     ('DispatchWriteField',)),
    (0xA52, 'Unary', 'UnaryCount', ('Resource', 'ModeP', 'ModeV', 'ModeM', 'ModeE', 'SelectShip', 'SelectSkimmer'),
     ('DispatchUnaryField',)),
)
GROUPS = tuple((begin, following[0], group)
               for (begin, group, *_), following in zip(WINDOWS, (*WINDOWS[1:], (END,)), strict=True))
PUNCTUATION = {"?": "Question", ":": "Colon", "{": "OpenBrace", "}": "CloseBrace",
               "@": "At", "+": "Plus", "-": "Minus", "=": "Equal", ",": "Comma",
               "^": "Caret", "#": "Hash", "*": "Multiply", "<": "Less", ">": "Greater",
               "[": "NotGreater", "]": "NotLess", "&": "And", "!": "Or", "(": "OpenParen"}


def render(data, names):
    lines = [" " * 16 + "module ScriptTokens",
             " " * 16 + "; документация [торговый язык](../../../Docs/ScriptLanguage.md)",
             " " * 16 + "; физические записи FScriptToken, исходный диапазон #C935..#CA66",
             " " * 16 + "; подтаблицы разделены по фактическим входам и границам поиска FindToken",
             " " * 16 + "assert $ == #C935"]
    records = []
    for (begin, end, group), (_, _, counter, labels, _) in zip(GROUPS, WINDOWS, strict=True):
        lines += ["", " " * 16 + "module " + group]
        counts = Counter()
        for offset in range(begin, end, 3):
            token = data[offset]
            target = int.from_bytes(data[offset + 1:offset + 3], "little")
            handler = names["Text", target]
            char = chr(token)
            label = ("Digit" + char if char.isdigit() else "Upper" + char if char.isupper()
                     else "Lower" + char.upper() if char.islower() else PUNCTUATION[char])
            counts[label] += 1
            if counts[label] > 1:
                label += str(counts[label])
            if labels:
                label = labels[(offset-begin)//3]
            if len(label) > 14:
                raise ValueError("Длинная метка токена")
            lines += [(label + ":").ljust(16) + "FScriptToken {",
                      (" " * 20 + f"#{token:02X},").ljust(80) + "; Symbol, исходный ASCII-код",
                      (" " * 20 + handler).ljust(80) + "; Handler, адрес из исходной записи",
                      " " * 16 + "}"]
            records.append({"offset": offset, "symbol": token, "handler": target,
                            "symbol_name": "ScriptTokens." + group + "." + label})
        first = records[-((end-begin)//3)]['symbol_name'].split('.')[-1]
        lines.append(" " * 16 + f"assert $ == {first} + ScriptConst.{counter} * FScriptToken")
        lines.append(" " * 16 + "endmodule")
    lines += [" " * 16 + "assert $ == #CA67", " " * 16 + "endmodule"]
    return "\n".join(lines) + "\n", records
