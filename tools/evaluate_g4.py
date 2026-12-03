"""Fixed-denominator corpus; test doubles never count as real delivery or model quality."""
import json
import os
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


class Results(unittest.TextTestResult):
    outcomes = None

    def startTestRun(self):
        super().startTestRun()
        self.outcomes = {}

    def addSuccess(self, test):
        super().addSuccess(test)
        self.outcomes.setdefault(test.id(), "PASS")

    def addFailure(self, test, err):
        super().addFailure(test, err)
        self.outcomes[test.id()] = "FAIL"

    def addError(self, test, err):
        super().addError(test, err)
        self.outcomes[test.id()] = "FAIL"

    def addSubTest(self, test, subtest, err):
        super().addSubTest(test, subtest, err)
        if err is not None:
            self.outcomes[test.id()] = "FAIL"

    def addSkip(self, test, reason):
        super().addSkip(test, reason)
        self.outcomes[test.id()] = "NOT_RUN"


def main():
    corpus = json.loads((ROOT / "tests/g4/corpus.json").read_text())
    cases = corpus["cases"]
    refs = [c["automated_test"] for c in cases if c["automated_test"]]
    if len(cases) != 100 or len({c["id"] for c in cases}) != 100 or len(set(refs)) != len(refs):
        raise SystemExit("Invalid fixed corpus")
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests/g4"))
    result = unittest.TextTestRunner(verbosity=2, resultclass=Results).run(suite)
    for case in cases:
        case["status"] = result.outcomes.get(case["automated_test"], "NOT_RUN")
    report = {
        "schema": 1, "source": os.getenv("G4_SOURCE_SHA", "local-uncommitted"),
        "corpus_version": corpus["version"], "denominator": len(cases),
        "passed": sum(c["status"] == "PASS" for c in cases),
        "failed": sum(c["status"] == "FAIL" for c in cases),
        "not_run": sum(c["status"] == "NOT_RUN" for c in cases),
        "runner_status": "PASS" if result.wasSuccessful() else "FAIL",
        "runner_errors": len(result.errors), "runner_failures": len(result.failures),
        "tests_run": result.testsRun,
        "model_quality_percent": None, "production_gate": "NOT_RUN",
        "cases": cases,
    }
    out = ROOT / "test-results/g4-evaluation.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}))
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
