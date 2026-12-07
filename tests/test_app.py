import unittest
import tests  # Настраивает автономный режим при discovery без -t .
from pathlib import Path
from streamlit.testing.v1 import AppTest


class TestInterface(unittest.TestCase):
    def test_offline_result_and_metrics(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=40)
        app.run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == "Проверить").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any("INCONCLUSIVE" in w.value for w in app.warning))
        app.slider[0].set_value(1)
        next(b for b in app.button if b.label == "Запустить бенчмарк").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(next(m.value for m in app.metric if m.label == "Нужный материал найден"), "100.0%")
