import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';
import { AuthService } from '../../inicio/sesion.service';
import { AssignmentPracticeComponent } from './resolver';
import { PreparationComponent } from '../../profesor/recursos/preparar';

describe('Entregas de actividades ampliadas y pool multi-API', () => {
  const user = signal({ id: 's1', rol: 'student' });
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AssignmentPracticeComponent, PreparationComponent],
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: ActivatedRoute,
          useValue: {
            paramMap: of(convertToParamMap({ id: 'a1' })),
            snapshot: { queryParamMap: convertToParamMap({}) },
          },
        },
        { provide: AuthService, useValue: { user, mode: () => 'accounts' } },
      ],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('envía respuesta escrita en ejercicios asignados y actualiza entregas', async () => {
    user.set({ id: 's1', rol: 'student' });
    const fixture = TestBed.createComponent(AssignmentPracticeComponent);
    fixture.detectChanges();

    const exerciseDetail = {
      id: 'a1',
      version: 'resource-v1',
      title: 'Práctica de potencia',
      instructions: 'Muestra tu desarrollo.',
      student_email: 'alan@tutoria.com',
      created_at: '2026-12-10T10:00:00Z',
      status: 'open',
      status_changed_at: null,
      attempts: 0,
      max_attempts: 2,
      best_score: null,
      max_score: null,
      completed: false,
      resource_id: 'r1',
      resource_type: 'EXERCISE',
      resource: {
        resource_type: 'EXERCISE',
        title: 'Derivar x^3',
        statement: { text: 'Deriva f(x)=x^3', citations: ['S1'] },
        hints: [{ text: 'Aplica n*x^(n-1)', citations: ['S1'] }],
        solution_steps: [{ text: '3x^2', citations: ['S1'] }],
        answer: { text: '3x^2', citations: ['S1'] },
      },
      sources: [],
      submissions: [],
    };
    http.expectOne('/api/v1/practice/assignments/a1').flush(exerciseDetail);
    fixture.detectChanges();
    await fixture.whenStable();

    const component = fixture.componentInstance;
    component.responseText = 'f\'(x) = 3x^2';
    component.submitWritten();

    const submitReq = http.expectOne('/api/v1/practice/assignments/a1/submit');
    expect(submitReq.request.body.response_text).toBe("f'(x) = 3x^2");
    submitReq.flush({
      id: submitReq.request.body.id,
      assignment_id: 'a1',
      resource_type: 'EXERCISE',
      answers: null,
      response_text: "f'(x) = 3x^2",
      completed: true,
      score: null,
      max_score: null,
      created_at: '2026-12-10T10:05:00Z',
    });

    http.expectOne('/api/v1/practice/assignments/a1').flush({
      ...exerciseDetail,
      attempts: 1,
      completed: true,
      submissions: [
        {
          id: submitReq.request.body.id,
          source: 'activity',
          answers: null,
          response_text: "f'(x) = 3x^2",
          completed: true,
          score: null,
          max_score: null,
          created_at: '2026-12-10T10:05:00Z',
        },
      ],
    });
    fixture.detectChanges();
    expect(component.submitSuccess()).toContain('guardada');
    expect(fixture.nativeElement.textContent).toContain("f'(x) = 3x^2");
  });

  it('permite seleccionar cuenta y modelo de IA al docente en Recursos', () => {
    user.set({ id: 't1', rol: 'teacher' });
    const fixture = TestBed.createComponent(PreparationComponent);
    fixture.detectChanges();
    http.expectOne('/api/v1/documents?limit=5&offset=0').flush({
      items: [],
      total: 0,
      offset: 0,
      limit: 5,
    });
    http.expectOne('/api/v1/content/quota').flush({
      enabled: true,
      daily_limit: 10,
      used: 1,
      remaining: 9,
      resets_at: '2026-12-11T00:00:00Z',
      max_output_tokens: 4096,
      timeout_seconds: 30,
    });

    const component = fixture.componentInstance;
    component.result.set({
      id: 'prep-1',
      status: 'prepared',
      topic: 'Límites',
      learning_objective: 'Comprender límites laterales',
      resource_type: 'EXPLANATION',
      difficulty: 'basic',
      question_count: null,
      sources: [],
    });
    component.showResult();
    fixture.detectChanges();

    component.toggleProvidersPanel();
    http.expectOne('/api/v1/content/providers').flush({
      enabled: true,
      total_daily_limit: 10,
      total_used: 1,
      total_remaining: 9,
      resets_at: '2026-12-11T00:00:00Z',
      slots: [
        {
          alias: 'openai:1',
          label: 'OpenAI · Cuenta 1',
          provider: 'openai',
          model: 'gpt-4o-mini',
          available_models: ['gpt-4o-mini', 'gpt-4o'],
          enabled: true,
          daily_limit: 5,
          used: 0,
          remaining: 5,
          cooldown_active: false,
          busy: false,
        },
      ],
    });
    component.onSlotChange('openai:1');
    component.selectedModel = 'gpt-4o';
    component.generate();

    const genReq = http.expectOne('/api/v1/content/prep-1/generate');
    expect(genReq.request.body).toEqual({
      provider_slot: 'openai:1',
      preferred_model: 'gpt-4o',
    });
    genReq.flush({ id: 'prep-1', status: 'failed', resource: null, message: 'Prueba ok' });
    http.expectOne('/api/v1/content/providers').flush({
      enabled: true,
      total_daily_limit: 10,
      total_used: 2,
      total_remaining: 8,
      resets_at: '2026-12-11T00:00:00Z',
      slots: [],
    });
    fixture.detectChanges();
    http.expectOne('/api/v1/content/quota').flush({
      enabled: true,
      daily_limit: 10,
      used: 2,
      remaining: 8,
      resets_at: '2026-12-11T00:00:00Z',
      max_output_tokens: 4096,
      timeout_seconds: 30,
    });
  });
});
