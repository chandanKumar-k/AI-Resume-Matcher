# Matchlens Studio

Compare a resume with a job description, check the evidence behind each match, and ask a local coach what to improve. The interface runs in your browser and the Python server listens on your computer.

## Light and dark modes

Matchlens starts in light mode. Select **Dark mode** in the header to switch, then **Light mode** to switch back. On small screens, use the moon or sun icon. Your browser remembers your choice when cookies are enabled. Switching themes keeps your report and chat open.

### Light mode

![Light mode preview of the Backend Engineer report with 80% coverage and the moon button in the header](./theme-light.svg)

### Dark mode

![Dark mode preview of the same report with navy panels, mint accents and the sun button in the header](./theme-dark.svg)

## From a match to a learning plan

In the fictional Backend Engineer example, Matchlens recognizes **Postgres** as **PostgreSQL** and shows the sentence behind the match. Seven required skills and two preferred skills earn 16 of 20 points.

![Backend Engineer example showing a Postgres match, 80% job coverage and seven skills in context](./example.svg)

Add **Linux, TypeScript, RabbitMQ** in Tracking, then ask **“What skills should I learn first?”** The coach prioritizes Kubernetes because the job requires it. Missing RabbitMQ on your personal list leaves the job score unchanged.

![Guided chat excerpt recommending a Kubernetes rollout exercise alongside the separate optional tracking results](./coach-example.svg)

## First run in VS Code on Windows

1. Clone this repository or extract the downloaded ZIP. In VS Code choose **File → Open Folder** and select the folder containing `app.py`. You should see `app.py` and `start.bat` in the Explorer.
2. Open **Terminal → New Terminal**. Use PowerShell. You need 64-bit Python 3.12–3.14 with pip available as `python`. No Node.js, Git, Docker, API key or VS Code extension is required.
3. Choose one command below. Leave the terminal open while you use the app. The first run needs internet to install Python packages into a private `.venv`.

### Full local AI setup

```powershell
.\setup-ai.bat
```

This one-time launcher checks for [Ollama for Windows](https://ollama.com/download/windows). If a download page opens, install Ollama, open it from the Start menu, then return to the terminal and press a key. The launcher downloads [MiniLM](https://ollama.com/library/all-minilm:l6-v2) and [Qwen 2.5 1.5B](https://ollama.com/library/qwen2.5:1.5b), then starts Matchlens. These models have separate licenses and are downloaded outside this ZIP. No cloud subscription is required.

### Quick start and subsequent runs

```powershell
.\start.bat
```

This starts the same app and automatically uses available supported local models. Without Ollama you still get guided conversation, text matching, evidence links, review, draft comparison and PDF/TXT export. To add models later, stop the server with **Ctrl+C** and run the full setup command.

The browser opens automatically. If it does not, open the exact `http://127.0.0.1:...` address printed in the terminal. **Ctrl+C** stops the server. If Windows asks whether to terminate the batch job, type **Y**.

## Try it in two minutes

- The first report is fictional. Click **Ask Matchlens** to try “Hello”, “Where should I improve?”, “Which skills should I learn first?” and “How do I learn it in 14 days?”.
- To analyze your own document, click **New analysis**, choose a text-based PDF, DOCX or UTF-8 TXT, and check the extracted text. Paste the contents of `backend-example.txt` as a sample internship description or use a real job description. Title and tracking terms are optional.
- Try adding `Dijkstra, C++ STL, Socket Programming` to **Additional skills to track**. The **Tracking** tab changes and job coverage stays the same.
- Expand a skill to see the requirement and matching line. **Ask about** opens a related question. Click a skill below a chat reply to return to its evidence.
- **Review** checks headings, word count, bullet structure, repeated openings and measurable outcomes. Copy a suggestion, fill in every bracket with a verified detail and choose **Compare a revision** to try your edit. Expand the drafts to read both texts. Swap them to undo the direction of comparison.
- **Export PDF** and **TXT** save private reports with resume excerpts to your downloads. Review these before sharing. Chat messages are excluded.

## How matching works

| View | Method |
| --- | --- |
| Skills | Match known aliases, handle common negations, track preferred sections and combine simple alternatives such as FastAPI or Flask. |
| In context | Look for a skill on an action line or in a project stack next to an action in the same block. Confirm the connection yourself. |
| Related evidence | Link clues such as Dijkstra to problem solving or FastAPI to REST APIs. These suggestions earn zero points without an explicit match. |
| Job lines | Rank excerpts using normalized word and character TF-IDF. When available, mix 55% lexical similarity with 45% MiniLM cosine similarity, then favor shared skills and action lines. |
| Coverage | Award two points per required match and one per preferred match. Divide by available points and round once. Both listed and contextual matches count. Unrecognized requirements remain available for manual review in Job lines. |
| Tracking | Match up to 24 separate terms, each up to 55 characters. They never enter the coverage calculation. |
| Compare | Score the latest two drafts against the same job. Show changed evidence, words, measurable details and coverage. |

For example, 10 of 15 required and 4 of 11 preferred give 24 of 41 points, rounded to **59%**. The result describes detected skill coverage. It cannot verify experience, predict shortlisting or replicate an employer’s screening system. English text works best. Add new aliases to `skills.txt` and restart the server to extend the scoring vocabulary.

## Chat modes and privacy

**Guided** uses report data, conversation rules, keyword and TF-IDF retrieval, and practice tasks. It handles greetings, score explanations, skill gaps, bullet ideas, learning plans, interview practice and comparisons. It has a limited vocabulary.

**Local AI** streams free-form answers through Ollama. The chat header shows the detected model. Greetings and numerical questions such as “Explain my score” use guided answers for consistency. A label below each reply identifies its source. Stop cancels an active response. If generation fails, the partial answer is replaced with a guided reply. A small model can make mistakes. Check claims and numbers before using any suggestion.

The browser holds recent messages and drafts in memory. The Python server processes uploaded files in memory and recomputes report facts on each question using the lexical matcher. The core coverage stays consistent even if individual semantic excerpts differ. The model receives selected excerpts and up to six previous messages. MiniLM receives text chunks. The app connects to Ollama only at `127.0.0.1:11434` and does not require a hosted API. Avoid putting sensitive information in prompts. The app has no analytics, database, cloud storage or saved chat history.

Close chat to keep the conversation on the same report. The trash icon clears messages. Loading another report or swapping drafts resets the conversation. **Clear session** or refreshing the page drops the current drafts and messages. Files you downloaded remain on disk.

## Setup checks

If chat shows **Guided** or the report shows **TF-IDF** alone after setup, start Ollama and check the installed names in a second terminal.

```powershell
ollama list
ollama pull all-minilm:l6-v2
ollama pull qwen2.5:1.5b
.\.venv\Scripts\python.exe check_ai.py
```

`check_ai.py` sends fictional text to the real local models. Look for two PASS lines. Refresh the page after setup and start a new analysis. The first model response can be slow on a CPU. Run `ollama pull qwen2.5:0.5b` as a smaller alternative on a machine without the larger model. The built-in preference order starts with 1.5B, then 3B, then 0.5B. If your system is short on memory you can close Ollama and reopen Matchlens in guided mode.

If PowerShell cannot find the launcher, run `dir` and check that you opened the folder containing `start.bat`. If the launcher cannot find Python, run `python --version` or use `py` in place of `python` in the manual setup below. No PowerShell activation script is needed.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

On macOS and Linux, run `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python app.py`. Local models use the same Ollama commands.

Use your own trusted files up to 5 MB, 15 PDF pages and 40,000 characters per text. Scans need OCR separately. Some columns, symbols, fonts, tables and line breaks may extract incorrectly. The checks evaluate text structure and cannot inspect margins or page design. The PDF exporter uses system fonts and may lack glyphs for some scripts.

## Tests and implementation

```powershell
.\.venv\Scripts\python.exe -m unittest -v
.\.venv\Scripts\python.exe benchmark.py
```

The test suite covers extraction, evidence, scoring, draft comparisons, API validation, PDF text and guided conversation. It simulates local model responses over loopback to test streaming, embeddings and interrupted downloads of response data. It does not evaluate model quality. Use `check_ai.py` for live inference. The small fictional benchmark compares excerpt retrieval against a word-only baseline. It is a regression example and cannot estimate real-world hiring accuracy.

- `app.py` serves the local API and launches the browser.
- `engine.py`, `review.py`, `documents.py` and `skills.txt` implement extraction and evidence matching.
- `coach.py` and `local_ai.py` provide grounded replies, prompt selection and the local model client.
- `pdf_report.py` builds searchable reports in memory.
- `index.html`, `styles.css`, `app.js` and `mark.svg` implement the interface without a frontend build step.
- `demo.json` and `backend-example.txt` contain fictional practice inputs.

