import { PaginadorComponent } from '../../compartido/actividades/paginador';
import { MathTextDirective } from '../../compartido/texto-matematico.directive';
// Abre la actividad autorizada y presenta el banco o material según su contrato.
import { DatePipe } from '@angular/common';
import { Component, computed, DestroyRef, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, of, switchMap, tap } from 'rxjs';
import { AssignmentService } from '../../compartido/actividades/actividades.service';
import {
  ActivitySubmissionPayload,
  Assignment,
  ASSIGNMENT_STATUS_LABELS,
} from '../../compartido/actividades/actividades.model';
import { PracticeComponent } from '../practica/practica';
import { ResourceViewComponent } from '../../compartido/recursos/recurso';
import { PRACTICE_BANKS } from '../../compartido/practica/bancos';
import { AuthService } from '../../inicio/sesion.service';

@Component({
  selector: 'app-assignment-practice',
  imports: [PaginadorComponent, MathTextDirective, RouterLink, DatePipe, FormsModule, PracticeComponent, ResourceViewComponent],
  templateUrl: './resolver.html',
  styleUrl: './resolver.scss',
})
export class AssignmentPracticeComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  private readonly service = inject(AssignmentService);
  private readonly destroy = inject(DestroyRef);
  readonly auth = inject(AuthService);
  readonly assignment = signal<Assignment | null>(null);
  readonly submissionOffset = signal(0);
  readonly sourceOffset = signal(0);
  readonly loading = signal(true);
  readonly submitting = signal(false);
  readonly submitError = signal('');
  readonly submitSuccess = signal('');
  readonly lastQuizAnswers = signal<number[] | null>(null);
  responseText = '';
  private pendingSubmissionId: string | null = null;
  readonly statusLabels = ASSIGNMENT_STATUS_LABELS;
  readonly canSubmitMore = computed(() => {
    const item = this.assignment();
    if (!item || item.expired || item.status !== 'open') return false;
    return item.max_attempts == null || item.attempts < item.max_attempts;
  });

  ngOnInit() {
    this.route.paramMap
      .pipe(
        tap(() => {
          this.submissionOffset.set(0);
          this.sourceOffset.set(0);
          this.assignment.set(null);
          this.loading.set(true);
          this.submitError.set('');
          this.submitSuccess.set('');
          this.lastQuizAnswers.set(null);
          this.responseText = '';
          this.pendingSubmissionId = null;
        }),
        switchMap((params) =>
          this.service.detail(params.get('id') ?? '').pipe(catchError(() => of(null))),
        ),
        takeUntilDestroyed(this.destroy),
      )
      .subscribe((item) => {
        this.assignment.set(
          item &&
            (PRACTICE_BANKS.some((b) => b.version === item.version) ||
              (item.version === 'resource-v1' && item.resource))
            ? item
            : null,
        );
        this.loading.set(false);
      });
  }

  onQuizCompleted(answers: number[]) {
    this.lastQuizAnswers.set(answers);
    this.pendingSubmissionId = crypto.randomUUID();
    if (!this.canSubmitMore()) return;
    this.sendSubmission({ id: this.pendingSubmissionId, answers });
  }

  retryQuizSubmission() {
    const answers = this.lastQuizAnswers();
    if (!answers || !this.canSubmitMore()) return;
    if (!this.pendingSubmissionId) this.pendingSubmissionId = crypto.randomUUID();
    this.sendSubmission({ id: this.pendingSubmissionId, answers });
  }

  submitWritten() {
    const clean = this.responseText.trim();
    if (!clean || !this.canSubmitMore() || this.submitting()) {
      if (!clean) this.submitError.set('Escribe tu respuesta o procedimiento antes de enviarlo.');
      return;
    }
    if (!this.pendingSubmissionId) this.pendingSubmissionId = crypto.randomUUID();
    this.sendSubmission({ id: this.pendingSubmissionId, response_text: clean });
  }

  markCompleted() {
    if (!this.canSubmitMore() || this.submitting()) return;
    if (!this.pendingSubmissionId) this.pendingSubmissionId = crypto.randomUUID();
    const note = this.responseText.trim();
    this.sendSubmission({
      id: this.pendingSubmissionId,
      ...(note ? { response_text: note } : {}),
    });
  }

  private sendSubmission(payload: ActivitySubmissionPayload) {
    const item = this.assignment();
    if (!item || this.submitting()) return;
    this.submitting.set(true);
    this.submitError.set('');
    this.submitSuccess.set('');
    this.service
      .submitActivity(item.id, payload)
      .pipe(takeUntilDestroyed(this.destroy))
      .subscribe({
        next: (result) => {
          this.submitting.set(false);
          this.pendingSubmissionId = null;
          this.responseText = '';
          this.submitSuccess.set(
            result.score !== null && result.max_score !== null
              ? `Entrega guardada: ${result.score} de ${result.max_score} respuestas correctas.`
              : result.response_text
                ? 'Tu respuesta quedó guardada para revisión del profesor.'
                : 'Lectura marcada como completada.',
          );
          this.service
            .detail(item.id)
            .pipe(catchError(() => of(null)), takeUntilDestroyed(this.destroy))
            .subscribe((refreshed) => {
              if (refreshed) this.assignment.set(refreshed);
            });
        },
        error: (err) => {
          this.submitting.set(false);
          this.submitError.set(
            typeof err.error?.detail === 'string'
              ? err.error.detail
              : 'No se pudo guardar la entrega. Puedes volver a intentarlo sin duplicar registros.',
          );
        },
      });
  }
}
