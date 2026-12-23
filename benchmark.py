"""Reproducible retrieval smoke test on fictional lines, not a hiring benchmark."""
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

from engine import analyze

# Two tasks per example: select the exact target line, or abstain if absent.
# Each row gives a job requirement followed by the expected line, if any.
EXPERIENCE = [
    "Built REST APIs for parcel tracking using Python.",
    "Designed mobile workflows with Java for Android.",
    "Implemented a matching engine in C++17.",
    "Deployed background workers on K8s.",
    "Migrated an inventory database to Postgres.",
    "Implemented a search interface with JS.",
    "Trained a fraud classifier using sklearn.",
    "Improved query latency by tuning SQL indexes.",
    "Set up alerts in Amazon Web Services.",
    "Wrote integration tests for the checkout API.",
    "Created accessible design prototypes in Figma.",
    "Documented onboarding for the customer support team.",
]
CASES = [
    ("Develop RESTful APIs using Python.", 0),
    ("Build Android apps with Java.", 1),
    ("Work in C++.", 2),
    ("Operate Kubernetes.", 3),
    ("Administer PostgreSQL.", 4),
    ("Design interfaces in JavaScript.", 5),
    ("Evaluate machine learning models with scikit-learn.", 6),
    ("Tune SQL indexes.", 7),
    ("Manage AWS infrastructure.", 8),
    ("Automate integration testing.", 9),
    ("Design prototypes using Figma.", 10),
    ("Document onboarding for customer support.", 11),
    ("Build the product with C#.", None),
    ("Develop mobile workflows using Swift.", None),
    ("Maintain MySQL indexes.", None),
    ("Deploy workers on Azure.", None),
]


def run():
    # Apply the old vectorizer to individual lines for a comparable retrieval task.
    queries = [job for job, _ in CASES]
    docs = EXPERIENCE + queries
    v = TfidfVectorizer(stop_words="english").fit_transform(docs)
    similarities = linear_kernel(v[len(EXPERIENCE):], v[:len(EXPERIENCE)])
    rows = analyze("\n".join(EXPERIENCE), "\n".join(queries))["requirements"]
    by_job = {r["job"]: r["evidence"] for r in rows}
    pairs = []
    for (job, target), sim in zip(CASES, similarities):
        expected = "" if target is None else EXPERIENCE[target]
        baseline = EXPERIENCE[sim.argmax()] if sim.max() >= .105 else ""
        chosen = by_job[job]
        pairs.append((baseline == expected, chosen == expected))
        print(f"{'hit' if baseline == expected else 'miss':5}  "
              f"{'hit' if chosen == expected else 'miss':5}  {job}")
    first, second = map(sum, zip(*pairs))
    print(f"Word TF-IDF: {first}/{len(CASES)} | Matchlens: {second}/{len(CASES)}")
    print("Illustrative examples only. They do not measure real-world screening accuracy.")


if __name__ == "__main__":
    run()
