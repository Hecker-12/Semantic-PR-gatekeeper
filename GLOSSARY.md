# Semantic PR Risk & Architecture Gatekeeper

Deterministic architectural verification and advisory intent checking for pull requests.

## Language

**Workspace Snapshot**:
The deterministic set of checked files, excluded paths, warnings, metadata blobs, and non-source records collected from either a local directory or a single git commit tree.
_Avoid_: Scan result, file dump, repo state

**Language Profile**:
The single declaration of what a supported language can check and how its source files, metadata files, and **Project Context** are classified and built.
_Avoid_: Language flags, language config, feature matrix

**Project Context**:
Language-specific repository metadata parsed from non-source files (such as `tsconfig`, `jsconfig`, and `package.json`) that static import resolution consumes without touching the filesystem.
_Avoid_: Extra kwargs, resolver options, manifest bag

**Inline Suppression**:
A per-line `gatekeeper-ignore` source comment naming a rule and justification to override it in place, distinct from config-level `exclude` globs that skip files globally (currently reported for human approval only).
_Avoid_: Ignore pragma, inline exclusion, bypass comment
