import unittest

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'app'))
from brain_rare_pairs import rare_pairs as propose


def rec(rid, title, content="", project="p1", tags=()):
    return {"id": rid, "project_id": project, "title": title, "content": content,
            "tags": list(tags), "kind": "note"}


def run(records, **kwargs):
    return list(propose(records, **kwargs))


def by_source(rows):  # source_id -> its ordered results
    return {s: [r for r in rows if r["source_id"] == s] for s in dict.fromkeys(r["source_id"] for r in rows)}


FIXTURE = [  # the reviewed-skill-plan pair plus same- and cross-project hard negatives
    rec("a1", "Verify the reviewed skill plan across both apps", project="desktop", tags=["docs", "review"]),
    rec("b1", "The voice client can carry an explicit reviewed skill plan", project="voice"),
    rec("a2", "Accepted review", "Accepted review: Task: verify both apps. Review evidence: tests passed",
        project="desktop", tags=["docs"]),
    rec("b2", "Voice client reconnect backoff", project="voice"),
    rec("c1", "Plan the storage budget", project="infra", tags=["docs", "review"]),
]
CORPUS = [  # d2 duplicates d1 in another project; d3 is related; d4 is unrelated
    rec("d1", "Brain recall compound identifiers", "Split brain_recall tokens into components."),
    rec("d2", "Brain recall compound identifiers", "Split brain_recall tokens into components.", "p2"),
    rec("d3", "Brain recall latency", "Cache brain_recall components per session."),
    rec("d4", "Storage budget pruning", "Prune old snapshots weekly."),
]


class ProposeTests(unittest.TestCase):
    def test_small_corpora(self):
        self.assertEqual(run([]), [])
        self.assertEqual(run([rec("a", "Relay bridge reconnect backoff")]), [])
        pair = run([rec("a", "Relay bridge reconnect backoff"), rec("b", "Relay bridge reconnect backoff")])
        self.assertEqual([(r["source_id"], r["target_id"], r["kind"]) for r in pair],
                         [("a", "b", "duplicate"), ("b", "a", "duplicate")])

    def test_fixture_pair_surfaces_across_projects(self):
        out = by_source(run(FIXTURE))
        (hit,) = out["a1"]
        self.assertEqual((hit["target_id"], hit["signals"], hit["kind"]), ("b1", ["skill plan"], "candidate"))
        self.assertEqual([r["target_id"] for r in out["b1"]], ["a1", "b2"])

    def test_hard_negatives(self):
        out = by_source(run(FIXTURE))
        # a2 shares only boilerplate, stopwords, generic tags and one word; c1 one word across projects
        self.assertNotIn("a2", out)
        self.assertNotIn("c1", out)
        self.assertFalse({r["target_id"] for rows in out.values() for r in rows} & {"a2", "c1"})

    def test_rare_identifier_retrieval_ignores_frequent_terms(self):
        fillers = [rec(f"f{k:02d}", f"Pipeline stage {k}", f"Owner team{k} watches shard{k}.") for k in range(40)]
        pair = [rec("r1", "Quota admission retries", "Call quota_admission_check in the pipeline stage."),
                rec("r2", "Relay throttling", "The relay calls quotaAdmissionCheck per pipeline stage.", "p2")]
        out = run(fillers + pair)
        self.assertEqual([(r["source_id"], r["target_id"]) for r in out], [("r1", "r2"), ("r2", "r1")])
        self.assertEqual(out[0]["score"], out[1]["score"])
        self.assertEqual(out[0]["signals"][0], "quota admission check")
        self.assertNotIn("pipeline stage", out[0]["signals"])

    def test_duplicates_and_cross_project_bar(self):
        out = by_source(run(CORPUS))
        self.assertEqual([(r["target_id"], r["kind"]) for r in out["d1"]],
                         [("d2", "duplicate"), ("d3", "candidate")])
        self.assertEqual(out["d1"][0]["score"], 1.0)
        self.assertEqual([r["target_id"] for r in out["d2"]], ["d1"])  # d3 misses the cross-project bar
        self.assertEqual([r["target_id"] for r in out["d3"]], ["d1"])
        self.assertNotIn("d4", out)

    def test_repeated_tokens_are_bounded(self):
        out = run([rec("x1", "Backoff jitter", "jitter " * 50000), rec("x2", "Backoff jitter", "jitter")])
        self.assertEqual([(r["source_id"], r["kind"]) for r in out], [("x1", "duplicate"), ("x2", "duplicate")])

    def test_order_bounds_and_schema(self):
        out = run(CORPUS)
        for r in out:
            self.assertEqual(set(r), {"source_id", "target_id", "score", "signals", "kind"})
            self.assertNotEqual(r["source_id"], r["target_id"])
            self.assertTrue(isinstance(r["score"], float) and 0.0 <= r["score"] <= 1.0)
            self.assertTrue(1 <= len(r["signals"]) <= 4)
        for rows in by_source(out).values():
            scores = [r["score"] for r in rows]
            self.assertEqual(scores, sorted(scores, reverse=True))
        self.assertEqual(by_source(run(CORPUS[::-1])), by_source(out))  # input order is irrelevant
        self.assertEqual([r["target_id"] for r in run(CORPUS, limit=1) if r["source_id"] == "d1"], ["d2"])
        self.assertEqual(run(CORPUS, limit=0), [])
        self.assertRaises(ValueError, propose, CORPUS, limit=-1)
        self.assertRaises(ValueError, propose, CORPUS + CORPUS[:1])


if __name__ == "__main__":
    unittest.main()
