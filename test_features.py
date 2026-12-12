import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import bot
class Features(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();bot.DB=str(Path(self.tmp.name)/'test.db');bot.ADMINS.add(1);bot.init();bot.write('INSERT INTO users(id,name) VALUES(?,?)',2,'buyer');bot.write('INSERT INTO categories(name) VALUES(?)','Keys');bot.write('INSERT INTO products(cat,title,description,price) VALUES(1,?,?,100)','License','Digital license');bot.write('INSERT INTO stock(product,code) VALUES(1,?)','TEST-ONLY')
 def tearDown(self):self.tmp.cleanup()
 def test_schema_and_migration(self):
  bot.init();self.assertEqual(bot.available(1),1)
  self.assertTrue(bot.rows("SELECT name FROM sqlite_master WHERE name='promos'"))
 def test_discount_and_limit(self):
  bot.write('INSERT INTO promos VALUES(?,?,?,1)','TEST',25,1);bot.save('userpromo:2','TEST')
  with patch('urllib.request.urlopen',side_effect=RuntimeError('offline')):
   with self.assertRaises(RuntimeError):bot.invoice(2,1,1)
  self.assertEqual(bot.rows('SELECT total FROM orders')[0]['total'],75);self.assertEqual(bot.available(1),0)
 def test_maintenance(self):
  bot.save('maintenance','1')
  with self.assertRaises(ValueError):bot.invoice(2,1,1)
 def test_review_ownership(self):
  with self.assertRaises(ValueError):bot.input_state(2,'review:unknown','text')
 def test_no_staff_escalation(self):
  bot.input_state(2,'staff','2 | manager');self.assertFalse(bot.rows('SELECT * FROM staff'))
if __name__=='__main__':unittest.main()
