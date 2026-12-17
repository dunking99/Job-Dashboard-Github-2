import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import apply  # noqa: E402

pick = lambda answer, options: apply.best_option(answer, options)[0]


class Match(unittest.TestCase):
    def test_same_meaning(self):
        self.assertEqual(pick("Male", ["Woman", "Man"]), "Man")
        self.assertEqual(pick("Prefer not to say", ["Yes", "I don't wish to answer"]), "I don't wish to answer")
        self.assertEqual(pick("Heterosexual", ["Gay", "Heterosexual / straight"]), "Heterosexual / straight")
        self.assertEqual(pick("No", ["Yes, I have a disability", "No, I do not have a disability"]), "No, I do not have a disability")
        self.assertEqual(pick("White British", ["White / Caucasian", "Asian"]), "White / Caucasian")
        self.assertEqual(pick("White British", ["White Irish", "White - British"]), "White - British")

    def test_leaves_blank_when_unsure(self):
        self.assertIsNone(pick("White", ["White British", "White Irish"]))
        self.assertIsNone(pick("Asian", ["Indian", "Chinese"]))
        self.assertIsNone(pick("Male", ["Cisgender man", "Transgender man"]))
        self.assertIsNone(pick("No", ["No, I am a UK citizen", "Yes"]))
        self.assertIsNone(pick("No", ["No, never", "No, not currently"]))
        self.assertIsNone(pick("Male", ["Female", "Other"]))
        self.assertIsNone(pick("No", ["Yes", "No, I currently require sponsorship"]))
        self.assertIsNone(pick("No", ["Yes", "No, but I have had a disability"]))

    def test_questions_recognised(self):
        self.assertEqual(apply.profile_key("Race"), "ethnicity")
        self.assertEqual(apply.profile_key("What is your gender identity?"), "gender")
        self.assertIsNone(apply.profile_key("Do you identify as transgender?"))


if __name__ == "__main__":
    unittest.main()
