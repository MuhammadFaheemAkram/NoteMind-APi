"""
Mark 15 answers about all notes.

    python -m evals.mark_ask

Type y when the answer is right, and n when it is not. Right means: it says what the right answer
says, and adds nothing that is not in the notes. Type s to skip one when you don't know the topic.
You can stop with q and go on later.
"""

import random

from evals.ask_answers import AskAnswer, load, save
from evals.ask_questions import AskQuestion, load_ask_questions
from evals.mark import StopMarking, show

NO_ANSWER = "The notes don't have it, so the AI has to say that."


def read_mark() -> bool | None:
    """None: skipped."""
    while True:
        typed = input("Right? y, n or s: ").strip().lower()
        if typed == "q":
            raise StopMarking
        if typed in ("y", "n"):
            return typed == "y"
        if typed == "s":
            return None
        print("Type y or n, s to skip, or q to stop.")


def show_answer(question: AskQuestion, answer: AskAnswer) -> None:
    if question.before:
        show("THE QUESTION BEFORE:", f"{question.before} - {question.said}")
    show("QUESTION:", question.text)
    show("RIGHT ANSWER:", question.answer or NO_ANSWER)
    show("THE AI SAYS:", answer.text)
    sources = [f"[{number}] {name}" for number, name in enumerate(answer.sources, start=1)]
    show("THE NOTES IT GOT:", "\n".join(sources))
    print()


def main() -> None:
    run = load()
    questions = {question.number: question for question in load_ask_questions()}
    left = run.unmarked
    print(__doc__ if left else "Everything is marked.")
    random.shuffle(left)
    try:
        for done, answer in enumerate(left):
            print("\n" + "=" * 90 + f"\n{len(left) - done} to go")
            show_answer(questions[answer.number], answer)
            answer.right = read_mark()
            answer.skipped = answer.right is None
            save(run)
    except (StopMarking, EOFError, KeyboardInterrupt):
        print(f"\nStopped. {len(run.unmarked)} left, and the rest is saved.")
        return
    right = sum(answer.right is True for answer in run.marked)
    print(f"\n{right} of {len(run.marked)} are right.")


if __name__ == "__main__":
    main()
