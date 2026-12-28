# Learning Notes

Every concept NoteMind uses, in one place, with where to find it. The phase summaries ([1](PHASE_1_SUMMARY.md) · [2](PHASE_2_SUMMARY.md) · [3](PHASE_3_SUMMARY.md) · [4](PHASE_4_SUMMARY.md) · [5](PHASE_5_SUMMARY.md) · [6](PHASE_6_SUMMARY.md)) tell the story in order.

---

## Streams and async

- **`async*` / `yield`:** a lazy, single-subscription producer. Nothing runs until someone listens; one listener, one answer. `lib/core/ai/fake_ai_service.dart`.
- **Cancellation lands at the next `yield`.** The `yield` doesn't return, and `try/finally` runs: that's where a real client closes its connection. A pending `await Future.delayed` still finishes first (§11.135).
- **Errors mid-stream** are error events after the data already sent: `throw` inside the generator, `onError` in the consumer.
- **Deltas vs snapshots:** send the next piece, accumulate on the consumer. `chunksOf` keeps whitespace so `join() == text`.
- **`Stream.multi`** for "the current value, then changes" without losing a change made right after listening (`SettingsRepositoryImpl.watch`, `combineLatest2`) (§11.99).
- **`StreamTransformer.fromHandlers`** to map errors without touching data or cancellation (`AiRepositoryImpl`).
- **drift streams:** every query can be `.watch()`ed; a write to a table re-runs every query on it, including through foreign keys (write propagation).

## State management (flutter_bloc)

- **Cubit by default** (intent methods), **Bloc where event timing matters** (`AssistantBloc`, `SearchBloc`).
- **`bloc_concurrency`:**
  - `restartable()` = `switchMap`: a new event cancels the running handler (one answer, one search at a time);
  - `droppable()`: ignore events while one runs (Save once);
  - a custom transformer: `restartable()(events.debounced(300 ms, immediately: empty))`.
- **`emit.forEach`** consumes a stream inside a handler; `onData` and `onError` map to states; a cancelled handler's `emit` is ignored.
- **Owning subscriptions:** a Cubit cancels them in `close()` and sets `_closing` first, so a late value can't emit after closing.
- **One-time effects** (a SnackBar, an announcement) as an effect field plus a counter, read by a `BlocListener`.
- **An app-wide Cubit above `MaterialApp`** (`SettingsCubit`, a lazy singleton) with `BlocSelector`, so only the appearance rebuilds the app.

## Persistence (drift, preferences)

- **Tables, DAOs, typed rows**, joins with `readTable`, records as row types (`HistoryRow`).
- **`AUTOINCREMENT`** so Undo can restore an id that can never be reused.
- **A table `CHECK`** as a last line of defence behind validation.
- **Foreign keys** with `KeyAction.setNull` / `cascade`, and `PRAGMA foreign_keys = ON` in `beforeOpen` (off by default per connection, §11.137).
- **Migrations:** `make-migrations` exports each schema; `stepByStep`; `SchemaVerifier.testWithDataIntegrity` with real rows.
- **Transactions** for "both or neither" (save a request and its response; delete a note and record its answers; Clear all data).
- **`LIKE` escaping** (`%`, `_`, `\`) for literal search.
- **Dates as UTC text** so they sort and compare the same in any time zone.
- **`SharedPreferencesWithCache`** opened before `runApp`, then synchronous: settings from the first frame.

## Dependency injection (get_it + injectable)

- `@injectable`, `@lazySingleton`, `@module` for third-party objects.
- `@preResolve` for async setup before `runApp` (preferences, `PackageInfo`, the wallpaper's colors).
- `@factoryParam` × 2 (the note and the tool for `AssistantBloc`).
- `@disposeMethod` (`SettingsCubit.close`) and `getIt.reset()` for clean tear-downs.
- A rule: `getIt` only in `main.dart`, `app/`, `di/` and Pages; everything else gets constructor injection.

## Navigation (go_router)

- Typed routes with `go_router_builder`; a `StatefulShellRoute` for tabs that keep their state.
- Child routes (a note's editor and assistant); `int` path parameters; query parameters (`?action=`).
- Order matters: `/notes/new` before `/notes/:noteId` (§11.131).
- Deep links without a back stack get a Close button.
- A page's result (`Deletion`) so the screen beneath can offer Undo.

## UI and Flutter

- **`material_ui`** (Material 3 as a package); a seed `ColorScheme`, or `ColorScheme.fromSeed` from the wallpaper's color (`dynamic_color`, Android 12+).
- **Theme tokens:** spacing, radius, icon sizes, motion; screens never hard-code colors.
- **`Dismissible` + `confirmDismiss`** for swipe-to-delete with Undo, plus a custom semantics action for screen readers.
- **A `ScaffoldMessenger` per tab**, so a SnackBar belongs to the tab that showed it.
- **`MinuteClock`:** rebuild relative times on the minute, from an injected `Clock`.
- **`HighlightedText`** with `TextSpan`s for search matches; an excerpt around the match.
- **Motion:** `AnimationController.repeat(reverse:)` for the cursor; `AnimatedSwitcher` and `AnimatedSize` for state changes; all off with `MediaQuery.disableAnimationsOf` (and no zero-duration `AnimatedSize`, §11.139).
- **Large text:** controls stack past 130 % (`prefersStackedLayout`); `SegmentedButton`s turn vertical.

## Accessibility

- **No live region on streaming text;** one `SemanticsService.sendAnnouncement` when the answer completes or fails (none for a user's own Stop).
- `ExcludeSemantics` for the cursor; a note card is one `Semantics` button (`excludeSemantics`, its own tap, a Delete custom action).
- WCAG AA contrast checked in tests, both themes; 48 × 48 tap targets; every control labelled.
- Reduced motion: a steady cursor, instant transitions.

## AI concepts

- **Extractive vs generative:** the summary selects sentences; it can't invent one.
- **Retrieval-grounded answers:** Ask finds the sentences sharing the most words with the question and quotes them, or refuses.
- **Determinism** as a testing strategy; **provenance** (what produced an answer) in the history.
- **Streaming UX:** a cursor, Stop, partial answers that are kept but never saved, failure with Retry.
- **The swap path:** `RemoteAiService` streaming server-sent events from *your* backend, which holds the key. See [AI_SIMULATION.md](AI_SIMULATION.md).

## Testing

- `fakeAsync` for exact timing; real time where a transformer needs the root zone (§11.29).
- `bloc_test`, `MockBloc` / `MockCubit` with `whenListen`, `mocktail`.
- drift in memory, migrations with generated old schemas.
- The real DI graph in flow tests (`pumpNoteMind`), with `runAsync` around database writes (§11.27).
- Accessibility guidelines (`meetsGuideline`) in a tour of every screen.
- Architecture tests that read imports.
- Mutation passes: break a rule, expect a test to fail. See [TESTING.md](TESTING.md).
