import { Parallel } from '../paralelos/catalogo';
import { PaginadorComponent } from '../../compartido/actividades/paginador';
import { MathTextDirective } from '../../compartido/texto-matematico.directive';
import { NgSelectComponent, NgOptionTemplateDirective } from '@ng-select/ng-select';
import { ViewAttention } from '../../compartido/atencion-vista.service';
import { AssignmentCardComponent } from '../../compartido/actividades/tarjeta';
import { AssignmentListState } from '../../compartido/actividades/lista-actividades.state';
// Gestiona asignaciones docentes y distingue bancos corregibles de material de estudio.
import { Component, DestroyRef, computed, inject, OnInit, signal } from '@angular/core';
import { DatePipe, formatDate } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { PreparationService } from '../recursos/recursos.service';
import { HistoryDetail } from '../recursos/historial.model';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AuthService } from '../../inicio/sesion.service';
import { AssignmentService, DeliveryRecipient } from '../../compartido/actividades/actividades.service';
import {
  Assignment,
  AssignmentStatus,
  ASSIGNMENT_STATUS_LABELS,
  AssignmentSubmission,
} from '../../compartido/actividades/actividades.model';
import { PRACTICE_BANKS } from '../../compartido/practica/bancos';

@Component({
  selector: 'app-teacher-assignments',
  imports: [PaginadorComponent, 
    MathTextDirective,
    NgSelectComponent,
    NgOptionTemplateDirective,
    DatePipe,
    FormsModule,
    RouterLink,
    AssignmentCardComponent,
  ],
  providers: [AssignmentListState],
  templateUrl: './actividades.html',
  styleUrls: ['./actividades.scss', './seguimiento.scss'],
})
export class TeacherAssignmentsComponent implements OnInit {
  private readonly attention = inject(ViewAttention);
  readonly auth = inject(AuthService);
  private readonly service = inject(AssignmentService);
  private readonly route = inject(ActivatedRoute);
  private readonly resources = inject(PreparationService);
  readonly selectedResource = signal<HistoryDetail | null>(null);
  readonly resourceLoading = signal(false);
  readonly resourceError = signal('');
  private readonly destroy = inject(DestroyRef);
  readonly teacher = computed(() => ['teacher', 'admin'].includes(this.auth.user()?.rol ?? ''));
  readonly contentOptions = computed(() => [
    ...(this.selectedResource()
      ? [
          {
            value: 'resource-v1',
            label: this.selectedResource()!.resource!.title,
            kind:
              this.selectedResource()!.resource!.resource_type === 'QUIZ'
                ? 'Quiz interactivo · puntaje guardado'
                : ['EXERCISE', 'HINT', 'FEEDBACK'].includes(
                      this.selectedResource()!.resource!.resource_type,
                    )
                  ? 'Actividad con respuesta escrita · seguimiento docente'
                  : 'Material de estudio · confirmación de lectura',
          },
        ]
      : []),
    ...PRACTICE_BANKS.map((bank) => ({
      value: bank.version,
      label: bank.title,
      kind: 'Ejercicios autocorregidos · resultado guardado',
    })),
  ]);
  readonly banks = PRACTICE_BANKS;
  private readonly listing = inject(AssignmentListState);
  readonly page = this.listing.page;
  readonly loading = this.listing.loading;
  readonly saving = signal(false);
  readonly error = this.listing.error;
  readonly formError = signal('');
  readonly success = signal('');
  readonly statusLabels = ASSIGNMENT_STATUS_LABELS;
  readonly pendingChange = signal<{ item: Assignment; status: AssignmentStatus } | null>(null);
  readonly changing = signal(false);
  readonly statusError = signal('');
  readonly statusSuccess = signal('');
  readonly activeView = signal<'assign' | 'tracking'>('assign');
  readonly trackingMode = signal<'individual' | 'grouped'>('individual');
  readonly search = signal('');
  readonly statusFilter = signal('');
  readonly typeFilter = signal('');
  readonly selectedId = signal<string | null>(null);
  readonly selectedDetail = signal<Assignment | null>(null);
  readonly detailLoading = signal(false);
  readonly detailTab = signal<'overview' | 'results'>('overview');
  readonly copiedId = signal<string | null>(null);
  readonly pendingBatchChange = signal<{
    batchId: string;
    total: number;
    completed: number;
    title: string;
    targetGroup: string | null;
    status: AssignmentStatus;
    expectedStatus: AssignmentStatus;
  } | null>(null);
  readonly filtered = computed(() => this.page()?.items ?? []);
  readonly archived = signal(false);
  readonly managementError = signal('');
  operation: 'edit' | 'archive' | 'duplicate' | null = null;
  due = '';
  editDue = '';
  editTitle = '';
  editInstructions = '';

  deadline(value: string) {
    if (!value) return null;
    return new Date(value + '-05:00').toISOString();
  }

  begin(item: Assignment, operation: 'edit' | 'archive' | 'duplicate') {
    this.operation = operation;
    this.statusError.set('');
    this.statusSuccess.set('');
    this.managementError.set('');
    this.editTitle = item.title;
    this.editInstructions = item.instructions;
    this.editDue = item.due_at ? formatDate(item.due_at, 'yyyy-MM-ddTHH:mm', 'en-US', '-0500') : '';
  }

  canEdit(item: Assignment) {
    const summary = item.batch_id ? this.page()?.batches?.[item.batch_id] : null;
    return !item.expired && item.status === 'open' && !item.attempts &&
      (!summary || (summary.uniform_status === 'open' && !summary.completed));
  }

  manage(item: Assignment) {
    if (this.changing() || this.loading() || !this.operation) return;
    const editing = this.operation === 'edit';
    const action = editing
      ? this.service.edit(item, this.editTitle, this.editInstructions, this.deadline(this.editDue))
      : this.service.archive(item, !item.archived_at);
    this.changing.set(true);
    this.managementError.set('');
    action.pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: result => {
        this.changing.set(false);
        this.statusSuccess.set((editing ? 'Cambios guardados' : item.archived_at ? 'Actividad restaurada' : 'Actividad archivada')
          + ' · ' + result.updated + ' destinatarios');
        this.load(editing ? this.page()?.offset : 0);
      },
      error: err => {
        this.changing.set(false);
        const message = typeof err.error?.detail === 'string' ? err.error.detail : 'Revisa los datos e inténtalo de nuevo.';
        if (err.status === 409) {
          this.load(this.page()?.offset);
          this.statusSuccess.set('');
          this.statusError.set(message);
        } else this.managementError.set(message);
      },
    });
  }

  duplicate(item: Assignment) {
    if (this.saving() || this.resourceLoading()) return;
    this.submission = null;
    this.recipients.set([]);
    this.success.set('');
    this.formError.set('');
    this.resourceError.set('');
    this.selectedResource.set(null);
    this.version = item.version;
    this.title = item.title;
    this.instructions = item.instructions;
    this.maxAttempts = item.max_attempts ?? null;
    this.due = this.group = this.email = '';
    this.wholeGroup = false;
    this.operation = null;
    this.activeView.set('assign');
    if (item.resource_id) this.openResource(item.resource_id, item.title);
    else this.attention.reveal('assignment-recipient-title');
  }

  readonly groupedBatches = computed(() => {
    const groups = new Map<string, Assignment[]>();
    for (const item of this.filtered()) {
      const key = item.batch_id || item.id;
      const list = groups.get(key) ?? [];
      list.push(item);
      groups.set(key, list);
    }
    return Array.from(groups.entries()).map(([batchId, items]) => {
      const head = items[0];
      const summary = this.page()?.batches?.[batchId];
      const totalCount = summary?.total ?? 1;
      const completedCount = summary?.completed ?? Number(head.completed || head.attempts > 0);
      const average = summary ? summary.average : head.best_score;
      const uniformStatus = summary ? summary.uniform_status : head.status;
      return {
        batchId,
        title: head.title,
        version: head.version,
        resourceId: head.resource_id,
        resourceType: head.resource_type,
        targetGroup: head.target_group ?? null,
        maxAttempts: head.max_attempts ?? null,
        createdAt: head.created_at,
        items,
        totalCount, completedCount,
        progressPct: Math.round(completedCount / totalCount * 100),
        totalAttempts: summary?.attempts ?? head.attempts,
        avgScore: average == null ? null : Math.round(average * 10) / 10,
        maxScore: summary?.max_score ?? head.max_score ?? null,
        uniformStatus,
        canBatchUpdate: !!summary && uniformStatus !== null,
      };
    });
  });
  selectActivity(id: string) {
    const next = this.selectedId() === id ? null : id;
    this.submissionOffset.set(0);
    this.operation = null;
    this.selectedId.set(next);
    if (next) this.attention.reveal('activity-detail');
    this.detailTab.set('overview');
    this.pendingChange.set(null);
    this.selectedDetail.set(null);
    if (next && typeof this.service.detail === 'function') {
      this.detailLoading.set(true);
      this.service
        .detail(next)
        .pipe(takeUntilDestroyed(this.destroy))
        .subscribe({
          next: (detail) => {
            if (this.selectedId() === next) this.selectedDetail.set(detail);
            this.detailLoading.set(false);
          },
          error: () => {
            this.detailLoading.set(false);
          },
        });
    }
  }
  switchTrackingMode(mode: 'individual' | 'grouped') {
    this.trackingMode.set(mode);

  }
  copyLink(item: Assignment) {
    const url = `${window.location.origin}/actividades/${item.id}`;
    this.copiedId.set(item.id);
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      void navigator.clipboard.writeText(url).catch(() => undefined);
    }
    setTimeout(() => {
      if (this.copiedId() === item.id) this.copiedId.set(null);
    }, 2500);
  }
  readonly recipientOffset = signal(0);
  readonly submissionOffset = signal(0);
  readonly recipients = signal<DeliveryRecipient[]>([]);
  readonly groups = signal<Parallel[]>([]);
  readonly groupAvailable = computed(() => this.groups().length > 0);
  get selectedGroup() { return this.groups().find(g => (g.legacy || g.id) === this.group); }
  group = '';
  wholeGroup = false;
  title = '';
  email = '';
  instructions = '';
  maxAttempts: number | null = null;
  version = 'derivadas-v1';
  private submission: AssignmentSubmission | null = null;
  ngOnInit() {
    this.load();
    const id = this.route.snapshot.queryParamMap.get('resource');
    if (this.auth.mode() === 'mock' && this.teacher()) {
      const target = history.state?.deliveryTarget;
      this.auth.catalog().pipe(takeUntilDestroyed(this.destroy)).subscribe({
        next: data => {
          this.groups.set(data.groups);
          if (target && this.auth.user()?.id === target.owner) {
            if (!data.groups.some(g => (g.legacy || g.id) === target.group)) {
              this.formError.set('El paralelo ya no está disponible. Revisa el destinatario.');
              return;
            }
            this.group = target.group;
            this.email = target.email ?? '';
            this.wholeGroup = target.email === null;
          }
        },
        error: err => {
          if (err.status !== 403) this.formError.set('No se pudieron cargar los paralelos.');
        },
      });
    }
    if (id && this.teacher()) this.openResource(id);
  }

  private openResource(id: string, title?: string) {
      this.version = 'resource-v1';
      this.resourceLoading.set(true);
      this.resources
        .detail(id)
        .pipe(takeUntilDestroyed(this.destroy))
        .subscribe({
          next: (detail) => {
            this.resourceLoading.set(false);
            if (detail.status !== 'succeeded' || !detail.resource) {
              this.resourceError.set('Genera el recurso correctamente antes de asignarlo.');
              this.attention.reveal('assignment-resource-error');
              return;
            }
            this.selectedResource.set(detail);
            this.title = title ?? detail.resource.title.slice(0, 120);
            this.attention.reveal('assignment-recipient-title');
          },
          error: () => {
            this.resourceLoading.set(false);
            this.resourceError.set(
              'No pudimos abrir el recurso. Vuelve a Mis recursos para seleccionarlo.',
            );
            this.attention.reveal('assignment-resource-error');
          },
        });
  }

  load(offset = 0, limit?: number) {
    if (this.changing() || this.saving()) return;
    this.operation = null;
    this.statusError.set('');
    this.pendingChange.set(null);
    this.pendingBatchChange.set(null);
    this.selectedId.set(null);
    this.selectedDetail.set(null);
    const filters: Record<string, string> = {};
    if (this.search().trim()) filters['search'] = this.search().trim();
    if (this.statusFilter()) filters['state'] = this.statusFilter();
    if (this.typeFilter()) filters['kind'] = this.typeFilter();
    if (this.archived()) filters['archived'] = 'true';
    this.listing.load(offset, limit, Object.keys(filters).length ? filters : undefined);
  }
  get contentLabel() { return this.contentOptions().find(option => option.value === this.version)?.label; }
  get selection() {
    return { group: this.group || null, email: this.wholeGroup ? null : this.email.trim().toLowerCase() };
  }
  review() {
    if (this.recipients().length || this.saving() || !this.teacher() || !this.title.trim() || (!this.wholeGroup && !this.email.trim())) return;
    this.saving.set(true);
    this.formError.set('');
    this.success.set('');
    if (this.due && Date.parse(this.deadline(this.due)!) <= Date.now()) {
      this.saving.set(false);
      this.formError.set('Selecciona una fecha límite futura.');
      return;
    }
    const course = this.version === 'resource-v1' ? this.selectedResource()?.course : 'Cálculo Diferencial';
    if (this.group && course?.trim().toLowerCase() !== this.selectedGroup?.course.toLowerCase()) {
      this.saving.set(false);
      this.formError.set('Elige un recurso de la asignatura del paralelo antes de continuar.');
      this.attention.reveal('assignment-form-error');
      return;
    }
    this.service.recipients(this.selection).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: people => {
        this.recipientOffset.set(0);
        this.recipients.set(people);
        this.saving.set(false);
        this.attention.reveal('delivery-review');
      },
      error: error => {
        this.saving.set(false);
        this.formError.set(error.error?.detail ?? 'No se pudieron verificar los destinatarios.');
      },
    });
  }
  create() {
    if (!this.recipients().length || !this.teacher() || this.saving() || this.changing() || this.loading()) return;
    if (this.resourceLoading() || (this.version === 'resource-v1' && !this.selectedResource()))
      return;
    const rawLimit = this.maxAttempts;
    let parsedLimit: number | undefined;
    if (rawLimit !== null && rawLimit !== undefined && String(rawLimit).trim() !== '') {
      const num = Number(rawLimit);
      if (!Number.isInteger(num) || num < 1 || num > 50) {
        this.formError.set('El límite de intentos debe ser un número entero entre 1 y 50.');
        this.attention.reveal('assignment-form-error');
        return;
      }
      parsedLimit = num;
    }
    const data = {
      student_email: this.recipients()[0].email,
      due_at: this.deadline(this.due),
      title: this.title.trim(),
      instructions: this.instructions.trim(),
      version: this.version,
      ...(this.version === 'resource-v1'
        ? { resource_id: this.selectedResource()!.preparation.id }
        : {}),
      ...(parsedLimit !== undefined ? { max_attempts: parsedLimit } : {}),
    };
    if (!data.title || !data.student_email) {
      this.formError.set('Completa el título y el correo del estudiante.');
      this.attention.reveal('assignment-form-error');
      return;
    }
    if (
      !this.submission ||
      Object.entries(data).some(([k, v]) => this.submission![k as keyof AssignmentSubmission] !== v)
    )
      this.submission = { id: crypto.randomUUID(), ...data };
    this.saving.set(true);
    this.formError.set('');
    this.success.set('');
    this.service
      .deliver(this.submission, this.selection, this.recipients())
      .pipe(takeUntilDestroyed(this.destroy))
      .subscribe({
        next: ({ count }) => {
          this.recipients.set([]);
          this.saving.set(false);
          this.submission = null;
          this.due = '';
          this.title = '';
          this.instructions = '';
          this.maxAttempts = null;
          this.archived.set(false);
          this.search.set('');
          this.typeFilter.set('');
          this.statusFilter.set('');
          this.success.set(`Actividad asignada a ${count} ${count === 1 ? 'estudiante' : 'estudiantes'}.`);
          this.attention.reveal('assignment-success');
          this.load();
        },
        error: (error) => {
          if ([403, 409, 422].includes(error.status)) this.recipients.set([]);
          this.saving.set(false);
          this.formError.set(
            typeof error.error?.detail === 'string'
              ? error.error.detail
              : 'No pudimos confirmar la asignación. Reintenta sin cambiar los datos para evitar duplicados.',
          );
          this.attention.reveal('assignment-form-error');
        },
      });
  }
  requestStatus(item: Assignment, status: AssignmentStatus) {
    if (!this.teacher() || this.changing() || this.saving() || this.loading()) return;
    this.statusError.set('');
    this.statusSuccess.set('');
    this.pendingChange.set({ item, status });
    this.attention.reveal('change-' + item.id);
  }
  confirmStatus() {
    const change = this.pendingChange();
    if (!change || !this.teacher() || this.changing() || this.saving() || this.loading()) return;
    this.changing.set(true);
    this.statusError.set('');
    this.service
      .changeStatus(change.item, change.status)
      .pipe(takeUntilDestroyed(this.destroy))
      .subscribe({
        next: (updated) => {
          this.page.update((page) =>
            page
              ? {
                  ...page,
                  items: page.items.map((item) => (item.id === updated.id ? updated : item)),
                }
              : page,
          );
          this.changing.set(false);
          this.pendingChange.set(null);
          if (updated.batch_id || this.statusFilter()) this.load(this.page()?.offset ?? 0, this.page()?.limit);
          this.statusSuccess.set(
            `Actividad «${updated.title}»: ${this.statusLabels[updated.status].toLowerCase()}.`,
          );
        },
        error: (error) => {
          this.changing.set(false);
          this.statusError.set(
            typeof error.error?.detail === 'string'
              ? error.error.detail
              : 'No pudimos confirmar el cambio. Puedes reintentarlo o actualizar el listado.',
          );
        },
      });
  }
  requestBatchStatus(
    batchId: string,
    title: string,
    targetGroup: string | null,
    status: AssignmentStatus,
    expectedStatus: AssignmentStatus,
  ) {
    if (!this.teacher() || this.changing() || this.saving() || this.loading()) return;
    this.statusError.set('');
    this.statusSuccess.set('');
    const summary = this.page()?.batches?.[batchId];
    if (!summary || summary.uniform_status !== expectedStatus) return;
    this.pendingBatchChange.set({ total: summary.total, completed: summary.completed, batchId, title, targetGroup, status, expectedStatus });
  }
  confirmBatchStatus() {
    const change = this.pendingBatchChange();
    if (!change || !this.teacher() || this.changing() || this.saving() || this.loading()) return;
    this.changing.set(true);
    this.statusError.set('');
    this.service
      .changeBatchStatus(change.batchId, change.status, change.expectedStatus, change.total)
      .pipe(takeUntilDestroyed(this.destroy))
      .subscribe({
        next: ({ updated, status }) => {
          this.changing.set(false);
          this.pendingBatchChange.set(null);
          this.statusSuccess.set(
            `Actividad «${change.title}» ${this.statusLabels[status].toLowerCase()} para ${updated} ${updated === 1 ? 'estudiante' : 'estudiantes'}.`,
          );
          this.load();
        },
        error: (error) => {
          this.changing.set(false);
          this.statusError.set(
            typeof error.error?.detail === 'string'
              ? error.error.detail
              : 'No se pudo actualizar el grupo. Actualiza el seguimiento e inténtalo de nuevo.',
          );
        },
      });
  }
  answerLabel(detail: Assignment | null, source: 'practice' | 'activity', qIndex: number, optIndex: number): string {
    if (source === 'practice' && detail) {
      const bank = PRACTICE_BANKS.find((b) => b.version === detail.version);
      const question = bank?.questions[qIndex];
      if (question) {
        const mark = question.correctOption === optIndex ? ' ✓' : ' ✗';
        return `${question.topic}: ${question.options[optIndex] ?? optIndex}${mark}`;
      }
    }
    const res = detail?.resource;
    if (res?.resource_type === 'QUIZ') {
      const question = res.questions[qIndex];
      if (question) {
        const mark = question.correct_option === optIndex ? ' ✓' : ' ✗';
        return `P${qIndex + 1}: ${question.options[optIndex] ?? optIndex}${mark}`;
      }
    }
    return `Pregunta ${qIndex + 1}: Opción ${optIndex + 1}`;
  }
  isMaterialOnly(item: Assignment): boolean {
    if (!item.resource_id) return false;
    return !['QUIZ', 'EXERCISE', 'HINT', 'FEEDBACK'].includes(item.resource_type ?? '');
  }
  contentTypeLabel(item: Assignment): string {
    if (!item.resource_id) return 'Ejercicios';
    switch (item.resource_type) {
      case 'QUIZ':
        return 'Quiz interactivo';
      case 'EXERCISE':
        return 'Ejercicio con entrega';
      case 'HINT':
        return 'Pista con entrega';
      case 'FEEDBACK':
        return 'Retroalimentación';
      case 'EXAMPLE':
        return 'Ejemplo guiado';
      default:
        return 'Material de estudio';
    }
  }
}
