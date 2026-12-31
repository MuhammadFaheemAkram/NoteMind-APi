# Learning notes

What I learned about AI engineering in this project, in my own words.

## Come back to this

Topics I skipped. For each one: explain it back in my own words, then move it up.

- [ ] **Streaming** (phase 1). What does it improve for the user, and what not? Why can't a failure half-way be a 500? What has to happen when the user leaves early, and why?
- [ ] **Baselines and blind marking** (phase 2). Why compare with the old engine at all? Why hide who wrote what? Why is 28 against 27 not a real difference, when 28 against 17 is?
- [ ] **Quotes, recall and precision** (phase 3). What does the quote check protect us from? Why does it not show a task that was forgotten? Why do we need two numbers and not one?
- [ ] **Embeddings and splitting** (phase 4). Why does "How does a blind person use the app?" find the note about accessibility, when they share no real word? Why does a note about many topics land low? What goes wrong with pieces of 200 letters, and what with 10,000? Why does a new model mean indexing everything again?
- [ ] **Search quality** (phase 5). Why did the search miss "User ne naya sawal likh diya, purana jawab kaise rokun?" and "Launch late kyun hua?", and what do the two have in common? Why did words and meaning together lose to meaning alone? When would the word search win? Why not try ten more settings on the same 30 questions?
- [ ] **RAG** (phase 6). What happens between the question and the answer? Why not just send all notes to the AI? When an answer is wrong, how do you see if the search or the writing failed? Why does a grader need my marks first? Why can the same code score 24 and 27?
- [ ] **MCP** (phase 14). In Ask, our code decides what happens. Who decides with MCP, and who writes the answer? Why is the description of a tool really a prompt? The tools are marked as read-only: why does the database refuse writes too? To try: make the description of `search_notes` just "Search.", and ask in a new session.
- [ ] **Speech to text** (phase 12). Why do two models work on one recording, and not one? Why does the score count names, numbers and dates, and not every word? Why is 96% against 92% no real difference here? Why did naming the language before each sentence help, when more rules didn't?
