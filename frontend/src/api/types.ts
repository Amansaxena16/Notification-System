export type Channel = 'email' | 'sms' | 'push'

export type DeliveryStatus = 'pending' | 'sent' | 'delivered' | 'failed' | 'dead_letter'

export interface Delivery {
  channel: Channel
  status: DeliveryStatus
  attempt_count: number
}

export interface NotificationEvent {
  event_id: string
  event_type: string
  user_id: string
  created_at: string
  deliveries: Delivery[]
}

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface IngestEventPayload {
  event_type: string
  user_id: string
  channels: Channel[]
  payload: Record<string, unknown>
}

export interface IngestEventResponse {
  event_id: string
  status: 'queued'
}

export type DeliveryStats = Record<Channel, Partial<Record<DeliveryStatus, number>>>
