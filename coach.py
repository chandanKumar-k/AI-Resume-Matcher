"""Grounded coaching for the active report. No global session or transcript."""
import json
import re

from sklearn.feature_extraction.text import TfidfVectorizer
from engine import Lexicon, clean
from local_ai import mask

HELLO = re.compile(r"(?:(?:h+i+|hey+|hello+|hola|yo|howdy)(?:[ ,]+(?:there|bro|mate|matchlens|buddy|friend))?|good (?:morning|evening|afternoon))[\s!.,?]*", re.I)
ACTIONS = {
    "REST APIs": "Build a FastAPI task service with POST and GET routes. Validate input and test one 404 and one 422 response.",
    "FastAPI": "Build a small API with typed request bodies. Test validation, errors and a successful request.",
    "Test automation": "Use pytest to cover valid input, a boundary case and a failure. Run the suite on every push and show a regression it catches.",
    "Debugging": "Reproduce a bug with a failing test. Trace it in the VS Code debugger, fix the cause and keep the test.",
    "Object-oriented programming": "Model an order book in C++ with Order and OrderBook classes. Keep state private and test partial fills.",
    "Problem solving": "Solve a shortest-path problem with a priority queue. Compare the answer with a simple reference on small graphs and explain the complexity.",
    "Data structures": "Implement a cache with a hash map and a linked list. Test eviction, updating a key and capacity one.",
    "Algorithms": "Implement Dijkstra on a small weighted graph. Check unreachable nodes and explain the running time.",
    "Python": "Build a CSV-to-JSON command line tool with type hints, invalid-row handling and unit tests.",
    "C++": "Implement a price-time order queue using STL containers. Benchmark inserts and removals on reproducible input.",
    "Java": "Implement a task queue using collections and interfaces. Write JUnit tests for duplicate tasks and ordering.",
    "SQL": "Design orders and customers tables. Write a join and a window query, add an index, then compare query plans.",
    "PostgreSQL": "Load sample order data, inspect EXPLAIN ANALYZE, add a targeted index and measure again.",
    "Docker": "Containerize one small API. Set dependencies, add a health check and verify a clean build on a second machine.",
    "Kubernetes": "Run a containerized API on a local kind or Minikube cluster. Create a Deployment and Service, then test a rollout and rollback.",
    "Git": "Practice branches, a small pull request, resolving a conflict and reverting a change in a disposable local repository.",
    "GitHub": "Open a small pull request on your own project, review the diff and add an automated check.",
    "GitHub Actions": "Make a workflow that installs dependencies and runs tests on pull requests. Confirm it catches a failing test.",
    "CI/CD": "Automate the tests and build for one project. Block a broken build and document how to roll back a release.",
    "AWS": "Start with IAM, S3 and EC2 concepts. Sketch a minimum-permission design and test the storage layer with a local emulator.",
    "Linux": "Run a service locally, find its process, inspect its logs and document how to restart it.",
    "NLP": "Compare a TF-IDF baseline with sentence embeddings on job lines. Review wrong matches and record the effect of synonyms.",
    "Machine learning": "Train a simple classifier on public data. Split the data first, compare with a baseline and explain false positives.",
    "Kafka": "Run a local producer and consumer, replay a topic and show how to avoid counting a duplicate event.",
    "Redis": "Cache a slow lookup with an expiry. Measure time on a cold request and a cache hit, then test stale data.",
    "Concurrency": "Build a bounded producer-consumer queue. Test simultaneous writes, shutdown and ordering.",
    "Multithreading": "Write a thread pool with a fixed worker count. Test synchronization and compare it with a sequential version.",
    "System design": "Sketch a URL shortener. Estimate read volume, choose a key format and explain a failure mode.",
    "Distributed systems": "Simulate message retries across two local processes and implement idempotency for duplicate events.",
    "Networking": "Build a small TCP chat service. Test disconnects and how you delimit messages.",
    "React": "Create a searchable list with loading, empty and error states. Test it with a mocked API.",
}
ACTIONS["Computer networks"] = ACTIONS["Networking"]
ACTIONS["MySQL"] = ACTIONS["SQL"]
ACTIONS["Flask"] = ACTIONS["FastAPI"].replace("typed request bodies", "input validation")
LEX = Lexicon()


def clip(text, n=190):
    text = mask(" ".join(text.split()))
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def task(name):
    return ACTIONS.get(name.split(" or ")[0],
        f"Pick one task from the job description that needs {name}. Make a small working example, test a failure case and document the result.")


def score_text(report):
    if not report["possible"]:
        return "I didn’t recognize a scorable job skill. Try pasting the specific technical requirements. Extra terms are tracked separately."
    r, p = (report["totals"][k] for k in ("required", "preferred"))
    return (f"Your coverage is {report['score']}%. You matched {r['found']}/{r['total']} required and "
            f"{p['found']}/{p['total']} preferred skills. Required skills count twice, so you earned "
            f"{report['points']} of {report['possible']} points. Extra tracking terms have no effect on this score.")


def changes(old, new):
    if not old:
        return "Use Compare → Add another draft, then paste your revision. I’ll show which skills gained or lost evidence for this job."
    before = {x["skill"]: x for x in old["skills"]}
    diffs = []
    for row in new["skills"]:
        was = before.get(row["skill"])
        if was and was["status"] != row["status"]:
            diffs.append(f"{row['skill']}: {was['status']} → {row['status']}")
        elif was and was["evidence"] != row["evidence"]:
            diffs.append(row["skill"] + ": new excerpt")
    heading = ("Coverage changed from %s%% to %s%%." % (old["score"], new["score"])
               if new["score"] is not None and old["score"] is not None else "No scorable skills.")
    return heading + "\n" + ("\n".join(diffs[:8]) or "Skill evidence did not change.") + (
        f"\nSkills in context: {old['totals']['supported']} → {new['totals']['supported']}.")


def related(question, lines):
    if not lines:
        return ""
    try:
        matrix = TfidfVectorizer(analyzer="char_wb", ngram_range=(3,5)).fit_transform([question] + lines)
        sims = (matrix[1:] @ matrix[0].T).toarray().ravel()
        if sims.max() >= .10:
            return lines[int(sims.argmax())]
    except ValueError:
        pass
    return ""


def focus_skill(message, history, rows):
    def detect(text):
        hits = [a for a,_ in LEX.scan(text)]
        hits += [r["skill"] for r in rows if len(r["skill"]) > 2 and
                 re.search(r"(?<!\w)" + re.escape(r["skill"]) + r"(?!\w)", text, re.I)]
        if not hits and re.search(r"\bapis?\b", text, re.I) and any(r["skill"]=="REST APIs" for r in rows):
            hits.append("REST APIs")
        return next((h for h in hits if any(h in r["skill"].split(" or ") for r in rows)),
                    hits[0] if hits else None)
    target = detect(message)
    if not target and re.search(r"\b(it|this|that|first one|give me a plan|make a plan|how do i start|example|more|explain further|elaborate|another|learn that|steps|roadmap for it)\b", message, re.I):
        for turn in reversed(history):
            target = detect(turn["content"])
            if target:
                break
    return target


def guide(report, question, history=(), previous=None):
    """Return grounded text, evidence cards, and an intent label."""
    q = clean(question).casefold()
    if HELLO.fullmatch(q):
        return "Hello! What can I help you with? I can review your resume, explain your score or suggest what to learn next.", [], "greeting"
    if re.fullmatch(r"(?:thanks|thank you|ty|thank u|ok thanks)[.! ]*", q):
        return "You’re welcome! Want to try an interview question or compare a revised bullet?", [], "greeting"
    if re.fullmatch(r"(?:how are (?:you|u)|who are (?:you|u)|what can (?:you|u) do)[.!? ]*", q):
        return "I’m Matchlens, your resume coach. I can explain a gap, help you improve a project bullet, or make a study plan for this job. Where should we start?", [], "greeting"
    if not report:
        return "Start a new analysis with your resume and a job description. I can then give you specific feedback.", [], "empty"
    rows = report["skills"]
    review = report["review"]
    gaps = [r for r in rows if r["status"]=="missing"]
    listed = [r for r in rows if r["status"]=="listed"]
    good = [r for r in rows if r["status"]=="supported"]
    focus = focus_skill(question, history, rows + report["tracking"])
    target = next((r for r in rows + report["tracking"]
                   if focus and focus in r["skill"].split(" or ")), None)
    refs = []

    def cite(row):
        if row and row in rows and row["skill"] not in refs and len(refs)<3:
            refs.append(row["skill"])

    def names(items):
        return ", ".join(x["skill"] for x in items) or "none"

    def explanation(row):
        cite(row)
        hint = row.get("hint")
        if row["status"] == "missing":
            if hint:
                return (f"I didn’t find an explicit mention of {row['skill']}. A possible clue is “{clip(hint['text'])}”. "
                        f"{hint['why']} Only add the skill if you can back it up.")
            return f"I couldn’t find {row['skill']} in the resume. If you’ve used it, show the work. Otherwise, treat it as a learning goal."
        if row["status"] == "listed":
            return f"{row['skill']} appears in “{clip(row['evidence'])}”. Explain what you used it for and what changed."
        return f"For {row['skill']}, I found “{clip(row['evidence'],290)}”. Be ready to explain your role, the trade-off and the result."

    if re.search(r"compare (?:my |the |both )?(?:versions?|drafts?|resumes?)|^compare[!?. ]*$|difference between (?:the |my )?drafts|which (?:draft|version)|before and after|changed between", q):
        return changes(previous,report), [], "comparison"
    if re.search(r"additional (?:term|skill|tracking)|optional track|extra (?:term|skill)|watchlist|tracking|tracked separately", q):
        terms = report["tracking"]
        return ("Extra terms never change job coverage. " + (
            f"You mentioned {sum(t['status']!='missing' for t in terms)} of {len(terms)}. "
            f"Not found: {names([t for t in terms if t['status']=='missing'])}." if terms else
            "Add comma-separated terms under Edit inputs and check the Tracking tab.")), [], "tracking"
    if re.search(r"\b(score|percent|percentage|coverage|ats|rating)\b|why.*%",q) and not re.search(r"increase|improve|boost|raise",q):
        return score_text(report)+"\n\nThis measures explicit skill coverage. It cannot predict a shortlist.", [], "score"
    if re.search(r"format|readab|layout|too long|word count|length|grammar|versus one page",q):
        checks=[x["detail"] for x in review["checks"] if not x["ok"]]
        return (f"The extracted text has {review['words']} words and {review['bullets']} bullet lines.\n\n"+
                ("\n".join(checks[:4]) if checks else "The text checks look good. Inspect the original PDF for spacing and column order.")+
                "\n\nI can assess extracted text, but I can’t see margins or font sizes."),[], "writing"
    if re.search(r"interview|mock|quiz|grill|viva|ask me|placement question",q):
        row = target or next(iter(good or listed or gaps),None)
        cite(row)
        name = focus or (row["skill"] if row else "your main project")
        return (f"Interview practice: Why would you choose {name} over an alternative for this role? "
                "Name one failure mode and how you would test it.\n\nTry a 60-second answer: problem → choice → trade-off → evidence. "
                "Use a real example or clearly describe a hypothetical design."),refs,"interview"
    if re.search(r"rewrite|rephrase|bullet|improve this|stronger line|better line|reword",q):
        if target:
            cite(target)
            if target["status"]=="missing":
                return explanation(target)+"\n\nIf you verify it, try: “Used "+focus+" to [specific task], verified by [test or result].”",refs,"rewrite"
            draft = f"Used {focus} to [what you built or fixed] for [project], verified by [real result]."
            return explanation(target)+"\n\nTry this structure:\n"+draft+"\nReplace every bracket before using it.", refs,"rewrite"
        edits=review["edits"]
        if edits:
            idx = int("another" in q and len(edits)>1)
            edit=edits[idx]
            return (f"Current: {clip(edit['original'])}\n\nDraft: {clip(edit['draft'],420)}\n\n"
                    "Replace brackets with verifiable details. Don’t make up metrics."),[], "rewrite"
        return "Pick a skill and ask “Rewrite my Python bullet.” A useful structure is: Built [feature] using [tool] to [purpose], verified by [outcome].", [], "rewrite"
    if re.search(r"learn|roadmap|study|prepare|plan|practi[cs]e|where to start|start with|focus on|how (?:can|do|should) i (?:get|start)|next skill|project idea|how to start", q):
        choices = [target] if target else ([] if focus else (gaps or listed or good)[:3])
        for item in choices:
            cite(item)
        skills = [focus] if focus else [r["skill"] for r in choices]
        if not skills:
            return "Add a more specific job description or ask me how to learn a skill such as Python.", [], "learn"
        head = "I’d start with " + skills[0] + ". "
        if choices and choices[0] in gaps and not (focus and target is None):
            head += "It’s a " + choices[0]["priority"] + " skill I couldn’t find explicitly."
        else:
            head += "Use one project you can demonstrate."
        if len(skills)==1 or re.search(r"\b(day|days|week|plan|roadmap|month)\b",q):
            task_name=skills[0]
            count=re.search(r"\b(\d{1,2})[ -]*(days?|weeks?|months?)\b",q)
            n=7
            if count:
                n=max(1,min(90,int(count[1])*({"d":1,"w":7,"m":30}[count[2][0]])))
            elif "month" in q:
                n=30
            def period(start,end):
                return f"Day {start}" if start==end else f"Days {start}–{end}"
            a,b=max(1,round(n*.27)),min(n-1,round(n*.72))
            first,mid,last=(period(1,a),period(a+1,b),period(b+1,n)) if n>=3 else ("Start","Build","Finish")
            return (head + f"\n\n{first} — Learn the core concepts and run a minimal example.\n{mid} — "
                    + task(task_name) + f"\n{last} — Record a real result and explain the design in a short README."
                    + ("\n\nNext: "+", ".join(skills[1:])+"." if len(skills)>1 else "")),refs,"learn"
        return head+"\n\n"+"\n\n".join(f"{i}. {s} — {task(s)}" for i,s in enumerate(skills,1)),refs,"learn"
    if re.search(r"strength|best (?:skill|project)|what.*good at|strongest|already (?:know|have)",q):
        answer = "\n\n".join(explanation(row) for row in good[:2])
        return answer or "No action-backed skills were detected. Connect your skills list to projects you can explain.",refs,"strengths"
    if target and not re.search(r"all (?:missing|gaps)", q):
        answer = explanation(target)
        if target["status"]!="supported" or re.search(r"how|example|more|what is|practice",q):
            answer += "\n\nPractice idea: " + task(focus)
        return answer, refs,"skill"
    if re.search(r"missing|lack|gaps?|requirements?|mandatory|nice to have|preferred|not found|weakness", q):
        for item in gaps[:3]:
            cite(item)
        return ("Missing required: "+names([r for r in gaps if r["priority"]=="required"]) +
                ".\n\nMissing preferred: "+names([r for r in gaps if r["priority"]=="preferred"])+
                ".\n\nMissing means I didn’t find the term. Verify any related clues in Skills."),refs,"gaps"
    if re.search(r"improv|feedback|suggest|review|fix|help|better|summary|summari[sz]e|recommend|optim|boost|rate my|change|resume|cv\b|what next|where should|stand out",q):
        advice=[]
        if gaps:
            advice.append(explanation(gaps[0]))
        if listed:
            advice.append(explanation(listed[0]))
        if good:
            cite(good[0])
            advice.append(f"Keep this example for {good[0]['skill']}: “{clip(good[0]['evidence'])}” Add a verified result if you have one.")
        if not advice or len(advice)<3:
            advice.extend(c["detail"] for c in review["checks"] if not c["ok"])
        return (score_text(report)+"\n\n"+"\n\n".join(f"{i}. {t}" for i,t in enumerate(advice[:3],1))),refs,"improve"
    if focus:
        return f"{focus} isn’t a separately tracked requirement here. Try this practice task: "+task(focus),refs,"skill"
    example=related(question,review["examples"])
    if example:
        return (f"The closest project line I found is “{clip(example)}”. Ask me about a specific skill, "
                "a rewrite, a learning plan or a practice interview question."),refs,"related"
    return ("In guided mode I can explain your score, review a bullet or plan a skill project. "
            "Try “Where should I improve?” or “What skills should I learn?” For free-form follow-ups, run setup-ai.bat and reopen Matchlens."), [], "unknown"


def prompt_facts(report, question, history, answer, previous):
    """Only a short, relevant subset of the analysis goes to the loopback model."""
    if not report:
        return "No active analysis. Ask for resume and job details only as needed."
    review = report["review"]
    rows = report["skills"]
    focus = focus_skill(question,history,rows)
    ranked = sorted(rows, key=lambda r:(focus not in r["skill"].split(" or "),
                                        r["priority"]!="required",r["status"]!="missing"))
    facts = {
        "role":report.get("title","")[:90], "coverage":score_text(report),
        "missing":[r["skill"] for r in rows if r["status"]=="missing"][:22],
        "mentioned":[r["skill"] for r in rows if r["status"]!="missing"][:28],
        "previous":changes(previous,report)[:400] if previous else "no other draft",
        "relevant_example":clip(related(question, review["examples"])),
        "notes":answer[:860],
        "excerpts":[clip(r["evidence"]) for r in ranked if r["evidence"]][:4],
        "job_lines":[clip(r["job"],130) for r in ranked[:4]],
    }
    return json.dumps(facts,ensure_ascii=False)

