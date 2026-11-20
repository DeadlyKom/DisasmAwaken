"""Публикация полного DE10, исходные размещения и наложение шаблона сохранены."""
import ControlsParameterTablesFacts as facts
from ClassifyControlsTextDisplay import main


if __name__=='__main__':
    main(facts,'ControlsParameterTables','ControlsParameterTables',(
        ('SeedFirst',0x9BC1,'первое слово зерна из существующего контекста'),
        ('SeedSecond',0x9BC3,'второе слово зерна из существующего контекста'),
        ('StepControl',0x9BC5,'управляющий байт числа шагов генератора'),
        ('SeedIndex',0x688B,'число широких векторов, BuildParameterTables задаёт свёртку 0..6, операнд LD A по 688A'),
        ('Parameters',0x9BA4,'пятнадцать последовательных вычисляемых байтов'),
        ('ClassLimits',0x7B97,'первый из девяти операндов CP выбора класса ScheduleSpawn, шаг шесть'),
    ))
