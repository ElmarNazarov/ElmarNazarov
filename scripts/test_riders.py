import unittest

from riders import collect, parse


def issue(number, login, title, **extra):
    return {"number": number, "user": {"login": login}, "title": title, **extra}


class Riders(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse("ride: racer"), "racer")
        self.assertEqual(parse("Ride:CUB "), "cub")
        self.assertEqual(parse("ride: <script>"), "")
        self.assertIsNone(parse("A bug in the ride: racer"))
        self.assertIsNone(parse(None))

    def test_last_ride_wins_and_owner_stays(self):
        got = collect([issue(5, "Ann", "ride: truck"), issue(2, "ann", "ride: racer"), issue(3, "bob", "ride: hover")], "Elmar")
        self.assertEqual([(p["user"], p["kind"]) for p in got], [("Elmar", "cub"), ("bob", "hover"), ("Ann", "truck")])

    def test_foreign_input_is_ignored(self):
        bad = [issue(1, "x", "ride: tank"), issue(2, "dependabot[bot]", "ride: racer"), issue(3, "y", "ride: racer", pull_request={}),
               {"number": 4, "user": None, "title": "ride: racer"}, issue(5, '"/><script>', "ride: racer")]
        self.assertEqual(len(collect(bad, "Elmar")), 1)


if __name__ == "__main__":
    unittest.main()
