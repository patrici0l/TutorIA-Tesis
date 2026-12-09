// Comprueba la sesión en servidor antes de activar rutas restringidas.
import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { map } from 'rxjs';
import { AuthService } from './sesion.service';

export const authGuard: CanActivateFn = (route) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  return auth.ensureSession().pipe(map((ok) => {
    if (!ok) return router.createUrlTree(['/login']);
    const workspace = route.data?.['workspace'];
    if (!workspace) return true;
    const role = auth.user()?.rol;
    const allowed = workspace === 'student' ? role === 'student' : role === 'teacher' || role === 'admin';
    return allowed || router.createUrlTree(['/inicio']);
  }));
};
