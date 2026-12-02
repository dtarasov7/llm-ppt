# Changelog

## [1.6.0] - 2026-10-13

### Added

- External `llm-tui.yaml` configuration for settings, backend profiles and
  system prompts. Select files with `--config` or `LLM_TUI_CONFIG`, with field
  and duplicate-key validation; YAML is read with PyYAML (`requirements.txt`).

### Fixed

- Installation instructions, setting locations and value examples in both
  READMEs now match the YAML configuration.

## [1.5.0] - 2026-10-13

- Removed the duplicate `/clear` command; use `/new`. Its help now describes
  archiving the current session and starting a new one.

- `/new` preserves Ctrl+P/N input history. New `/history clear`
  clears it without changing the conversation or archives; the clearing
  command itself is omitted from history.

### Added

- Mouse-wheel transcript scrolling through curses and SGR/X10: three lines
  per step, retaining focus/input and pausing/resuming auto-follow.
- Model-directed search: `--web auto|off`, `/web auto|off`, SearXNG URL via
  `--searxng-url`, with session and archive persistence.
- Streamed `web_search`/`web_read` calls, a bounded multi-step loop, Esc
  cancellation, public page-address checks and download limits.
- Source-marker links, web evidence/call metadata and token usage across
  every LLM round.

### Fixed

- Idle Ctrl+C no longer quits TUI, avoiding accidental exits from layout
  utilities. Unknown Esc/control-key combinations do not trigger quit.
- Web-search progress and citation warnings appear before the associated
  answer, keeping the final answer last in the transcript.

## [1.4.0] - 2026-10-07

### Added

- An `ollama` profile using the OpenAI-compatible API on port 11434.
- Strata sampling defaults: temperature 0.6, top_p 0.95, top_k 20;
  `/sampling` overrides, effective-value display and `reset`/`server`
  restoring TUI defaults.

## [1.3.0] - 2026-10-07

### Added

- A `vllm-main` connection example in `BACKENDS` with a server URL,
  authentication through `VLLM_API_KEY` and automatic model selection.
- Strata displays measured `last` context from the latest completed attempt
  usage alongside the estimated `next` request context.
- Dedicated Strata adapter with context discovery from model metadata or `/props`,
  sampling validation and estimated counts without requesting `/tokenize`.
- Strata `/thinking none|low|medium|high` levels through `reasoning_effort`,
  session persistence and Tab completion; `on`/`off` map to `high`/`none`.

## [1.2.0] - 2026-10-05

### Added

- Manual answer selection for context: `/context answers`, `exclude N...`,
  `include N...` and `keep-last`. User requests and the full transcript are
  retained; selection persists in sessions and archives without altering spent
  token totals. Answer headings display numbers and an exclusion marker.

### Fixed

- Tab completion and unique-prefix execution for `/context` subcommands,
  including `ans`/`answ` for `answers`. Ambiguous prefixes preserve the input
  and display candidates without performing an action.

## [1.1.0] - 2026-10-05

### Added

- Cumulative input/output token usage (`IN`/`OUT`) in the status line and `/tokens`
  details for the last request and current session. Counts restore with the
  conversation and include previous retry attempts; missing server statistics
  are marked with `?` or `+?`.
- `/system show [ROLE]` to inspect the active or specified prompt without changing
  the role or interrupting generation, with Tab completion for the role.

### Changed

- Successfully executed commands typed in the editor are saved alongside requests
  in persistent Ctrl+P/Ctrl+N history.
- Alt+Enter replaces Ctrl+Enter for sending requests and executing commands.
  Ctrl+G remains available; Enter inserts a newline. Legacy Escape-prefixed Enter,
  CSI-u and modifyOtherKeys encodings are supported. PuTTY users must disable
  `Window → Behaviour → Full screen on Alt-Enter` if enabled.
- One system role is selected at a time; additional requirements belong in the task
  text. Older sessions with combined roles restore the first role and retain the
  conversation, with a warning in the log.
- Keyboard disambiguation is enabled in terminals supporting kitty/CSI-u, with the
  previous mode restored on exit.

### Fixed

- Repeated usage updates replace an attempt's token counts without double counting;
  partial updates retain previously received usage fields.

## [1.0.0] - 2026-10-04

First release of llm-tui, a terminal client for engineering conversations with local LLMs.

### Added

- Single executable Python 3.8+ script using the standard library and curses.
- llama.cpp and vLLM backends, model selection, streamed responses, cancellation and retry.
- Automatic context discovery, token counting, response token reservation and history trimming.
- System roles, sampling settings and model thinking controls where supported.
- Full reasoning display or an animated Thinking indicator with character count and elapsed time.
- Session restoration, archives, input history and draft persistence.
- UTF-8 source files, aliases and per-request attachments with optional line ranges.
- Transcript navigation and text selection across multiple screens; clipboard transfer through local utilities or OSC52.
- Saving selections with `f` to `save-<date-time>.clb` files; answer and code block export without overwriting existing files.
- Russian help and shortcuts supporting Russian keyboard layouts and Caps Lock.
- Configurable storage, data and log directories; session locking, atomic saves and rotating logs.
- Version displayed in the TUI header and available through `--version`.
- Built-in headless checks through `--self-test`.

### Fixed

- Function keys preserve panel focus; new requests remain visible after command output.
- llama.cpp router context discovery and token counting use the selected model. Metadata requests allow time for model loading.
- Command results and notifications scroll to their final line. Manual scrolling remains stable across redraws and streamed response updates.
