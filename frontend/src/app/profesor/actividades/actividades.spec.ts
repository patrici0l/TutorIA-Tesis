import { By } from '@angular/platform-browser';
import { PreparationService } from '../recursos/recursos.service';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of, Subject, throwError } from 'rxjs';
import { AuthService } from '../../inicio/sesion.service';
import { AssignmentService } from '../../compartido/actividades/actividades.service';
import { Assignment } from '../../compartido/actividades/actividades.model';
import { TeacherAssignmentsComponent } from './actividades';
import { StudentAssignmentsComponent } from '../../estudiante/actividades/actividades';

describe('Actividades asignadas', () => {
  const user = signal<{ rol: string; id?: string }>({ rol: 'teacher' });
  const detail = vi.fn();
  let resourceParam = '';
  const service = { list: vi.fn(), recipients: vi.fn(), deliver: vi.fn(), changeStatus: vi.fn() };
  beforeEach(async () => {
    user.set({ rol: 'teacher' });
    resourceParam = '';
    detail.mockReset();
    service.list.mockReset().mockReturnValue(of({ items: [], total: 0, offset: 0, limit: 10 }));
    service.recipients.mockReturnValue(of([{ id: 'a', email: 'estudiante.demo@example.org', name: 'Alumna' }]));
    service.deliver.mockReset();
    service.changeStatus.mockReset();
    await TestBed.configureTestingModule({
      imports: [TeacherAssignmentsComponent, StudentAssignmentsComponent],
      providers: [
        provideRouter([]),
        { provide: PreparationService, useValue: { detail } },
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: {
              get queryParamMap() {
                return convertToParamMap(resourceParam ? { resource: resourceParam } : {});
              },
            },
          },
        },
        { provide: AuthService, useValue: { user, mode: signal('mock'), catalog: () => of({groups: [{legacy: 'G24', id: 'demo', code: 'G24', emails: []}]}), configuration: () => of({accounts: true}) } },
        { provide: AssignmentService, useValue: service },
      ],
    }).compileComponents();
  });
  it('recorre el paralelo de cinco en cinco y conserva su total en la última página', async () => {
    const students = Array.from({ length: 34 }, (_, index) => ({
      id: String(index), batch_id: 'grupo', target_group: 'G24', title: 'Derivadas',
      student_name: 'Estudiante ' + (index + 1), status: 'open', attempts: 0,
    }));
    service.list.mockImplementation((offset = 0, limit = 5) => of({
      offset, limit, total: students.length, items: students.slice(offset, offset + limit),
      batches: { grupo: { total: 34, completed: 2, attempts: 2, uniform_status: 'open' } },
    }));
    const fixture = TestBed.createComponent(TeacherAssignmentsComponent);
    await fixture.whenStable();
    fixture.componentInstance.activeView.set('tracking');
    fixture.componentInstance.switchTrackingMode('grouped');
    fixture.detectChanges();
    const view: HTMLElement = fixture.nativeElement;
    const next = view.querySelector<HTMLButtonElement>('button[aria-label="Siguiente"]')!;
    const previous = view.querySelector<HTMLButtonElement>('button[aria-label="Anterior"]')!;
    expect(previous.disabled).toBe(true);
    expect(view.querySelectorAll('.batch-card tbody tr')).toHaveLength(5);
    for (let page = 1; page < 7; page++) {
      next.click();
      fixture.detectChanges();
    }
    expect(next.disabled).toBe(true);
    expect(view.querySelectorAll('.batch-card tbody tr')).toHaveLength(4);
    expect(view.querySelector('.batch-card')?.textContent).toContain('Estudiante 34');
    expect(view.querySelector('.batch-metrics')?.textContent).toContain('2/34');
    previous.click();
    fixture.detectChanges();
    expect(view.querySelector('.batch-card')?.textContent).toContain('Estudiante 26');
  });
  it.each([['docente-a', 'G24'], ['docente-b', '']])(
    'recupera el destinatario del borrador únicamente para su docente (%s)',
    async (owner, group) => {
      const previous = history.state;
      try {
        user.set({ rol: 'teacher', id: owner });
        history.replaceState({ deliveryTarget: { owner: 'docente-a', group: 'G24', email: 'alumna@example.org' } }, '');
        const fixture = TestBed.createComponent(TeacherAssignmentsComponent);
        await fixture.whenStable();
        expect(fixture.componentInstance.group).toBe(group);
        expect(fixture.componentInstance.email).toBe(group ? 'alumna@example.org' : '');
        expect(service.deliver).not.toHaveBeenCalled();
      } finally {
        history.replaceState(previous, '');
      }
    },
  );
  it('asigna el recurso seleccionado y conserva el identificador al reintentar', async () => {
    resourceParam = 'integral-id';
    detail.mockReturnValue(
      of({
        status: 'succeeded',
        preparation: { id: resourceParam },
        resource: { title: 'Integrales' },
      }),
    );
    service.deliver.mockReturnValue(throwError(() => new Error('offline')));
    const f = TestBed.createComponent(TeacherAssignmentsComponent);
    await f.whenStable();
    const c = f.componentInstance;
    c.email = 'estudiante.demo@example.org';
    c.review();
    c.create();
    c.create();
    expect(service.deliver.mock.calls[0][0]).toMatchObject({
      resource_id: resourceParam,
      version: 'resource-v1',
      title: 'Integrales',
    });
    expect(service.deliver.mock.calls[0][0].id).toBe(service.deliver.mock.calls[1][0].id);
    expect(f.nativeElement.textContent).toContain('sin calificación automática');
  });
  it('bloquea un recurso pendiente o inaccesible sin asignar derivadas por error', async () => {
    resourceParam = 'pending-id';
    detail.mockReturnValue(of({ status: 'prepared', resource: null }));
    const f = TestBed.createComponent(TeacherAssignmentsComponent);
    await f.whenStable();
    f.componentInstance.title = 'Integrales';
    f.componentInstance.email = 'estudiante.demo@example.org';
    f.componentInstance.create();
    expect(service.deliver).not.toHaveBeenCalled();
    expect(f.nativeElement.textContent).toContain('antes de asignarlo');
  });
  it('oculta creación al estudiante y muestra enlace a su actividad', async () => {
    user.set({ rol: 'student' });
    service.list.mockReturnValue(
      of({
        items: [
          {
            id: 'abc',
            status: 'open',
            title: 'Reglas',
            version: 'reglas-v1',
            attempts: 0,
            best_score: null,
            created_at: '2026-10-14T12:00:00Z',
          },
        ],
        total: 1,
        offset: 0,
        limit: 10,
      }),
    );
    const f = TestBed.createComponent(StudentAssignmentsComponent);
    await f.whenStable();
    expect(f.nativeElement.querySelector('form')).toBeNull();
    expect(f.nativeElement.querySelector('a[href="/actividades/abc"]')).not.toBeNull();
    expect(service.deliver).not.toHaveBeenCalled();
  });
  it('reutiliza identificador al reintentar y evita envíos simultáneos', async () => {
    const f = TestBed.createComponent(TeacherAssignmentsComponent);
    await f.whenStable();
    const c = f.componentInstance;
    c.title = ' Repaso ';
    c.email = 'estudiante.demo@example.org';
    service.deliver.mockReturnValueOnce(throwError(() => new Error('offline')));
    c.review();
    c.create();
    const id = service.deliver.mock.calls[0][0].id;
    const pending = new Subject<Assignment>();
    service.deliver.mockReturnValue(pending);
    c.create();
    c.create();
    expect(service.deliver).toHaveBeenCalledTimes(2);
    expect(service.deliver.mock.calls[1][0].id).toBe(id);
    pending.next({} as Assignment);
    pending.complete();
    expect(c.success()).toContain('Actividad asignada');
  });
  it('confirma antes de cerrar, permite reintentar y conserva resultados', async () => {
    const item: Assignment = {
      id: 'abc',
      title: 'Reglas',
      version: 'reglas-v1',
      instructions: '',
      student_email: 'estudiante.demo@example.org',
      created_at: '2026-10-15T12:00:00Z',
      status: 'open',
      status_changed_at: null,
      attempts: 1,
      best_score: 3,
    };
    service.list.mockReturnValue(of({ items: [item], total: 1, offset: 0, limit: 10 }));
    const f = TestBed.createComponent(TeacherAssignmentsComponent);
    await f.whenStable();
    const c = f.componentInstance;
    const button = (label: string) =>
      Array.from(f.nativeElement.querySelectorAll('button') as NodeListOf<HTMLButtonElement>).find(
        (b) => b.textContent?.trim() === label,
      )!;
    expect(c.activeView()).toBe('assign');
    expect(f.nativeElement.querySelector('.activity-stats')).toBeNull();
    c.activeView.set('tracking');
    await f.whenStable();
    button('Ver detalle').click();
    await f.whenStable();
    button('Cerrar actividad').click();
    await f.whenStable();
    expect(service.changeStatus).not.toHaveBeenCalled();
    expect(f.nativeElement.textContent).toContain('Los resultados guardados se conservan');
    service.changeStatus.mockReturnValueOnce(
      throwError(() => ({
        error: { detail: 'El estado cambió. Actualiza las actividades antes de continuar.' },
      })),
    );
    button('Confirmar cambio').click();
    await f.whenStable();
    expect(f.nativeElement.querySelector('[role=alert]').textContent).toContain('El estado cambió');
    expect(c.page()!.items[0].status).toBe('open');
    const pending = new Subject<Assignment>();
    service.changeStatus.mockReturnValue(pending);
    button('Confirmar cambio').click();
    c.confirmStatus();
    expect(service.changeStatus).toHaveBeenCalledTimes(2);
    pending.next({ ...item, status: 'closed', status_changed_at: '2026-10-15T13:00:00Z' });
    pending.complete();
    await f.whenStable();
    expect(c.page()!.items[0].best_score).toBe(3);
    expect(button('Reactivar actividad')).toBeDefined();
    expect(f.nativeElement.textContent).toContain('Cerrada');
    expect(c.pendingChange()).toBeNull();
    user.set({ rol: 'student' });
    c.requestStatus(c.page()!.items[0], 'open');
    c.confirmStatus();
    await f.whenStable();
    expect(service.changeStatus).toHaveBeenCalledTimes(2);
    service.list.mockReturnValue(of({ items: c.page()!.items, total: 1, offset: 0, limit: 10 }));
    f.destroy();
    const student = TestBed.createComponent(StudentAssignmentsComponent);
    await student.whenStable();
    expect(student.nativeElement.textContent).not.toContain('Reactivar actividad');
    expect(student.nativeElement.querySelector('a[href="/actividades/abc"]').textContent).toContain(
      'Ver resultados',
    );
  });
  it('al cambiar un recurso por ejercicios muestra y envía solo el contenido elegido', async () => {
    resourceParam = 'integral-id';
    detail.mockReturnValue(
      of({
        status: 'succeeded',
        preparation: { id: resourceParam },
        resource: { title: 'Integrales' },
      }),
    );
    service.deliver.mockReturnValue(throwError(() => new Error('offline')));
    const f = TestBed.createComponent(TeacherAssignmentsComponent);
    await f.whenStable();
    const c = f.componentInstance;
    const content = f.debugElement.query(By.css('ng-select[name="version"]'));
    content.triggerEventHandler('ngModelChange', c.banks[0].version);
    await f.whenStable();
    c.email = 'estudiante.demo@example.org';
    expect(f.nativeElement.textContent).not.toContain('Se comparte con sus fuentes y soluciones');
    c.review();
    c.create();
    expect(service.deliver.mock.calls[0][0].resource_id).toBeUndefined();
    expect(service.deliver.mock.calls[0][0].version).toBe(c.banks[0].version);
    expect(f.nativeElement.querySelector('a[href="/practica"]')).toBeNull();
  });
  it('separa elegir material guardado de crear uno nuevo', () => {
    const fixture = TestBed.createComponent(TeacherAssignmentsComponent);
    fixture.detectChanges();
    const links: HTMLAnchorElement[] = Array.from(
      fixture.nativeElement.querySelectorAll('.resource-actions a'),
    );
    expect(links[0].textContent).toContain('Elegir recurso guardado');
    expect(links[0].getAttribute('href')).toBe('/recursos?view=saved&action=assign');
    expect(links[1].textContent).toContain('Crear recurso nuevo');
    expect(links[1].getAttribute('href')).toBe('/recursos');
    expect(service.deliver).not.toHaveBeenCalled();
  });
});
