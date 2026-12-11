// Mantiene la identidad en memoria; la cookie de sesión permanece bajo control del servidor.
import { Catalog, groupsUrl } from '../profesor/paralelos/catalogo';
import { inject, Injectable, signal } from '@angular/core';
import { HttpBackend, HttpClient, HttpErrorResponse } from '@angular/common/http';
import { catchError, map, Observable, of, tap, throwError } from 'rxjs';
import { SessionResponse, User } from './sesion.model';

@Injectable({ providedIn: 'root' })
export class AuthService {
  // Evita el ciclo con el interceptor que depende de este servicio.
  private readonly http = new HttpClient(inject(HttpBackend));
  private readonly currentUser = signal<User | null>(null);
  readonly user = this.currentUser.asReadonly();
  readonly mode = signal<'mock' | 'cas' | null>(null);
  readonly accounts = signal(false);
  readonly unavailable = signal(false);

  clear() {
    this.currentUser.set(null);
    this.mode.set(null);
    this.accounts.set(false);
  }
  login(email: string, password: string) {
    return this.http.post<void>('/api/v1/auth/accounts/login', {email, password},
      {headers: {'X-Prototipo-Client': 'web'}});
  }
  catalog() {
    return this.http.post<Catalog>(groupsUrl + '/catalog', {}, {headers: {'X-Prototipo-Client': 'web'}});
  }
  students() {
    return this.http.get<{email: string; group: string; nombre: string; apellido: string}[]>('/api/v1/auth/accounts/students');
  }
  configuration() {
    return this.http.get<{ accounts?: boolean; auth_mode: 'mock' | 'cas' }>('/api/v1/auth/config');
  }
  check(): Observable<SessionResponse> {
    return this.http.get<SessionResponse>('/api/v1/auth/me').pipe(
      tap((session) => {
        this.currentUser.set(session.user);
        this.mode.set(session.auth_mode);
        this.accounts.set(!!session.accounts);
        this.unavailable.set(false);
      }),
    );
  }
  ensureSession() {
    return this.check().pipe(
      map(() => true),
      catchError((error: HttpErrorResponse) => {
        this.clear();
        this.unavailable.set(error.status !== 401);
        return of(false);
      }),
    );
  }
  logout() {
    return this.http
      .post<void>('/api/v1/auth/logout', {}, { headers: { 'X-Prototipo-Client': 'web' } })
      .pipe(
        tap(() => this.clear()),
        catchError((error) => throwError(() => error)),
      );
  }
}
