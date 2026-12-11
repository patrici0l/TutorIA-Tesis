import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Observable, switchMap } from 'rxjs';
import { PaginadorComponent } from '../../compartido/actividades/paginador';
import { AuthService } from '../../inicio/sesion.service';
import { Catalog, groupsUrl, Parallel } from './catalogo';

@Component({
  imports: [FormsModule, RouterLink, PaginadorComponent],
  templateUrl: './paralelos.html',
  styleUrl: './paralelos.scss',
})
export class ParallelsComponent {
  private readonly http = inject(HttpClient);
  readonly auth = inject(AuthService);
  readonly catalog = signal<Catalog>({groups: [], students: []});
  readonly selected = signal<Parallel | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly notice = signal('');
  readonly query = signal('');
  readonly adding = signal(false);
  readonly people = computed(() => {
    const emails = new Set(this.selected()?.emails);
    const term = this.query().trim().toLowerCase();
    return this.catalog().students.filter(person =>
      emails.has(person.email.toLowerCase()) !== this.adding() &&
      [person.nombre, person.apellido, person.email].join(' ').toLowerCase().includes(term));
  });
  code = '';
  course = '';
  editing = false;
  creating = false;
  groupOffset = 0;
  offset = 0;
  confirm = '';

  constructor() { this.refresh(); }

  refresh(action?: Observable<unknown>, message = '') {
    if (this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    const load = () => this.http.post<Catalog>(groupsUrl + '/catalog', {});
    let id = this.selected()?.id;
    const request = action ? action.pipe(switchMap(result => {
      if (this.creating) id = (result as {id: string}).id;
      this.notice.set(message);
      return load();
    })) : load();
    request.subscribe({
      next: data => {
        this.catalog.set(data);
        this.selected.set(data.groups.find(g => g.id === id) ?? null);
        this.editing = this.creating = false;
        this.confirm = '';
        this.groupOffset = Math.max(0, Math.floor(data.groups.findIndex(g => g.id === id) / 5) * 5);
        if (this.offset >= this.people().length) this.offset = 0;
        this.busy.set(false);
      },
      error: err => {
        this.busy.set(false);
        this.error.set(err.status === 403 ? 'Disponible con cuentas sintéticas de docente.' :
          err.status === 409 ? err.error.detail : 'No pudimos completar la operación. Actualiza la lista.');
      },
    });
  }

  open(group: Parallel | null) {
    this.selected.set(group);
    this.creating = !group;
    this.editing = !group;
    this.notice.set('');
    this.error.set('');
    this.code = group?.code ?? '';
    this.course = group?.course ?? '';
    this.mode(false);
  }

  mode(add: boolean) {
    this.adding.set(add);
    this.query.set('');
    this.offset = 0;
    this.confirm = '';
  }

  save() {
    const data = {code: this.code.trim(), course: this.course.trim()};
    const group = this.selected();
    this.refresh(group ? this.http.put(groupsUrl + '/' + group.id, data) :
      this.http.post(groupsUrl, data), group ? 'Cambios guardados.' : 'Paralelo creado.');
  }

  update(group: Parallel, email: string, active: boolean) {
    this.refresh(this.http.post(groupsUrl + '/' + group.id + '/membership', {email, active}),
      active ? 'Estudiante agregado.' : 'Estudiante retirado.');
  }

  archive(group: Parallel) {
    this.refresh(this.http.post(groupsUrl + '/' + group.id + '/archive', {}), 'Paralelo archivado.');
  }
}
