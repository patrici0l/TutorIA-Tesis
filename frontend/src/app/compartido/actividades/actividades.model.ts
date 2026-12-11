import { EducationalResource, PreparationResponse, ResourceType } from '../recursos/recursos.model';
export type AssignmentStatus = 'open' | 'closed' | 'cancelled';
export const ASSIGNMENT_STATUS_LABELS: Record<AssignmentStatus, string> = {
  open: 'Abierta',
  closed: 'Cerrada',
  cancelled: 'Cancelada',
};

export interface AssignmentAttemptView {
  id: string;
  source: 'practice' | 'activity';
  answers?: number[] | null;
  response_text?: string | null;
  completed: boolean;
  score: number | null;
  max_score: number | null;
  created_at: string;
}

export interface ActivitySubmissionPayload {
  id: string;
  answers?: number[] | null;
  response_text?: string | null;
}

export interface ActivitySubmissionResult {
  id: string;
  assignment_id: string;
  resource_type: ResourceType;
  answers?: number[] | null;
  response_text?: string | null;
  completed: boolean;
  score: number | null;
  max_score: number | null;
  created_at: string;
}

export interface Assignment {
  due_at?: string | null;
  expired?: boolean;
  archived_at?: string | null;
  id: string;
  version: string;
  title: string;
  instructions: string;
  student_email: string;
  student_name?: string;
  created_at: string;
  status: AssignmentStatus;
  status_changed_at: string | null;
  attempts: number;
  max_attempts?: number | null;
  best_score: number | null;
  max_score?: number | null;
  completed?: boolean;
  last_submitted_at?: string | null;
  batch_id?: string | null;
  target_group?: string | null;
  resource_type?: ResourceType | null;
  resource_id?: string | null;
  resource?: EducationalResource | null;
  sources?: PreparationResponse['sources'];
  submissions?: AssignmentAttemptView[];
}
export interface AssignmentPage {
  batches?: Record<string, {
    total: number; completed: number; attempts: number; average: number | null;
    max_score: number | null; uniform_status: AssignmentStatus | null;
  }>;
  items: Assignment[];
  total: number;
  offset: number;
  limit: number;
}
export interface AssignmentSubmission {
  due_at?: string | null;
  resource_id?: string;
  id: string;
  student_email: string;
  version: string;
  title: string;
  instructions: string;
  max_attempts?: number | null;
}
