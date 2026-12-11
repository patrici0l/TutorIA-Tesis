// Acceso HTTP único para ambos perfiles.
import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import {
  ActivitySubmissionPayload,
  ActivitySubmissionResult,
  Assignment,
  AssignmentPage,
  AssignmentStatus,
  AssignmentSubmission,
} from './actividades.model';
export interface RecipientSelection {
  email: string | null;
  group: string | null;
}
export interface DeliveryRecipient { id: string; email: string; name: string }

@Injectable({ providedIn: 'root' })
export class AssignmentService {
  private readonly http = inject(HttpClient);
  list(offset = 0, limit = 5, pending = false, filters: Record<string, string> = {}) {
    return this.http.get<AssignmentPage>('/api/v1/practice/assignments', {
      params: pending ? { offset, limit, pending } : { offset, limit, ...filters },
    });
  }
  detail(id: string) {
    return this.http.get<Assignment>('/api/v1/practice/assignments/' + encodeURIComponent(id));
  }
  create(body: AssignmentSubmission) {
    return this.http.post<Assignment>('/api/v1/practice/assignments', body);
  }
  recipients(selection: RecipientSelection) {
    return this.http.post<DeliveryRecipient[]>('/api/v1/practice/assignments/recipients', selection);
  }
  deliver(activity: AssignmentSubmission, selection: RecipientSelection, recipients: DeliveryRecipient[]) {
    return this.http.post<{ count: number }>('/api/v1/practice/assignments/deliver', {
      activity: {
        id: activity.id,
        title: activity.title,
        due_at: activity.due_at,
        version: activity.version,
        instructions: activity.instructions,
        resource_id: activity.resource_id,
        ...(activity.max_attempts !== undefined && activity.max_attempts !== null
          ? { max_attempts: activity.max_attempts }
          : {}),
      },
      selection, recipient_ids: recipients.map(person => person.id),
    });
  }
  submitActivity(assignmentId: string, payload: ActivitySubmissionPayload) {
    return this.http.post<ActivitySubmissionResult>(
      '/api/v1/practice/assignments/' + encodeURIComponent(assignmentId) + '/submit',
      payload,
    );
  }
  edit(item: Assignment, title: string, instructions: string, due_at: string | null) {
    return this.http.put<{updated: number}>('/api/v1/practice/assignments/' + item.id + '/edit', {
      title, instructions, due_at, expected_title: item.title, expected_instructions: item.instructions,
      expected_due_at: item.due_at ?? null,
    });
  }
  archive(item: Assignment, archived: boolean) {
    return this.http.post<{updated: number}>('/api/v1/practice/assignments/' + item.id + '/archive',
      {}, { params: { archived } });
  }
  changeStatus(item: Assignment, status: AssignmentStatus) {
    return this.http.post<Assignment>(
      '/api/v1/practice/assignments/' + encodeURIComponent(item.id) + '/status',
      { status, expected_status: item.status },
    );
  }
  changeBatchStatus(batchId: string, status: AssignmentStatus, expectedStatus: AssignmentStatus, total: number) {
    return this.http.post<{ batch_id: string; updated: number; status: AssignmentStatus }>(
      '/api/v1/practice/assignments/batch/' + encodeURIComponent(batchId) + '/status',
      { status, expected_status: expectedStatus, expected_total: total },
    );
  }
}
