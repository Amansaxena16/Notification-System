import { EventForm } from './components/EventForm'

function App() {
  return (
    <div className="min-h-svh bg-neutral-50 dark:bg-neutral-950">
      <div className="mx-auto max-w-2xl px-4 py-10">
        <header className="mb-8">
          <h1 className="text-2xl font-bold text-neutral-900 dark:text-neutral-100">
            Notification Fan-Out
          </h1>
          <p className="mt-1 text-sm text-neutral-500 dark:text-neutral-400">
            Submit a business event and fan it out across Email, SMS, and Push.
          </p>
        </header>

        <EventForm onIngested={(eventId) => console.log('ingested', eventId)} />
      </div>
    </div>
  )
}

export default App
