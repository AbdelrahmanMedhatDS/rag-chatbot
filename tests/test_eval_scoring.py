import unittest

from eval.scoring import read_judge_result, score_evidence


class EvaluationScoringChecks(unittest.TestCase):
    def test_same_article_in_the_wrong_instrument_does_not_count(self):
        sources = [
            {"citation_number": 1, "metadata": {"article": "32", "evidence_id": "civil:32"}},
            {"citation_number": 2, "metadata": {"article": "32", "evidence_id": "aviation:32"}},
            {"citation_number": 3, "metadata": {"article": "20-bis", "evidence_id": "aviation:20-bis"}},
        ]
        scores = score_evidence("Claim [١] [2] [۹].", sources, ["aviation:32", "aviation:20-bis"])
        self.assertEqual(scores["recall_at_5"], 1)
        self.assertEqual(scores["reciprocal_rank"], 0.5)
        self.assertEqual(scores["citation_precision"], 1 / 3)
        self.assertEqual(scores["citation_recall"], 0.5)
        self.assertEqual(scores["invalid_citation_numbers"], [9])

    def test_no_gold_evidence_leaves_retrieval_scores_empty(self):
        scores = score_evidence("", [], [])
        self.assertIsNone(scores["recall_at_5"])
        self.assertIsNone(scores["citation_recall"])

    def test_judge_requires_actual_booleans(self):
        value = '{"correct": true, "grounded": false, "cites_evidence": true, "abstained": false}'
        self.assertTrue(read_judge_result(value)["correct"])
        with self.assertRaises(ValueError):
            read_judge_result(value.replace("true", '"true"'))
        with self.assertRaises(ValueError):
            read_judge_result('{"correct": true}')
