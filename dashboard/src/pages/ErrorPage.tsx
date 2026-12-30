import { HelpButton } from '../components/HelpButton'

export function ErrorPage() {
  return <main className="flex min-h-svh items-center justify-center bg-[#f4f7f5] px-5 py-10">
    <section className="panel w-full max-w-md">
      <h1 className="text-2xl font-bold">This page did not open</h1>
      <p role="alert" className="mt-3">Your saved work is safe. Open the page again. If it still does not open, message us.</p>
      <div className="mt-6 flex flex-wrap gap-3">
        <button className="primary" onClick={() => window.location.reload()}>Open again</button>
        <a className="secondary" href="/dashboard">Go to Today</a>
        <HelpButton page="Error page"/>
      </div>
    </section>
  </main>
}
