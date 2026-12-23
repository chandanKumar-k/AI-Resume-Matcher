"""Layout-aware resume evidence, conservative hints and line-level feedback."""
import re
from collections import Counter

SECTIONS = re.compile(
    r"^(?:profile|summary|professional summary|objective|education|work history|"
    r"(?:technical |core |key |professional )?skills|(?:selected |technical |personal |academic |key )?projects?|"
    r"(?:professional |work |relevant |internship )?experience|internships?|achievements|"
    r"certificat(?:es|ions)(?: and workshops)?|hackathons(?: and achievements)?|awards|languages|interests)$", re.I)
BULLET = re.compile(r"^(?:[•●▪◦‣➢◆*–-]|\d{1,2}[.)])\s*")
METRIC = re.compile(r"(?<![\w.])(?:\d[\d,]*(?:\.\d+)?\s*(?:%|ms\b|sec\b|seconds?\b|[x×]\b|"
                    r"(?:[a-z]+[ -]){0,2}(?:users?|nodes?|services?|events?|tests?|requests?|records?)\b|records?\b|requests?\b|tests?\b|cases?\b|events?\b|tables?\b|"
                    r"files?\b|queries\b|endpoints?\b|teams?\b|hours?\b|minutes?\b)|"
                    r"(?:from |by )\d[\d,.]*\s*(?:to\b|%))", re.I)

# These signals are hypotheses for human review. They never enter skill coverage.
HINTS = {
    "Problem solving": (r"dijkstra|floyd.warshall|shortest.path|competitive programming|dynamic programming|binary search", "An algorithm choice can show how you solved a specific problem."),
    "Algorithms": (r"dijkstra|floyd.warshall|dynamic programming|binary search|quicksort|graph traversal", "Name the algorithm and explain why you chose it."),
    "Data structures": (r"priority queue|hash ?map|hash table|binary (?:search )?tree|min.heap|linked list|trie\b", "Explain the structure and the operation it made faster."),
    "REST APIs": (r"fastapi|flask|express\.js|django rest|http endpoint|\b(?:get|post|put|delete) /", "A framework alone does not establish REST. Verify the routes, methods and responses."),
    "Test automation": (r"vitest|pytest|junit|selenium|unit tests?|integration tests?|regression suite|ci pipeline|compared .+ reference", "Describe how the tests ran and what failure they detected."),
    "Debugging": (r"root cause|traced|fixed|reproduced|diagnosed|troubleshot|investigated", "Explain how you isolated and confirmed the issue."),
    "Object-oriented programming": (r"inheritance|polymorphism|encapsulation|class hierarchy|class-based|abstract class", "Describe the classes or interfaces you actually designed."),
    "SQL": (r"postgres(?:ql)?|mysql|sqlite|relational database", "Database usage can involve an ORM. Cite a query only if you wrote one."),
    "Machine learning": (r"random forest|logistic regression|scikit.learn|tensorflow|pytorch|model training", "Explain the training data and evaluation method."),
    "NLP": (r"tf.idf|tokeni[sz]ation|sentence embeddings|text classification|language model", "Describe the text processing step and how you evaluated it."),
    "Concurrency": (r"thread pool|asyncio|mutex|multithread|semaphore|async/await", "Explain which work ran concurrently and how it was coordinated."),
    "CI/CD": (r"github actions|jenkins|gitlab ci|deployment pipeline", "Check whether the workflow ran tests or deployed changes."),
    "Git": (r"pull requests?|rebased|cherry.pick|merge conflict", "Describe a concrete version-control operation."),
    "Computer networks": (r"tcp/ip|sockets?|mqtt|packet routing|openflow", "State the protocol and what it carried."),
    "Distributed systems": (r"message queue|kafka|microservices|replication|eventual consistency", "Explain how components communicated and handled failures."),
    "Leadership": (r"mentored|led a team|coordinated|team lead", "Specify what you owned and the team outcome."),
    "Cloud computing": (r"aws|azure|google cloud|amazon web services", "Identify which resource you deployed or operated."),
}
HINTS = {name: (re.compile(r"\b(?:" + pattern + r")\b", re.I), why)
         for name, (pattern, why) in HINTS.items()}


def heading(line):
    return bool(SECTIONS.fullmatch(line.strip(" :*-")))


def chunks(text, action, split_text):
    """Join probable wraps within a bullet, never across a blank line or section."""
    lines = []
    block = 0
    section = ""
    active = False
    for raw in text.splitlines():
        raw = re.sub(r"(?i)\b(?:https?://|www\.|github\.com/|linkedin\.com/)\S+", " ", raw)
        raw = " ".join(raw.split())
        if not raw:
            active = False
            block += 1
            continue
        if heading(raw):
            section = raw.casefold()
            block += 1
            active = False
            continue
        bullet = bool(BULLET.match(raw))
        line = BULLET.sub("", raw)
        if not line:
            continue
        if lines and active and not bullet and not re.match(r"^\w+\s*:", line):
            old = lines[-1]["text"]
            if (len(old) + len(line) < 510 and not old.endswith((".", "!", "?", ";"))
                    and not action.match(line) and (line[0].islower() or old.endswith(
                        (",", "-", " in", " with", " for", " and", " using", " to", " on", " by", " of")))):
                lines[-1]["text"] += ("" if old.endswith("-") else " ") + line
                continue
        active = bullet or bool(action.search(line))
        lines.append({"text": line, "section": section, "block": block, "bullet": bullet})
    if len(lines) > 350:
        raise ValueError("Too many lines. Paste the relevant experience and requirements only.")
    parts = []
    for row in lines:
        for s in split_text(row["text"]):
            if not re.search(r"\w", s) or re.search(r"\S+@\S+\.\S+", s):
                continue
            parts.append({**row, "text": s})
    if len(parts) > 350:
        raise ValueError("Paste a shorter resume with at most 350 lines.")
    return parts


def project_links(parts, action_flags, mentions):
    """Pair explicit project stacks with the adjacent action, not general skills lists."""
    links = {}
    for i, row in enumerate(parts[:-1]):
        text = row["text"]
        if action_flags[i] or not mentions[i] or len(text.split()) > 18:
            continue
        explicit = re.match(r"^(?:(?:tech(?:nology)? |project )?stack|technologies|tools)\s*:", text, re.I)
        projects = any(s in row["section"] for s in ("project", "experience", "internship"))
        if not (explicit or (projects and (len(mentions[i]) >= 2 or "," in text))):
            continue
        if re.match(r"^(?:skills|languages|interests)\b", text, re.I):
            continue
        other = parts[i+1]
        if (other["block"] == row["block"] and action_flags[i+1] and
                (other["bullet"] or explicit or len(other["text"].split()) >= 6)):
            links[i] = i+1
    return links


def suggest(names, cv, flags, semantic=None):
    for name in names:
        if name not in HINTS:
            continue
        pattern, why = HINTS[name]
        indexes = [j for j, text in enumerate(cv) if pattern.search(text) and
                   not re.search(r"\b(?:never|no|not|without|lack|learning to)\b", text, re.I)]
        if indexes:
            best = max(indexes, key=lambda j: (flags[j], bool(METRIC.search(cv[j])), -j))
            return {"text": cv[best], "why": why, "kind": "Related concept"}
    if semantic is not None:
        # A general sentence embedding is insufficient to prove a particular tool.
        idx = int(semantic.argmax())
        if semantic[idx] >= .59 and flags[idx] and not re.search(r"\b(no|not|never|without)\b", cv[idx], re.I):
            return {"text": cv[idx], "why": "The job line describes similar work. Check the exact skill before using it.", "kind": "MiniLM suggestion"}
    return None


def critique(text, parts, actions, rows):
    words = len(text.split())
    headers = list(dict.fromkeys(line.strip(" :*-").title() for line in text.splitlines()
                                 if heading(line.strip())))
    examples = [r["text"] for i,r in enumerate(parts) if actions[i] or r["bullet"]]
    quantified = [s for s in examples if METRIC.search(s)]
    long_lines = [s for s in examples if len(s.split()) > 32]
    bullets = sum(x["bullet"] for x in parts)
    first = Counter(s.split()[0].lower() for s in examples if s)
    repeated = [w for w,c in first.items() if c >= 3]
    checks = []

    def check(title, ok, detail):
        checks.append({"title": title, "ok": bool(ok), "detail": detail})

    check("Section headings", len(headers) >= 2,
          "Detected " + ", ".join(headers[:6]) + "." if len(headers) >= 2 else
          "Use separate headings such as Projects, Skills and Education. Check the text preview for merged lines.")
    check("Length", 180 <= words <= 850,
          f"{words} words. " + ("Add concrete project descriptions." if words < 180 else
          "Cut repetition and prioritize this job." if words > 850 else "Within the suggested 180–850 word range."))
    check("Scannable bullets", bullets > 0, f"{bullets} bullet lines detected. " +
          ("Start each with a specific action." if bullets else "Check that your bullet markers survived text extraction."))
    check("Line length", examples and not long_lines,
          f"{len(long_lines)} action or bullet lines exceed 32 words. Keep the outcome close to the action."
          if examples else "No action lines found. Add a project bullet with a specific contribution.")
    check("Evidence of impact", quantified,
          f"{len(quantified)} of {len(examples)} action or bullet lines include a measurable detail. "
          "Use real timings, counts or scale where available.")
    check("Varied openings", not repeated,
          "Repeated openings: " + ", ".join(repeated[:4]) + ". Describe the distinct actions." if repeated else
          "No opening word repeats three or more times in the detected action lines.")
    edits = []
    unique = set()
    for row in rows:
        if row["status"] == "listed" and row["evidence"] not in unique:
            unique.add(row["evidence"])
            edits.append({"original": row["evidence"], "reason": "Listed without an action",
                          "draft": f"Used {row['term']} to [specific task] in [project], resulting in [verified outcome]."})
    for s in sorted(examples, key=lambda x: (x not in long_lines, x in quantified)):
        if s in unique or len(s.split()) < 4:
            continue
        unique.add(s)
        if s in long_lines:
            short = re.split(r",\s+|;\s+|\s+and\s+", s, maxsplit=1)[0]
            draft = short.rstrip(".") + ". [Briefly explain the result in a second sentence.]"
            reason = "Split a long bullet"
        elif s not in quantified:
            draft = s.rstrip(" .") + " — [add a verified result or scale]."
            reason = "Make the outcome specific"
        else:
            continue
        edits.append({"original": s, "reason": reason, "draft": draft})
    return {"words": words, "bullets": bullets, "quantified": len(quantified), "checks": checks,
            "edits": edits[:6], "examples": examples[:30]}

