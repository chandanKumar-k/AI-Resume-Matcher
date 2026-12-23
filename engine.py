"""Deterministic, local resume analysis. No candidate ranking or remote inference."""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from review import chunks, project_links, suggest, critique, METRIC
from local_ai import models, semantic_matrix, MODEL_ERRORS

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

ROOT = Path(__file__).resolve().parent
MAX_TEXT = 40000
BULLETS = re.compile(r"[\n•●▪◦‣➢◆]+|(?<=[.!?])\s+(?=[A-Z])")
PREFERRED = re.compile(
    r"nice[\s-]+to[\s-]+haves?|prefer(?:red|able|ably)|optional|beneficial|"
    r"(?:a |an )?(?:big |added )?(?:bonus|plus|asset|advantage)|desirable|good[\s-]+to[\s-]+have", re.I)
REQUIRED = re.compile(
    r"(?:minimum |basic |key |core |essential |mandatory |required |technical )*"
    r"(?:requirements?|skills?|qualifications?|experience|responsibilities|must[\s-]+haves?)"
    r"|required|mandatory|essentials?|what you.ll (?:need|do)|what we.re looking for", re.I)
EXTRA_HEAD = re.compile(
    r"(?:preferred|bonus|additional|optional|desired|desirable)(?: (?:technical )?"
    r"(?:qualifications|requirements|skills|experience|points))?|nice[\s-]+to[\s-]+haves?"
    r"|good[\s-]+to[\s-]+have", re.I)
EXCLUDED = re.compile(r"(?:benefits|what we offer|about (?:us|the company)|compensation|perks|how to apply|equal opportunity)", re.I)
ACTION = re.compile(
    r"\b(?:achieved|administered|analy[sz]ed|architected|automated|built|collaborated|configured|"
    r"contributed|created|debugged|delivered|deployed|designed|developed|documented|evaluated|"
    r"engineered|implemented|improved|increased|integrated|introduced|launched|led|maintained|"
    r"managed|migrated|monitored|operated|optimi[sz]ed|orchestrated|performed|produced|prototyped|"
    r"published|reduced|refactored|released|resolved|saved|scaled|secured|shipped|streamlined|"
    r"added|classified|stored|simulated|matched|solved|tuned|programmed|fixed|diagnosed|evaluated|tested|trained|used|wrote|working with|using|building|developing|deploying|managing)\b", re.I)
NEG = re.compile(
    r"\b(?:no|not|never|without|lack(?:s|ing)?|unfamiliar with|haven['’]t|do not|don['’]t|"
    r"currently learning|aspiring to learn|yet to learn|plan(?:ning)? to learn|want to learn|interested in learning)\b(?! only)"
    r"(?:(?![,;:]|\b(?:but|although|however)\b).){0,48}$", re.I)
NO_NEED = re.compile(r"^\s*(?:experience\s*)?(?:is\s*)?(?:not needed|not required|isn.t required|not necessary)\b", re.I)
TOKEN = r"(?<![\w+#]){}(?![\w+#])"


def clean(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.translate(str.maketrans({c: "-" for c in "‐‑–—−"}))
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "").strip()


def make_dictionary():
    lookup = {}
    for row in (ROOT / "skills.txt").read_text(encoding="utf-8").splitlines():
        if row and not row.startswith("#"):
            name, *aliases = row.split("|")
            for phrase in [name, *aliases]:
                lookup[phrase.casefold()] = name
    return lookup


LOOKUP = make_dictionary()


class Lexicon:
    def __init__(self):
        self.names = LOOKUP.copy()
        alternatives = "|".join(re.escape(k).replace(r"\ ", r"\s+")
                                for k in sorted(self.names, key=len, reverse=True))
        self.pattern = re.compile(TOKEN.format("(?:" + alternatives + ")"), re.I)

    def scan(self, text):
        for m in self.pattern.finditer(text):
            raw = m.group()
            name = self.names.get(" ".join(raw.casefold().split()))
            if not name or (name in {"C", "R"} and raw != name):
                continue
            if name == "Go" and raw.lower() == "go" and raw != "GO":
                if raw == "go" and not re.search(r"(?:languages?|stack|skills|using|in|with|and|or|,)\s*:?\s*$", text[:m.start()], re.I):
                    continue
                if re.match(r"\s+(?:to|live|beyond|through|the|for|on|over|out|above)\b", text[m.end():], re.I):
                    continue
            if name == "REST APIs" and raw == "rest" and re.match(r"\s+of\b", text[m.end():], re.I):
                continue
            yield name, m

    def normalize(self, text):
        # Expand each alias into one whole token so C, C++, C# never collapse.
        parts, start = [], 0
        for name, m in self.scan(text):
            token = name.casefold().replace("+", "plus").replace("#", "sharp").replace(".", "dot")
            parts.extend([text[start:m.start()], " skill_" + re.sub(r"\W+", "_", token) + " "])
            start = m.end()
        parts.append(text[start:])
        return " ".join(" ".join(parts).casefold().split())


def split_text(text):
    items = []
    for part in BULLETS.split(clean(text)):
        part = re.sub(r"^\s*(?:[-*]|\d{1,2}[.)])\s+", "", part)
        part = " ".join(part.split())
        if not part:
            continue
        # Limit the size of a single long paragraph from a PDF export.
        while len(part) > 520:
            cut = part.rfind(" ", 200, 520)
            cut = 520 if cut < 0 else cut
            items.append(part[:cut])
            part = part[cut:].lstrip()
        if part:
            items.append(part)
        if len(items) > 350:
            raise ValueError("Too many lines. Paste the relevant experience and requirements only.")
    return items


def negated(text, m):
    return bool(NEG.search(text[:m.start()]) or NO_NEED.match(text[m.end():]))


def job_lines(text):
    """Track priority headings and handle mixed lists such as 'Python required, Go a plus'."""
    section = "required"
    for line in split_text(text):
        prefix, sep, rest = line.partition(":")
        head = prefix.strip(" .-*")
        kind = ("preferred" if EXTRA_HEAD.fullmatch(head) else
                "required" if REQUIRED.fullmatch(head) else
                "skip" if EXCLUDED.fullmatch(head) else None)
        priority = kind or section
        if kind and not rest.strip():
            section = kind
            continue
        if priority == "skip":
            continue
        body = rest.strip() if kind and sep else line
        # Separate conflicting qualifiers without splitting a simple comma list.
        body = re.sub(r"\b(required|preferred|mandatory|optional|plus|bonus)\s*,\s*", r"\1; ", body, flags=re.I)
        body = re.sub(r",\s+(?=plus\s+)", "; ", body, flags=re.I)
        for clause in re.split(
            r"\s*;\s*|\s+(?:but|while|whereas)\s+|,\s*(?=(?:nice to have|preferred|optional|bonus|must have|required)\b)",
            body, flags=re.I
        ):
            clause = clause.strip()
            if not clause:
                continue
            if re.search(r"\b(?:not required|not necessary|not needed)\b", clause, re.I):
                # Keep mixed clauses for individual skill checks.
                if "," not in clause and " and " not in clause.lower():
                    continue
            if re.search(r"\b(?:" + PREFERRED.pattern + r")\b", clause, re.I):
                priority_here = "preferred"
            elif re.search(r"\b(?:must|required|mandatory|essential)\b", clause, re.I):
                priority_here = "required"
            else:
                priority_here = priority
            yield clause, priority_here


def requirements(text, lex):
    lines = []
    for clause, priority in dict.fromkeys(job_lines(text)):
        groups = []
        end = 0
        for name, m in lex.scan(clause):
            if negated(clause, m) and not (priority == "preferred" and NO_NEED.match(clause[m.end():])):
                continue
            gap = clause[end:m.start()].strip().lower()
            if groups and gap in {"or", ", or", "and/or", "/"}:
                if name not in groups[-1]:
                    groups[-1].append(name)
            else:
                groups.append([name])
            end = m.end()
        # Handle "Python, Java or Go" as a single list of alternatives.
        if len(groups) > 1 and len(groups[-1]) > 1 and re.search(r",\s*(?:or\s+)?\w+", clause):
            tokens = list(lex.scan(clause))
            gaps = [clause[a.end():b.start()].strip().lower()
                    for (_, a), (_, b) in zip(tokens, tokens[1:])]
            if all(x in {",", ", or", "or"} for x in gaps) and ({"or", ", or"} & set(gaps)):
                groups = [list(dict.fromkeys(name for group in groups for name in group))]
        if groups or len(clause.split()) >= 2:
            lines.append({"job": clause, "priority": priority, "groups": groups})
    return lines


def similarity(resume_lines, job_lines, lex):
    """Return a requirements × evidence matrix using two normalized TF-IDF spaces."""
    documents = [lex.normalize(x) for x in resume_lines + job_lines]
    split = len(resume_lines)
    result = 0.0
    for weight, params in (
        (0.72, dict(analyzer="word", stop_words="english", ngram_range=(1, 2))),
        (0.28, dict(analyzer="char_wb", ngram_range=(3, 5))),
    ):
        try:
            vectors = TfidfVectorizer(sublinear_tf=True, max_features=30000, **params).fit_transform(documents)
        except ValueError:  # No usable tokens in this channel.
            continue
        result = result + weight * linear_kernel(vectors[split:], vectors[:split])
    return result


def watchlist(extra, cv, actions, links):
    """Match user-selected terms in isolation, even if they overlap job phrases."""
    results = []
    seen = set()
    for raw in extra:
        term = " ".join(clean(raw).split())
        if not term:
            continue
        if len(term)>55 or not any(c.isalnum() for c in term):
            raise ValueError("Each tracked term needs 1–55 characters and a letter or digit.")
        name = LOOKUP.get(term.casefold(), term)
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        aliases = [k for k,v in LOOKUP.items() if v == name] or [name]
        expr = "|".join(re.escape(k) for k in sorted(aliases,key=len,reverse=True))
        pattern = re.compile(TOKEN.format("(?:"+expr+")"), re.I if name not in {"C","R"} else 0)
        candidates = [(i,m.group()) for i,t in enumerate(cv) for m in pattern.finditer(t)
                      if not negated(t,m)]
        status, proof, match = "missing", "", ""
        if candidates:
            i, match = max(candidates,key=lambda pair: (actions[pair[0]], pair[0] in links, -pair[0]))
            status = "supported" if actions[i] or i in links else "listed"
            proof = cv[i] + (" · " + cv[links[i]] if i in links else "")
        results.append({"skill":name, "status":status, "term":match, "evidence":proof})
    return results


def analyze(resume: str, job: str, extra=(), local_ai=False) -> dict:
    if not resume.strip() or not job.strip():
        raise ValueError("Add both a resume and a job description.")
    if max(len(resume), len(job)) > MAX_TEXT:
        raise ValueError("Limit each document to 40,000 characters.")
    if len(extra) > 24:
        raise ValueError("Track at most 24 optional terms.")
    lex = Lexicon()
    parts = chunks(clean(resume), ACTION, split_text)
    cv = [row["text"] for row in parts]
    lines = requirements(job, lex)
    if not cv or not any(re.search(r"\w", x) for x in cv):
        raise ValueError("The resume has no readable text.")
    if len(lines) > 400:
        raise ValueError("Paste fewer job requirements (maximum 400 clauses).")
    if not lines:
        raise ValueError("Paste a specific job requirement, such as “Build services with Python”.")
    scores = similarity(cv, [line["job"] for line in lines], lex)
    if isinstance(scores, float):
        raise ValueError("Please include more detail in the job description.")
    embeddings = None
    model = None
    if local_ai:
        model = models()["embed"]
        if model:
            try:
                embeddings = semantic_matrix(cv, [r["job"] for r in lines], model)
            except MODEL_ERRORS:
                model = None
    rank = scores if embeddings is None else .55 * scores + .45 * embeddings
    evidence = {}
    mentions = []
    actions = []
    for idx, row in enumerate(cv):
        mentions.append(set())
        action = bool(ACTION.search(row)) and len(row.split()) >= 4
        actions.append(action)
        for name, m in lex.scan(row):
            if not negated(row, m):
                evidence.setdefault(name, []).append((idx, m.group()))
                mentions[-1].add(name)
                # Product-specific name includes a direct reference to its platform.
                if name == "GitHub Actions":
                    evidence.setdefault("GitHub", []).append((idx, m.group()))
                    mentions[-1].add("GitHub")

    links = project_links(parts, actions, mentions)
    tracking = watchlist(extra, cv, actions, links)
    skills = {}
    alignment = []
    for i, line in enumerate(lines):
        groups = line["groups"]
        for group in groups:
            key = tuple(sorted(group))
            if key in skills and (skills[key]["priority"] == "required" or line["priority"] == "preferred"):
                continue
            candidates = [(idx, raw) for name in group for idx, raw in evidence.get(name, [])]
            status, proof, term = "missing", "", ""
            hint, source = None, ""
            if candidates:
                def quality(item):
                    idx = item[0]
                    return (actions[idx], idx in links, rank[i, idx], bool(METRIC.search(cv[idx])), -idx)
                best, term = max(candidates, key=quality)
                status = "supported" if actions[best] or best in links else "listed"
                proof = cv[best]
                if best in links:
                    source = "Project stack + adjacent action"
                    proof += " · " + cv[links[best]]
                else:
                    source = "Direct action" if actions[best] else "Mention"
            else:
                hint = suggest(group, cv, actions, None if embeddings is None else embeddings[i])
            skills[key] = {"skill": " or ".join(group), "priority": line["priority"],
                           "status": status, "evidence": proof, "term": term,
                           "job": line["job"], "source": source, "hint": hint}
        # Align each original requirement, even if it contains no catalogued skills.
        overlap = [sum(bool(names.intersection(g)) for g in groups) for names in mentions]
        eligible = [j for j in range(len(cv)) if overlap[j] or not groups]
        best = max(eligible, key=lambda j: (rank[i, j] + .20 * overlap[j] / max(len(groups), 1)
                                             + .035 * int(actions[j]), -j), default=None)
        if best is not None and not groups and scores[i, best] < .105 and (embeddings is None or embeddings[i,best] < .48):
            best = None
        alignment.append({
            "job": line["job"], "priority": line["priority"],
            "evidence": (cv[best] + (" · " + cv[links[best]] if best in links else "")) if best is not None else "",
            "semantic": round(float(embeddings[i,best])*100,1) if embeddings is not None and best is not None else None,
            "similarity": round(float(scores[i, best]) * 100, 1) if best is not None else 0,
            "covered": overlap[best] if best is not None else 0, "total": len(groups)
        })
    rows = sorted(skills.values(), key=lambda r: r["priority"] == "preferred")
    totals = {}
    found = possible = 0
    for priority, weight in (("required", 2), ("preferred", 1)):
        subset = [s for s in rows if s["priority"] == priority]
        hits = sum(s["status"] != "missing" for s in subset)
        totals[priority] = {"found": hits, "total": len(subset)}
        found += hits * weight
        possible += len(subset) * weight
    totals.update({k: sum(r["status"] == k for r in rows) for k in ("supported", "listed", "missing")})
    return {"score": int(100 * found / possible + .5) if possible else None,
            "points": found, "possible": possible, "totals": totals, "skills": rows,
            "requirements": alignment, "tracking": tracking, "model": model,
            "review": critique(clean(resume), parts, actions, rows)}

