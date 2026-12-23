# Semantic PR Risk & Architecture Gatekeeper — Master Project Plan

## 1. Executive Summary

### The Problem
With the rapid adoption of AI coding agents (Codex, Antigravity, Claude Code, Cursor), code generation speed has outpaced human review capacity. Agent-generated Pull Requests (PRs) frequently pass unit tests and look syntactically clean while hiding severe structural issues:
* **Architectural Drift:** Bypassing service layers, leaking database models into API routes, or introducing circular dependencies.
* **Code Bloat & Duplication:** Reinventing existing utility functions instead of reusing repo helpers.
* **High Blast Radius Changes:** Modifying heavily depended-upon core functions without flagging downstream impact.
* **Intent Mismatch & Test Cheating:** Making unrelated "drive-by" refactors, or weakening/deleting assertions just to make CI pass.

### The Solution
The **Semantic PR Risk & Architecture Gatekeeper** is a **neuro-symbolic** GitHub App and CLI tool that intercepts PRs before a human reviewer ever sees them. Instead of dumping raw `git diff` text into an LLM, it uses deterministic compiler and graph algorithms (Tree-sitter ASTs + Dependency Graphs) to compute hard structural facts first, and reserves the LLM strictly for semantic verification (*Intent vs. Diff*).

---

## 2. System Architecture

The system operates as a 5-stage pipeline that can be triggered either locally via CLI (`gatekeeper check`) or automatically on GitHub via Webhooks (`pull_request.opened`, `pull_request.synchronize`).

```text
[GitHub PR Webhook / Local CLI]
              │
              ▼
┌────────────────────────────────────────────────────────┐
│ Stage 1: Ingestion & Diff Extraction                   │
│ - Extracts PR Title, Description, Linked Issue (Intent)│
│ - Extracts git diff hunks & modified file list         │
└────────────────────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│ Stage 2: Deterministic AST & Graph Engine              │
│ - Tree-sitter incremental parsing of changed files     │
│ - Updates cached SQLite/NetworkX Dependency Graph      │
│ - Runs: Tarjan's SCC, Layer Rules, Blast Radius        │
└────────────────────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│ Stage 3: Semantic Duplication Detector                 │
│ - Extracts newly added function signatures & bodies    │
│ - Queries ChromaDB vector index of existing helpers    │
│ - Flags cosine similarity > 0.85                       │
└────────────────────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│ Stage 4: LLM "Intent vs. Diff" Verifier                │
│ - Receives compressed payload (Intent + Graph Delta +  │
│   High-Risk Hunks + Test Diffs)                        │
│ - Outputs strict JSON (Scope Creep, Test Cheating)     │
└────────────────────────────────────────────────────────┘
              │
              ▼
┌────────────────────────────────────────────────────────┐
│ Stage 5: Gatekeeper Action & Scoring Layer             │
│ - Computes Composite Risk Score (0 - 100)              │
│ - Posts collapsible PR Scorecard Comment               │
│ - Sets GitHub Check Run (Pass / Neutral / Block)       │
└────────────────────────────────────────────────────────┘
```

---

## 3. Detailed Feature Breakdown

### 3.1 Dual Execution Modes
* **Local CLI (`gatekeeper`):** Developers run `gatekeeper check --base main` in their terminal before pushing AI-generated code. Outputs a rich, color-coded terminal table with violations and risk scores.
* **GitHub App (CI/CD):** Automatically listens to PR webhooks, runs asynchronously in the background, posts a structured Markdown scorecard as a PR comment, and updates the GitHub Check Run status to block merges on critical violations.

### 3.2 Incremental AST & Dependency Graph Engine
* Parses repository source files into Abstract Syntax Trees (ASTs) using **Tree-sitter**.
* Extracts nodes (`File`, `Class`, `Function`) and directed edges (`IMPORTS`, `CALLS`, `INHERITS`).
* **Incremental Caching:** Stores the base branch graph in SQLite keyed by commit SHA. On a PR update, only the files present in `git diff` are re-parsed and patched into the graph, keeping latency low even on large repositories.

### 3.3 Deterministic Architecture Rule Enforcement
* Reads a repository-level `architecture.yaml` configuration file defining allowed and forbidden dependencies between directories/modules.
* **Layer Bypass Detection:** Flags any import edge that violates the declared architecture (e.g., `routes/` importing directly from `repositories/` instead of `services/`).
* **Circular Dependency Detection:** Runs Tarjan's Strongly Connected Components (SCC) algorithm on the updated import graph to detect any newly introduced import cycles ($|SCC| > 1$).

### 3.4 Blast Radius & Composite Risk Scoring
* Computes the **fan-in** (in-degree) and transitive dependents of every modified function/file.
* Calculates a deterministic **Composite Risk Score** $R \in [0, 100]$:

$$R = \min\left(100, \; w_1 \cdot V_{\text{arch}} + w_2 \cdot B_{\text{norm}} + w_3 \cdot D_{\text{dup}} + w_4 \cdot S_{\text{llm}}\right)$$

Where:
* $V_{\text{arch}}$ is the weighted count of hard architectural and circular dependency violations.
* $B_{\text{norm}}$ is the normalized blast radius score based on the number of downstream callers impacted.
* $D_{\text{dup}}$ is the count of flagged semantic duplicate helpers.
* $S_{\text{llm}}$ is the semantic risk score returned by the Intent vs. Diff verifier (scope creep, test cheating).

### 3.5 Semantic Duplicate Helper Detection
* Maintains a lightweight vector index of all existing functions/helpers in the repository.
* When a PR introduces a new function, it strips comments/formatting, embeds the signature + docstring + normalized body, and computes cosine similarity against existing functions:

$$\text{similarity}(A, B) = \frac{A \cdot B}{\|A\| \|B\|}$$

* If $\text{similarity} \ge 0.85$ (configurable), it flags the new function and links directly to the existing helper to prevent code bloat.

### 3.6 LLM "Intent vs. Diff" & Anti-Test-Cheating Verifier
* **Context Pruning:** Instead of sending the entire diff, sends only:
  1. PR Title, Description, and Linked Issue (the *Intent*).
  2. Graph Delta (files added/modified, new edges, blast radius summary).
  3. High-risk code hunks and test file diffs.
* **Checks Performed:**
  * **Intent Alignment:** Does the structural change match what was requested?
  * **Scope Creep:** Did the agent silently refactor unrelated modules?
  * **Test Integrity:** Did the agent delete assertions, broaden `try/except` blocks to swallow errors, or mock out the core logic being tested?

### 3.7 Alert-Fatigue Controls & Governance
* **Hard vs. Soft Rules:** Only deterministic architectural violations (e.g., forbidden imports, circular dependencies) can **block** a PR merge. Semantic warnings (e.g., potential duplicates, minor scope creep) post warnings without blocking.
* **Inline Suppression:** Supports `# gatekeeper-ignore: <rule-id> -- <reason>` so developers can intentionally override a rule with an auditable justification.

### 3.8 Interactive Graph-Diff Visualizer (Bonus / Demo UI)
* A lightweight web dashboard that renders the **Before vs. After** dependency subgraph for a PR, highlighting newly added edges in green, deleted edges in gray, and illegal/circular edges in red.

---

## 4. Detailed Tech Stack

| Component | Technology | Rationale |
| :--- | :--- | :--- |
| **Core Language** | **Python 3.11+** | Best ecosystem for AST parsing, graph algorithms, embeddings, and LLM orchestration. |
| **AST Parsing** | **`tree-sitter`** (`tree-sitter-python`, `tree-sitter-typescript`) | Fast, incremental, fault-tolerant, and language-agnostic. Industry standard used by GitHub and modern IDEs. |
| **Graph Engine** | **`NetworkX`** | Native support for Tarjan's SCC (`strongly_connected_components`), shortest paths, and centrality/in-degree metrics. |
| **Graph Persistence** | **`SQLite`** (via `SQLAlchemy` or raw `sqlite3`) | Zero-setup, fast local persistence for caching base-branch graphs by commit SHA. |
| **Semantic Search** | **`ChromaDB`** + **`sentence-transformers`** (`all-MiniLM-L6-v2` or `jina-embeddings-v2-base-code`) | Runs locally with zero API cost for embedding function bodies and detecting duplicates. |
| **LLM Layer** | **Gemini 2.5 Flash** via **`LiteLLM`** | Fast, cost-effective, strong structured JSON output support. Using `LiteLLM` keeps the architecture provider-agnostic. |
| **Backend / Webhooks** | **`FastAPI`** + **`Uvicorn`** + **`PyGithub`** | Async webhook processing, automatic OpenAPI docs, clean GitHub App JWT authentication and Check Run management. |
| **CLI Framework** | **`Typer`** + **`Rich`** | Clean CLI ergonomics with rich terminal tables, progress spinners, and formatted diffs. |
| **Dashboard UI (Optional)** | **`React`** + **`Tailwind CSS`** + **`Cytoscape.js`** | `Cytoscape.js` is purpose-built for interactive directed graph visualization. |
| **Deployment / DevOps** | **`Docker`** + **`Docker Compose`** + **`GitHub Actions`** | Reproducible local and cloud deployment; easy to demo via `ngrok` or Render/Railway. |

---

## 5. Data Models & Configuration Schemas

### 5.1 Repository Rules (`architecture.yaml`)
```yaml
version: "1.0"
language: "python"

layers:
  api:
    paths: ["src/routes/**", "src/controllers/**"]
  services:
    paths: ["src/services/**"]
  repositories:
    paths: ["src/repositories/**", "src/db/**"]
  utils:
    paths: ["src/utils/**"]

rules:
  - id: "no-api-to-db"
    description: "API routes must not directly import repositories or DB models."
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"

  - id: "no-circular-imports"
    description: "Prevent circular dependencies across all modules."
    check: "circular_dependency"
    severity: "blocking"

  - id: "no-duplicate-helpers"
    description: "Flag new functions that duplicate existing utilities."
    similarity_threshold: 0.85
    severity: "warning"
```

### 5.2 SQLite Graph Cache Schema
```sql
CREATE TABLE commits (
    commit_sha TEXT PRIMARY KEY,
    repo_name TEXT NOT NULL,
    indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE nodes (
    id TEXT PRIMARY KEY,          -- e.g., "src/services/checkout.py::calculate_total"
    commit_sha TEXT NOT NULL,
    file_path TEXT NOT NULL,
    node_type TEXT NOT NULL,      -- 'FILE', 'CLASS', 'FUNCTION'
    name TEXT NOT NULL,
    layer TEXT,                   -- Mapped from architecture.yaml
    code_hash TEXT,
    FOREIGN KEY (commit_sha) REFERENCES commits(commit_sha)
);

CREATE TABLE edges (
    source_id TEXT NOT NULL,
    target_id TEXT NOT NULL,
    edge_type TEXT NOT NULL,      -- 'IMPORTS', 'CALLS'
    commit_sha TEXT NOT NULL,
    PRIMARY KEY (source_id, target_id, edge_type, commit_sha)
);
```

### 5.3 LLM Structured Output Schema (Pydantic)
```python
from pydantic import BaseModel, Field
from typing import List, Literal

class IntentVerificationResult(BaseModel):
    intent_alignment: Literal["aligned", "partial", "mismatched"]
    intent_summary: str = Field(description="1-2 sentence summary of what the PR actually does.")
    scope_creep_files: List[str] = Field(description="Files modified that are unrelated to the PR intent.")
    test_cheating_flags: List[str] = Field(description="Detected weakened assertions, deleted tests, or swallowed exceptions.")
    semantic_risk_score: int = Field(ge=0, le=100)
    reviewer_focus_points: List[str] = Field(description="Top 3 things the human reviewer should verify.")
```

---

## 6. Project Folder Structure

```text
semantic-pr-gatekeeper/
├── .github/workflows/          # CI tests for the gatekeeper itself
├── src/
│   └── gatekeeper/
│       ├── cli.py              # Typer CLI entry point
│       ├── server.py           # FastAPI GitHub Webhook server
│       ├── config.py           # architecture.yaml parser & validator
│       ├── ingestion/
│       │   ├── git_diff.py     # Local git diff extractor
│       │   └── github_api.py   # PyGithub PR fetcher & Check Run poster
│       ├── graph/
│       │   ├── parser.py       # Tree-sitter AST extractor
│       │   ├── builder.py      # NetworkX graph builder & incremental updater
│       │   ├── cache.py        # SQLite graph persistence
│       │   └── analyzer.py     # Tarjan SCC, layer rules, blast radius
│       ├── semantic/
│       │   ├── deduplicator.py # ChromaDB + sentence-transformers helper index
│       │   └── verifier.py     # LiteLLM Intent vs. Diff verifier
│       └── scoring/
│           ├── calculator.py   # Composite risk score formula
│           └── formatter.py    # Markdown PR scorecard & Rich CLI renderer
├── dashboard/                  # Optional React + Cytoscape.js graph viewer
├── benchmarks/                 # Synthetic PR violation dataset & eval scripts
├── tests/                      # Unit & integration tests (pytest)
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── README.md
```

---

## 7. 12-Week Semester Implementation Roadmap

### Phase 1: Core Deterministic Engine & CLI (Weeks 1–4)
* **Week 1:** Project setup (`pyproject.toml`, `pytest`, Docker). Implement `architecture.yaml` parser and local `git diff` extractor.
* **Week 2:** Build Tree-sitter AST parser for Python to extract imports, classes, functions, and function calls.
* **Week 3:** Build `NetworkX` dependency graph + `SQLite` caching. Implement Tarjan's SCC (circular imports), layer violation checks, and blast radius (in-degree) calculation.
* **Week 4:** Build `Typer` + `Rich` CLI (`gatekeeper check`). Test on 2–3 real open-source Python repositories.

### Phase 2: Semantic Layer & GitHub App (Weeks 5–8)
* **Week 5:** Implement `ChromaDB` + `sentence-transformers` function indexer and semantic duplicate helper detector.
* **Week 6:** Build the Context Pruner and `LiteLLM` Intent vs. Diff verifier with strict Pydantic JSON outputs and anti-test-cheating prompts.
* **Week 7:** Implement Composite Risk Scoring, inline suppression (`# gatekeeper-ignore`), and Markdown PR scorecard generator.
* **Week 8:** Build `FastAPI` webhook server, register the GitHub App, verify webhook signatures (HMAC-SHA256), and post live PR comments + Check Runs.

### Phase 3: Benchmarking, Polish & Demo UI (Weeks 9–12)
* **Week 9:** Add TypeScript support via `tree-sitter-typescript` (optional stretch goal) and optimize incremental graph updates for large repos.
* **Week 10:** Build the **Benchmark Suite** (30–50 synthetic agent-style PRs with injected violations) and run comparative evaluations against a raw-diff LLM baseline.
* **Week 11:** Build the lightweight React + Cytoscape.js Graph-Diff Visualizer for the final presentation.
* **Week 12:** Finalize documentation, record a 3-minute end-to-end demo video, and prepare presentation slides + resume bullet points.

---

## 8. Benchmarking & Evaluation Plan (For Resume Metrics)

To prove the system works quantitatively (crucial for both college grading and technical interviews), evaluate the Gatekeeper against a **Raw-Diff LLM Baseline** (sending the raw `git diff` directly to the same LLM):

1. **Synthetic Benchmark Dataset:** Take 3 open-source Python repos (e.g., FastAPI-based backends) and create 40 synthetic PRs containing ground-truth labels for:
   * 10 Layer-bypass violations
   * 10 Circular dependency introductions
   * 10 Duplicate helper functions
   * 10 Intent mismatches / weakened unit tests
2. **Metrics to Measure:**
   * **Precision & Recall** on architectural violations (Target: $>95\%$ recall on deterministic rules vs. $\sim 40-50\%$ for raw-diff LLM).
   * **Token Reduction (%)** achieved by graph-guided context pruning compared to raw-diff prompting.
   * **P95 End-to-End Latency** (seconds) for incremental PR analysis vs. full-repo re-indexing.

---

## 9. Key Engineering Trade-offs & Edge Cases

* **Dynamic Imports & Reflection:** Static AST parsing cannot resolve runtime imports (`importlib.import_module()`, `getattr()`). The parser flags these as `UNRESOLVED_DYNAMIC_EDGE` warnings and forwards only those lines to the LLM layer.
* **Webhook Idempotency & Concurrency:** Rapid commits to a PR can trigger overlapping webhooks. Use commit SHA deduplication and an async task queue (or FastAPI `BackgroundTasks` keyed by PR ID) so stale runs are canceled or ignored.
* **Security:** Verify GitHub webhook payloads using `X-Hub-Signature-256` before processing, and never execute untrusted PR code (all analysis is strictly static + LLM).