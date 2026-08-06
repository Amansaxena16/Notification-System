import type {
  DeliveryStats,
  IngestEventPayload,
  IngestEventResponse,
  NotificationEvent,
  Paginated,
} from './types'

const BASE_URL = '/api/v1'

class ApiError extends Error {
  status: number
  body: unknown

  constructor(message: string, status: number, body: unknown) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })

  if (!response.ok) {
    let body: unknown = null
    try {
      body = await response.json()
    } catch {
      // response had no JSON body
    }
    throw new ApiError(`Request to ${path} failed with ${response.status}`, response.status, body)
  }

  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export function listEvents(page = 1): Promise<Paginated<NotificationEvent>> {
  return request(`/events/?page=${page}`)
}

export function getEvent(eventId: string): Promise<NotificationEvent> {
  return request(`/events/${eventId}/`)
}

export function ingestEvent(payload: IngestEventPayload): Promise<IngestEventResponse> {
  return request('/events/', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getStats(): Promise<DeliveryStats> {
  return request('/stats/')
}

export { ApiError }
