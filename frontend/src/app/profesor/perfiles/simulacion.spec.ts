import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { AuthService } from '../../inicio/sesion.service';
import { ClassSimulationComponent } from './simulacion';

describe('Perfiles unificados y simulación', () => {
  const user = signal({ id: 't1', rol: 'teacher' });
  let http: HttpTestingController;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ClassSimulationComponent],
      providers: [
        provideRouter([]),
        provideHttpClient(),
        provideHttpClientTesting(),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { queryParamMap: convertToParamMap({}) } },
        },
        {
          provide: AuthService,
          useValue: {
            user,
            mode: () => 'accounts',
            students: () => [],
          },
        },
      ],
    }).compileComponents();
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('muestra las pestañas de perfiles de aprendizaje y planificación por paralelo', () => {
    const fixture = TestBed.createComponent(ClassSimulationComponent);
    fixture.detectChanges();
    http.expectOne('/api/v1/profiles?offset=0&limit=5').flush({
      items: [],
      total: 0,
      offset: 0,
      limit: 5,
    });
    const buttons = Array.from(
      fixture.nativeElement.querySelectorAll('.workspace-tabs button') as NodeListOf<HTMLButtonElement>,
    );
    expect(buttons.map((b) => b.textContent?.trim())).toEqual([
      'Perfiles de aprendizaje',
      'Preparar actividad por paralelo',
    ]);
    expect(fixture.componentInstance.activeTab()).toBe('profiles');
    buttons[1].click();
    fixture.detectChanges();
    expect(fixture.componentInstance.activeTab()).toBe('simulation');
    expect(fixture.nativeElement.querySelector('h1').textContent).toBe('Perfiles y planificación de clase');
    expect(fixture.nativeElement.textContent).toContain('Este escenario utiliza estudiantes sintéticos.');
  });
});
