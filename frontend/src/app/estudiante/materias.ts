import { PaginadorComponent } from '../compartido/actividades/paginador';
import { MathTextDirective } from '../compartido/texto-matematico.directive';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import type { LearningCourse } from './solicitar';

interface CourseSource { id: string; title: string; version_number: number }

@Component({
  imports: [PaginadorComponent, MathTextDirective, RouterLink],
  templateUrl: './materias.html',
  styleUrl: './materias.scss',
})
export class CoursesComponent {
  private readonly http = inject(HttpClient);
  private readonly destroy = inject(DestroyRef);
  private sourceRequest?: Subscription;
  readonly courses = signal<LearningCourse[] | null>(null);
  readonly selected = signal<LearningCourse | null>(null);
  readonly courseError = signal(false);
  readonly sourceError = signal(false);
  readonly sourceOffset = signal(0);
  readonly sources = signal<CourseSource[] | null>(null);
  readonly tabs = ['Resumen y apoyo', 'Autoevaluación', 'Fuentes del docente'] as const;
  readonly tab = signal<(typeof this.tabs)[number]>('Resumen y apoyo');
  constructor() { this.load(); }
  load() {
    this.courseError.set(false);
    this.http.get<LearningCourse[]>('/api/v1/learning/courses').pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: rows => { this.courses.set(rows); this.select(rows[0] ?? null); },
      error: () => this.courseError.set(true),
    });
  }
  select(course: LearningCourse | null) {
    this.sourceRequest?.unsubscribe();
    this.selected.set(course);
    this.tab.set('Resumen y apoyo');
    this.sourceOffset.set(0);
    this.sources.set(null);
    this.sourceError.set(false);
  }
  open(tab: (typeof this.tabs)[number]) {
    this.tab.set(tab);
    const course = this.selected();
    if (!course || tab !== 'Fuentes del docente' || this.sources()) return;
    this.sourceRequest?.unsubscribe();
    this.sourceError.set(false);
    this.sourceRequest = this.http.get<CourseSource[]>('/api/v1/learning/courses/' + encodeURIComponent(course.id) + '/sources')
      .pipe(takeUntilDestroyed(this.destroy)).subscribe({
        next: rows => this.sources.set(rows), error: () => this.sourceError.set(true),
      });
  }
}
