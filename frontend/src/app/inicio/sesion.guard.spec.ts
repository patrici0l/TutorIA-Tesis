import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  provideRouter,
  Router,
  RouterStateSnapshot,
  UrlTree,
} from '@angular/router';
import { firstValueFrom, Observable, of } from 'rxjs';
import { AuthService } from './sesion.service';
import { authGuard } from './sesion.guard';

describe('Rutas protegidas', () => {
  it.each([
    ['student', 'teacher', '/inicio'],
    ['teacher', 'student', '/inicio'],
    ['admin', 'teacher', true],
    ['student', 'student', true],
  ] as const)('comprueba el acceso de %s al espacio %s', async (rol, workspace, expected) => {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), {
        provide: AuthService, useValue: { ensureSession: () => of(true), user: () => ({ rol }) },
      }],
    });
    const value = await firstValueFrom(TestBed.runInInjectionContext(() =>
      authGuard(Object.assign({} as ActivatedRouteSnapshot, { data: { workspace } }), {} as RouterStateSnapshot),
    ) as Observable<boolean | UrlTree>);
    expect(value instanceof UrlTree ? TestBed.inject(Router).serializeUrl(value) : value).toBe(expected);
  });

  it.each([true, false])('solo permite entrar con sesión válida: %s', async (valid) => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        { provide: AuthService, useValue: { ensureSession: () => of(valid) } },
      ],
    });
    const result = TestBed.runInInjectionContext(() =>
      authGuard({} as ActivatedRouteSnapshot, {} as RouterStateSnapshot),
    ) as Observable<boolean | UrlTree>;
    const value = await firstValueFrom(result);
    if (valid) expect(value).toBe(true);
    else expect(TestBed.inject(Router).serializeUrl(value as UrlTree)).toBe('/login');
  });
});
