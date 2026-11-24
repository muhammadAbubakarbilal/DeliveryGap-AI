# Prompt and Model Experimentation

## Implemented

- Fixed named prompt versions for analysis and decomposition.
- Prompt SHA-256 values frozen into operations.
- Configured completion-model selection from server settings.
- Embedding model and representation-version identity.
- Configurable candidate limits and RRF constant.
- Lexical, semantic, hybrid and all-method evaluation modes.
- Retrieval-only experiments without completion calls.
- Repeatable source-manifest and configuration SHA-256 values.
- Side-by-side saved experiment comparison in the Evaluation Lab.

## Promotion controls

No experimental prompt or model is promoted automatically. Production prompt/model selection is server configuration. Historical runs retain their prompt hashes and configuration.

## Limitations

The repository does not yet maintain a database of editable prompt-template history with author, purpose and change-description records. It records the deployed template identifier/hash used by each run. Multi-provider/model deployment comparisons require external provider support and credentials.
