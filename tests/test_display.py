import io,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
import runner
class EnglishOutput(unittest.TestCase):
 def test_original_path(self):
  with patch.object(runner,'en',True):
   for sample in [r'X:\Карта с пробелами\Установка',r'Y:\Запуск\Журнал']:
    terminal,log=io.StringIO(),io.StringIO()
    runner.Output(terminal,log).write(sample)
    self.assertEqual(terminal.getvalue(),sample)
    self.assertIn(sample,log.getvalue())
 def test_card_prompt(self):
  with patch.object(runner,'en',True):
   out=io.StringIO()
   runner.Output(out,io.StringIO()).write('Будут удалены Linux и ВСЕ файлы microSD 29.43 ГиБ, CID ...12345678. Карта станет FAT32. Данные Android сохранятся.')
   for s in ('Erase Linux','FAT32','29.43','12345678'):self.assertIn(s,out.getvalue())
