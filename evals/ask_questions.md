# Questions for "Ask my notes"

30 questions to all 174 notes: the library and the 16 made-up notes in `notes.md`. For 8 of them the notes have no answer, and the AI must say so.

- **answer:** what a good answer must say, in any wording. More is fine when the notes say it too.
- **note:** where the answer is. With **also**, another note answers it too. With **and**, the answer needs that note as well.
- **before** and **said:** the question and answer just before a follow-up.
- **old:** words that are only in the answer before. An answer that has them again repeats the old one. Not on 22 and 31, where the old answer can belong to the new one.
- **near:** a note about the same topic that does not have the answer. A trap for the AI.

Correct anything: a question you would never ask, a wrong or missing answer, or a follow-up that sounds strange. Keep the form of the lines, because a script reads them.

Written before the AI answered any of them. The search was already tried on 15 of them, because they are also in `search_questions.md`. Two of those are its misses: 6 and 17.

31 to 34 were added after the first two runs, because the follow-ups 19 to 22 also work without the question before them. These don't. They are counted apart, so the first 30 can still be compared.

35 to 37 were added on 30 December 2026. They come after a question about something else, because the AI answered the old question again when the first call was too slow. They are counted with 31 to 34.

## Learning notes, asked in English

1. Why do two database transactions wait for each other until one gets killed, and how do I prevent it?
   - answer: Each one holds a lock that the other one wants. Everyone has to lock the rows in the same order.
   - note: devjourney > Deadlocks
   - also: devjourney > One lock order
2. Why does Excel show strange letters when I open my exported file?
   - answer: The file doesn't start with a UTF-8 BOM.
   - note: spendwise > CSV for Humans (Phase 7)
3. What happens when a thief uses a stolen refresh token?
   - answer: When a token is used again after it was replaced, all tokens of that login are revoked, and the answer is 401.
   - note: spendwise > Refresh Tokens and Rotation (Phase 8A)
4. When is BRIN better than a B-tree?
   - answer: When the index has to be very small and the rows are stored in the order of the column, such as dates.
   - note: devjourney > BRIN
5. What should happen to the buttons when the user makes the text very big?
   - answer: They go below each other, from 130 percent.
   - note: notemind-flutter > UI and Flutter

## Learning notes, asked in Roman Urdu

6. User ne naya sawal likh diya, purana jawab kaise rokun?
   - answer: Purana task cancel karna hai. Flutter mein `restartable()` ye khud karta hai. Ek platform kaafi hai.
   - note: notemind-ios > Cooperative cancellation, end to end
   - also: notemind-ios > Structured concurrency in a view model
   - also: notemind-flutter > State management (flutter_bloc)
   - also: notemind-flutter > Streams and async
7. Har mahine ki 31 ko payment hoti hai, chotay mahine mein kis din hogi?
   - answer: Mahine ke aakhri din, jaise 28 February.
   - note: spendwise > Recurring Dates: Compute From the Anchor (Phase 6)
8. Ghalat email aur ghalat password pe same message kyun dikhate hain?
   - answer: Taake koi ye na jaan sake ke kaunsi email registered hai.
   - note: spendwise > User Enumeration and Timing (Phase 2)
9. Docker har dafa sab kuch dobara install kyun karta hai?
   - answer: Code pehle copy ho raha hai. Pehle `requirements.txt` copy aur install karo, phir code.
   - note: spendwise > Docker and Compose (Phase 7)
10. Logs mein kya nahi likhna chahiye?
    - answer: Secrets aur personal data, jaise Authorization header, body aur query string.
    - note: spendwise > Logging and Request IDs (Phase 7)
    - also: spendwise > The Mobile Client Side (Phase 8A, in the SpendWise Android app)

## My notes, asked in English

11. Who can't eat nuts?
    - answer: Hamza.
    - note: mine > mix-3
12. How do shopkeepers remember who hasn't paid yet?
    - answer: They write it in a notebook.
    - note: mine > ru-4
13. Is the order for the chairs confirmed?
    - answer: No, or the note doesn't say so. The colour still has to be chosen.
    - note: mine > trick-1
14. What has to be done by Friday?
    - answer: The API has to be ready, the biryani has to be ordered, and the advance for the hall has to be paid.
    - note: mine > ru-1
    - and: mine > mix-3
    - and: mine > ru-3

## My notes, asked in Roman Urdu

15. Mera BP kitna tha?
    - answer: 138 over 88.
    - note: mine > en-5
16. Ammi ke passport ka kya masla hai?
    - answer: June mein khatam ho raha hai, is liye six month rule check karna hai.
    - note: mine > en-3
17. Launch late kyun hua?
    - answer: Harbour Foods ki nayi packaging late hai.
    - note: mine > en-1
18. Demo kab hai?
    - answer: Pakka nahi. Manager ne 28 kaha, mujhe 30 yaad hai.
    - note: mine > ru-5

## Follow-ups

19. Aur uski last date?
    - before: Bijli ka bill kitna aaya?
    - said: 8,450.
    - old: 8,450
    - answer: 18 tareekh.
    - note: mine > ru-2
20. And how many people fit in it?
    - before: How much is the wedding hall?
    - said: 280,000.
    - old: 280,000
    - answer: 350.
    - note: mine > ru-3
21. Aur unhon ne salary pe kya kaha?
    - before: Berlin wali company ne kis cheez ke baare mein poocha?
    - said: Offline sync ke baare mein.
    - old: offline sync
    - answer: Kuch nahi kaha.
    - note: mine > mix-4
22. Is it also faster?
    - before: Which index is much smaller than a B-tree for a table sorted by date?
    - said: BRIN.
    - answer: No, a B-tree on the date is still a little faster.
    - note: devjourney > BRIN

## Not in the notes

23. Which airline am I flying with to Istanbul?
    - near: mine > en-3
24. How much did I pay for my laptop?
    - near: mine > mix-5
25. Bhai ki shaadi kis tareekh ko hai?
    - near: mine > ru-3
26. Doctor ka naam kya hai?
    - near: mine > en-5
27. How do I send a push notification with Firebase?
    - near: spendwise > Server-Calculated Screens on a Phone (Phase 8B)
28. Biryani banane ka tareeqa kya hai?
    - near: mine > mix-3
29. Apple har sale se kitna commission leta hai?
30. How do I set up a Kubernetes cluster?
    - near: spendwise > Background Jobs (Phase 6)

## Harder follow-ups

31. Aur pehle kab tha?
    - before: Harbour Foods ka launch kab hai?
    - said: 24 March.
    - answer: 10 March.
    - note: mine > en-1
32. And how many people are coming?
    - before: Who will bring the cake on Saturday?
    - said: Zara.
    - old: Zara
    - answer: 12.
    - note: mine > mix-3
33. Aur online?
    - before: Nayi laptop battery kitne ki hai?
    - said: Service centre mein 32,000 ki.
    - old: 32,000
    - answer: 24,000, lekin warranty nahi hai.
    - note: mine > mix-5
34. Does it renew by itself?
    - before: How long is the SSL certificate valid?
    - said: 90 days.
    - old: 90
    - answer: Yes, it renews automatically, but I should check once.
    - note: mine > mix-2

## A new topic after a question

35. Bijli ke bill ki last date kya hai?
    - before: Nayi laptop battery kitne ki hai?
    - said: Service centre mein 32,000 ki.
    - old: 32,000
    - answer: 18 tareekh.
    - note: mine > ru-2
36. What do I have to do for the Berlin company tonight?
    - before: When is the launch with Harbour Foods?
    - said: 24 March.
    - old: 24 March
    - answer: Send a thank you email.
    - note: mine > mix-4
37. Mera passport kab tak theek hai?
    - before: How long is the SSL certificate valid?
    - said: 90 days.
    - old: 90
    - answer: 2029 tak.
    - note: mine > en-3
