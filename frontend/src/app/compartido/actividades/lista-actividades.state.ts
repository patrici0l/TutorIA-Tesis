import { Subscription } from 'rxjs';
import { Injectable, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AssignmentPage } from './actividades.model';
import { AssignmentService } from './actividades.service';

// Estado por pantalla; el servicio HTTP sigue siendo compartido y sin estado de vista.
@Injectable()
export class AssignmentListState {
  private readonly service = inject(AssignmentService);
  private readonly destroy = inject(DestroyRef);
  readonly page = signal<AssignmentPage | null>(null);
  readonly loading = signal(false);
  readonly error = signal('');
  private request?: Subscription;
  load(offset = 0, limit?: number, filters?: Record<string, string>) {
    this.request?.unsubscribe();
    this.loading.set(true);
    this.error.set('');
    const request = filters ? this.service.list(offset, limit ?? 5, false, filters)
      : limit === undefined ? this.service.list(offset) : this.service.list(offset, limit);
    this.request = request
      .pipe(takeUntilDestroyed(this.destroy))
      .subscribe({
        next: (page) => {
          if (offset && !page.items.length && page.total <= offset) {
            this.load(Math.max(0, Math.floor((page.total - 1) / page.limit) * page.limit), limit, filters);
            return;
          }
          this.page.set(page);
          this.loading.set(false);
        },
        error: () => {
          this.error.set('No pudimos cargar las actividades. Vuelve a intentarlo.');
          this.loading.set(false);
        },
      });
  }
}
