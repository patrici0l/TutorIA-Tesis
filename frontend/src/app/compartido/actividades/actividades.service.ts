// Acceso HTTP único para ambos perfiles.
import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import {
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
  list(offset = 0, limit = 5, pending = false) {
    return this.http.get<AssignmentPage>('/api/v1/practice/assignments', {
      params: pending ? { offset, limit, pending } : { offset, limit },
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
      activity: { id: activity.id, title: activity.title, version: activity.version, instructions: activity.instructions, resource_id: activity.resource_id },
      selection, recipient_ids: recipients.map(person => person.id),
    });
  }
  changeStatus(item: Assignment, status: AssignmentStatus) {
    return this.http.post<Assignment>(
      '/api/v1/practice/assignments/' + encodeURIComponent(item.id) + '/status',
      { status, expected_status: item.status },
    );
  }
}
