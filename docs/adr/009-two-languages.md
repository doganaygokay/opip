# ADR 009: English and Turkish interface

Status: accepted, 2026-12-17. Requested by the user.

## Context

The interface was English only. The user wants Turkish next to it, chosen in the top bar, for all
existing and future pages.

## Decision

- The English text is the key: `t("Calculate forecast")`. Code stays readable, and text without a
  translation appears in English instead of as a code. Turkish is in `src/i18n/tr.ts`.
- No library. Two languages need a lookup, gaps and a plural, which are about 100 lines.
- The choice is stored in the browser. Changing it reloads the page, so texts may be constants of a
  module. Without a choice, the language of the browser decides.
- The backend answers in English only. `src/i18n/messages.tr.ts` translates its messages by template.
  Logs, the API, CSV headers and YAML comments stay English.
- Numbers, dates and percentages follow the language. Number fields accept a decimal comma and a point.

## Consequences

- Changing an English text means changing its key in `tr.ts`.
- A new backend message that users can see needs a line in `messages.tr.ts`; otherwise it appears in English.
- The choice is not shared between browsers, because there are no user accounts yet.
