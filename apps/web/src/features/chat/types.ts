import type {
  Handoff,
  WidgetProps as PatientWidgetProps,
} from '../../app/PatientChat';

export type { Handoff } from '../../app/PatientChat';

export type WidgetProps = PatientWidgetProps & {
  // The current wire contract cannot distinguish an FAQ outage from missing data.
  isFaqUnavailable?: (reply: Reply) => boolean;
};

export type FeedbackBody = {
  message_id: string;
  rating: 'HELPFUL' | 'NOT_HELPFUL';
  consent_to_review: boolean;
  consent_to_train: boolean;
  correction?: string;
};

export type Receipt = { status: 'RECORDED' | 'PENDING_REVIEW' };

export type Card = Handoff & {
  suggestion_id: string;
  doctor_name: string;
  facility: string;
  reason: string;
  source: 'CA-003+AP-004';
};

export type Session = {
  session_id: string;
  context_version: number;
};

export type Turn = {
  request_id: string;
  context_version: number;
  text: string;
  locale: 'vi-VN';
  suggestion_id?: string;
};

export type Reply = Session & {
  message_id: string;
  message: string;
  action: string;
  cards: Card[];
  slots: { selection_index?: number };
};
