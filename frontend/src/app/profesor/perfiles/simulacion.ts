import { Catalog } from '../paralelos/catalogo';
import { PaginadorComponent } from '../../compartido/actividades/paginador';
import { MathTextDirective } from '../../compartido/texto-matematico.directive';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../../inicio/sesion.service';
import { ProfilesComponent } from './perfiles';

@Component({
  selector: 'app-class-simulation',
  imports: [PaginadorComponent, MathTextDirective, FormsModule, RouterLink, ProfilesComponent],
  templateUrl: './simulacion.html',
  styleUrl: './simulacion.scss',
})
export class ClassSimulationComponent implements OnInit {
  private readonly route = inject(ActivatedRoute);
  readonly auth = inject(AuthService);
  readonly activeTab = signal<'profiles' | 'simulation'>('profiles');
  readonly catalog = signal<Catalog>({groups: [], students: []});
  get selectedGroup() { return this.catalog().groups.find(g => (g.legacy || g.id) === this.group); }
  get template() { return this.group === 'G24' ? this.groups.G24 : this.groups.G3; }
  readonly rosterStatus = signal<'loading' | 'ready' | 'error' | 'unavailable'>('loading');
  group = 'G3';
  individual = false;
  query = '';
  student = '';
  scenario: 'refuerzo' | 'practica' | 'reto' | 'pendiente' | '' = '';
  preview = false;

  readonly supports = [
    {id: 'refuerzo', label: 'Refuerzo paso a paso', hint: 'Empezar con un ejemplo resuelto.'},
    {id: 'practica', label: 'Práctica guiada', hint: 'Resolver con apoyo y comprobar el resultado.'},
    {id: 'reto', label: 'Reto autónomo', hint: 'Variar el problema y justificar una solución propia.'},
    {id: 'pendiente', label: 'Diagnóstico inicial', hint: 'Explorar qué sabe el estudiante antes de elegir un apoyo.'},
  ] as const;

  ngOnInit() {
    if (this.route.snapshot.queryParamMap.get('tab') === 'simulation') {
      this.activeTab.set('simulation');
    }
    if (this.auth.mode() === 'mock' && ['teacher', 'admin'].includes(this.auth.user()?.rol ?? '')) {
      this.loadStudents();
    }
  }
  loadStudents() {
    this.rosterStatus.set('loading');
    this.auth.catalog().subscribe({
      next: data => {
        this.catalog.set(data);
        const first = data.groups[0];
        this.group = first?.legacy || first?.id || '';
        this.resetRecipient();
        this.rosterStatus.set('ready');
      },
      error: error => {
        if (error.status === 403) {
          this.individual = false;
          this.resetRecipient();
          this.rosterStatus.set('unavailable');
        } else {
          this.rosterStatus.set('error');
        }
      }
    });
  }
  studentOffset = 0;
  changeStudentPage(offset: number) {
    this.studentOffset = offset;
    this.student = '';
    this.preview = false;
  }
  resetRecipient() {
    this.query = '';
    this.changeStudentPage(0);
  }
  get matches() {
    const normalize = (value: string) => value.toLocaleLowerCase('es').normalize('NFD').replace(/\p{M}/gu, '');
    const query = normalize(this.query.trim());
    return this.catalog().students.filter(person => this.selectedGroup?.emails.includes(person.email.toLowerCase()) &&
      normalize(person.nombre + ' ' + person.apellido + ' ' + person.email).includes(query));
  }
  get recipient() {
    const person = this.matches.find(p => p.email === this.student);
    return this.individual && person ? person.email : 'Todo el grupo';
  }
  get supportLabel() { return this.supports.find(s => s.id === this.scenario)?.label; }
  get exercise() {
    if (!this.selectedGroup?.legacy) return 'Elige un tema de la asignatura al preparar el recurso.';
    if (this.scenario !== 'pendiente') return this.template.exercise;
    return this.group === 'G3' ? '¿Cómo identificarías la cantidad inicial y el cambio por minuto en un problema de volumen?' :
      '¿Qué relación hay entre las pendientes de dos rectas perpendiculares?';
  }
  readonly groups = {
    G3: {size: 36, topic: 'modelación lineal', exercise: 'Un depósito contiene 90 litros y pierde 3 litros por minuto. Expresa el volumen en función del tiempo e indica hasta cuándo vale el modelo.'},
    G24: {size: 34, topic: 'perpendicularidad y distancia', exercise: 'Dibuja la recta y = 2x y el punto (0, 5). Encuentra el pie de la perpendicular y calcula la distancia.'}
  };
  readonly activities = {
    refuerzo: 'El docente resuelve primero un ejemplo análogo y pide identificar los datos y justificar el primer paso del ejercicio.',
    practica: 'Resolver el ejercicio en parejas y comprobar el resultado por sustitución.',
    reto: 'Resolver de forma autónoma, variar un dato y explicar cómo cambia el resultado.',
    pendiente: 'Proponer una pregunta diagnóstica breve antes de elegir el tipo de apoyo.'
  };
}
