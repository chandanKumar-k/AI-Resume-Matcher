# Matchlens · AI Resume Matcher

Compare a resume with a job description and see which lines support each skill. Matchlens runs locally with Python, FastAPI and scikit-learn. It needs no API key, account or paid model.

![Backend Engineer example showing how Postgres matches PostgreSQL and how 16 of 20 points yield 80 percent coverage](./example.svg)

## Run in VS Code

Use Python 3.11 or newer and open the project folder in VS Code. In a Windows PowerShell terminal, run

```powershell
git clone https://github.com/chandanKumar-k/AI-Resume-Matcher.git
cd AI-Resume-Matcher
.\start.bat
```

If you downloaded the ZIP, extract it and open the folder containing `app.py`. Run just `.\start.bat`. The launcher creates a local virtual environment and installs dependencies on the first run. It opens the app in your browser. Keep the terminal open and press Ctrl+C to stop.

<details>
<summary>Manual setup for Windows, macOS and Linux</summary>

On Windows, these commands work without activating a PowerShell script.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

To use a fixed address, run `python app.py --port 8765 --no-browser` in the environment and visit [127.0.0.1:8765](http://127.0.0.1:8765). The default launch picks a free loopback port.

</details>

## Try the sample

The first screen runs the actual matcher on a fictional resume and a backend role from [demo.json](demo.json).

1. Expand **PostgreSQL** under **Skills**. The resume says “Postgres”. Both names refer to the same skill.
2. Select **Listed**. Git and Docker appear in a list, with no action on the same line.
3. Open **Job lines**. Check the closest resume excerpt for each requirement.
4. Choose **Compare → Add another draft**. For the fictional example, add “Deployed the worker to Kubernetes.” to the resume. Coverage rises from 80% to 90% because Kubernetes is required. Use **Swap drafts** to review the original.
5. Select **New analysis** for your own documents. Review the extracted text, paste a job description and add any custom terms the dictionary misses. **Export report** saves a text file with excerpts and draft changes.

Only include experience you can explain. A missing term is a prompt to review your work.

## How it works

| Stage | Implementation |
| --- | --- |
| Document input | [documents.py](documents.py) reads text PDFs, DOCX paragraphs and tables, or UTF-8 TXT. You can also paste text. |
| Skill detection | [skills.txt](skills.txt) groups aliases such as K8s and Kubernetes. The matcher preserves punctuation in C++ and C# and distinguishes Java from JavaScript. |
| Priority parsing | [engine.py](engine.py) identifies required and preferred sections, simple alternatives and common negations. Duplicate skills count once, with required taking precedence. |
| Evidence retrieval | A local TF-IDF model fits the two documents on each run. It combines word unigrams and bigrams (72%) with character n-grams of length 3–5 (28%). Cosine similarity ranks wording overlap. Shared skills and action words help choose a relevant line. |
| Draft comparison | [app.js](app.js) holds two reports in memory with the same job and custom terms. It compares evidence and skill status as well as coverage. |

### Reading the numbers

**Skill coverage** is the percentage of available weighted points earned. Each required skill counts twice and each preferred skill counts once. The example earns `(7 × 2 + 2) / (8 × 2 + 4) = 80%`. An empty skill set shows no score.

**In context** means a mention occurs with an action word on a line of at least four words. **Listed** means a mention lacked that context. Both earn the same points. Repeating a skill cannot increase its weight. **Missing** means the matcher found no affirmative mention.

**Line similarity** measures wording overlap. It does not affect coverage. Where the job line names a recognized skill, the selected line must mention at least one recognized skill from that requirement. For other lines the minimum similarity is 0.105.

### Limitations and privacy

- Scores describe text coverage. They cannot predict an ATS decision, verify work experience or determine job eligibility.
- The rules target English technical roles. Ambiguous names, unusual formatting, skill alternatives, negation and years of experience need human review. Unmarked skills default to required. Extend the dictionary with one `Name|Alias|Alias` per line.
- Use trusted documents up to 5 MB and 40,000 characters each. PDFs are limited to 15 pages. Scans need external OCR. Columns, text boxes, headers and footers may be omitted or reordered.
- After dependency installation the app works offline. It binds to 127.0.0.1 and processes uploads in memory. It does not save documents to a database or send them to third-party services. Clear the session or close the tab when done. Exported reports contain excerpts and remain on disk.

## Tests and evaluation

From the project environment, run

```bash
python -m unittest -v
python benchmark.py
```

On Windows with the launcher, replace `python` with `.\.venv\Scripts\python.exe`.

[The tests](test_matchlens.py) cover parsing, aliases, scoring, revision changes, document extraction and local API behavior. [The retrieval check](benchmark.py) uses 12 fictional resume lines and 16 hand-written queries, including four with no correct excerpt.

| Retrieval method | Correct first excerpt or correct abstention |
| --- | ---: |
| Word TF-IDF baseline | 7 / 16 |
| Matchlens | 16 / 16 |

The baseline adapts the original word vectorizer to line retrieval with a 0.105 cutoff. The examples deliberately test known edge cases. They are a regression check, not an independent estimate of real-world accuracy.

