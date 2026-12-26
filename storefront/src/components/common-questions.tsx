import type { PublicFaq } from "@/lib/types";

export function CommonQuestions({ questions = [] }: { questions?: PublicFaq[] }) {
  if (!questions.length) return null;
  return <section className="mt-10 rounded-3xl border border-[var(--border)] bg-white p-5 sm:p-7">
    <h2 className="text-xl font-bold">Common questions</h2>
    <div className="mt-4 divide-y divide-[var(--border)]">
      {questions.map(item => <details key={item.question}>
        <summary className="min-h-11 cursor-pointer py-3 font-semibold">{item.question}</summary>
        <p className="mb-3 whitespace-pre-line break-words text-sm">{item.answer}</p>
      </details>)}
    </div>
  </section>;
}
