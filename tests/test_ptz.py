import unittest

from pytenda.client import RpcError
from pytenda.ptz import CODES, nudge


class FakeSession:
    def __init__(self, ok=True):
        self.ok = ok
        self.calls = []

    def call(self, method, params=None, name=None, allow_write=False):
        self.calls.append((method, params, allow_write))
        return {"result": True if self.ok else False}


class PtzTest(unittest.TestCase):
    def test_nudge_starts_then_stops_same_code(self):
        s = FakeSession()
        nudge(s, "Left", 0.0, 4)
        methods = [m for m, _, _ in s.calls]
        self.assertEqual(methods, ["ptz.start", "ptz.stop"])
        self.assertEqual(s.calls[0][1],
                         {"channel": 0, "code": "Left", "arg1": 0, "arg2": 4, "arg3": 0})
        self.assertEqual(s.calls[1][1]["code"], "Left")
        self.assertTrue(all(allow for _, _, allow in s.calls))  # writes allowed

    def test_all_codes_accepted(self):
        for code in CODES:
            nudge(FakeSession(), code, 0.0, 2)

    def test_unknown_code_rejected_before_moving(self):
        s = FakeSession()
        with self.assertRaises(ValueError):
            nudge(s, "Diagonal", 0.0, 4)
        self.assertEqual(s.calls, [])  # nothing sent

    def test_failed_start_raises(self):
        with self.assertRaises(RpcError):
            nudge(FakeSession(ok=False), "Up", 0.0, 4)

    def test_lost_answer_to_start_still_stops(self):
        class LosesStart(FakeSession):
            def call(self, method, *args, **kwargs):
                answer = super().call(method, *args, **kwargs)
                if method == "ptz.start":
                    raise TimeoutError  # the camera moves, only the answer is missing
                return answer
        s = LosesStart()
        with self.assertRaises(TimeoutError):
            nudge(s, "Up", 0.0, 4)
        self.assertEqual(s.calls[-1][0], "ptz.stop")


if __name__ == "__main__":
    unittest.main()
