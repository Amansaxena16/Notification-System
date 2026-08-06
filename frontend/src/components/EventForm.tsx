import { useState, type FormEvent } from 'react'
import { ApiError, ingestEvent } from '../api/client'
import type { Channel } from '../api/types'

const ALL_CHANNELS: Channel[] = ['email', 'sms', 'push']

interface Props {
  onIngested?: (eventId: string) => void
}

export function EventForm({ onIngested }: Props) {
  const [eventType, setEventType] = useState('order_shipped')
  const [userId, setUserId] = useState<string>(() => crypto.randomUUID())
  const [channels, setChannels] = useState<Channel[]>(['email', 'sms', 'push'])
  const [payloadText, setPayloadText] = useState('{\n  "order_id": "ORD1234"\n}')
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastEventId, setLastEventId] = useState<string | null>(null)

  function toggleChannel(channel: Channel) {
    setChannels((prev) =>
      prev.includes(channel) ? prev.filter((c) => c !== channel) : [...prev, channel],
    )
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)

    if (channels.length === 0) {
      setError('Select at least one channel.')
      return
    }

    let payload: Record<string, unknown>
    try {
      payload = JSON.parse(payloadText)
    } catch {
      setError('Payload must be valid JSON.')
      return
    }

    setSubmitting(true)
    try {
      const result = await ingestEvent({
        event_type: eventType,
        user_id: userId,
        channels,
        payload,
      })
      setLastEventId(result.event_id)
      onIngested?.(result.event_id)
    } catch (err) {
      if (err instanceof ApiError) {
        setError(typeof err.body === 'object' ? JSON.stringify(err.body) : err.message)
      } else {
        setError('Something went wrong submitting the event.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex flex-col gap-4 rounded-lg border border-neutral-200 bg-white p-6 dark:border-neutral-800 dark:bg-neutral-900"
    >
      <h2 className="text-lg font-semibold text-neutral-900 dark:text-neutral-100">
        Submit an event
      </h2>

      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-neutral-700 dark:text-neutral-300">Event type</span>
        <input
          type="text"
          value={eventType}
          onChange={(e) => setEventType(e.target.value)}
          required
          className="rounded-md border border-neutral-300 px-3 py-2 text-sm focus:border-neutral-500 focus:outline-none dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100"
        />
      </label>

      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-neutral-700 dark:text-neutral-300">User ID</span>
        <input
          type="text"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          required
          className="rounded-md border border-neutral-300 px-3 py-2 font-mono text-xs focus:border-neutral-500 focus:outline-none dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100"
        />
      </label>

      <fieldset className="flex flex-col gap-2 text-sm">
        <legend className="font-medium text-neutral-700 dark:text-neutral-300">Channels</legend>
        <div className="flex gap-4">
          {ALL_CHANNELS.map((channel) => (
            <label key={channel} className="flex items-center gap-2 capitalize">
              <input
                type="checkbox"
                checked={channels.includes(channel)}
                onChange={() => toggleChannel(channel)}
                className="h-4 w-4 rounded border-neutral-300 dark:border-neutral-700"
              />
              {channel}
            </label>
          ))}
        </div>
      </fieldset>

      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium text-neutral-700 dark:text-neutral-300">
          Payload (JSON)
        </span>
        <textarea
          value={payloadText}
          onChange={(e) => setPayloadText(e.target.value)}
          rows={4}
          className="rounded-md border border-neutral-300 px-3 py-2 font-mono text-xs focus:border-neutral-500 focus:outline-none dark:border-neutral-700 dark:bg-neutral-950 dark:text-neutral-100"
        />
      </label>

      {error && (
        <p className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-300">
          {error}
        </p>
      )}

      {lastEventId && !error && (
        <p className="rounded-md bg-emerald-50 px-3 py-2 text-sm text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300">
          Queued as <span className="font-mono">{lastEventId}</span>
        </p>
      )}

      <button
        type="submit"
        disabled={submitting}
        className="rounded-md bg-neutral-900 px-4 py-2 text-sm font-medium text-white transition hover:bg-neutral-700 disabled:opacity-50 dark:bg-neutral-100 dark:text-neutral-900 dark:hover:bg-neutral-300"
      >
        {submitting ? 'Submitting…' : 'Submit event'}
      </button>
    </form>
  )
}
