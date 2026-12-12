import unittest
from importlib.util import find_spec
from pathlib import Path


@unittest.skipUnless(find_spec("streamlit"), "Streamlit 설치 시 실행")
class Interface(unittest.TestCase):
    def app(self):
        from streamlit.testing.v1 import AppTest

        return AppTest.from_file(
            str(Path(__file__).resolve().parents[1] / "app.py"), default_timeout=20
        ).run()

    def test_demo_and_reset(self):
        app = self.app()
        self.assertFalse(app.exception)
        app.sidebar.selectbox[0].select("가상 예시").run()
        self.assertEqual(len(app.multiselect[0].value), 3)
        app.checkbox[0].check().run()
        self.assertTrue(app.checkbox[0].value)
        app.sidebar.button[0].click().run()
        self.assertFalse(app.checkbox[0].value)
        self.assertFalse(app.exception)

    def test_lca_and_no_result(self):
        app = self.app()
        app.sidebar.radio[0].set_value("lca").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")), 3)
        app.text_input[0].input("없는항목").run()
        self.assertTrue(app.warning)
        self.assertEqual(len(app.get("download_button")), 1)
        app.text_input[0].input("Engineer").run()
        self.assertFalse(app.warning)
        self.assertFalse(app.exception)
