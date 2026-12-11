import { MathTextDirective } from '../compartido/texto-matematico.directive';
import { Component, DestroyRef, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { RouterLink } from '@angular/router';
import { DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AssignmentService } from '../compartido/actividades/actividades.service';
import { AssignmentPage } from '../compartido/actividades/actividades.model';
import { PracticeProgress, PracticeService } from './practica/practica.service';
import type { LearningCourse } from './solicitar';

@Component({
  selector: 'app-student-home',
  imports: [MathTextDirective, RouterLink, DatePipe],
  templateUrl: './inicio.html',
  styleUrl: './inicio.scss',
})
export class StudentHomeComponent {
  private readonly http = inject(HttpClient);
  private readonly assignments = inject(AssignmentService);
  private readonly practice = inject(PracticeService);
  private readonly destroy = inject(DestroyRef);
  readonly activities = signal<AssignmentPage | null>(null);
  readonly progress = signal<PracticeProgress | null>(null);
  readonly courses = signal<LearningCourse[] | null>(null);
  readonly activityError = signal(false);
  readonly progressError = signal(false);
  readonly coursesError = signal(false);

  constructor() {
    this.loadActivities();
    this.loadProgress();
    this.loadCourses();
  }
  loadActivities() {
    this.activityError.set(false);
    this.assignments.list(0, 3, true).pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: page => this.activities.set(page), error: () => this.activityError.set(true),
    });
  }
  loadProgress() {
    this.progressError.set(false);
    this.practice.progress().pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: page => this.progress.set(page), error: () => this.progressError.set(true),
    });
  }
  loadCourses() {
    this.coursesError.set(false);
    this.http.get<LearningCourse[]>('/api/v1/learning/courses').pipe(takeUntilDestroyed(this.destroy)).subscribe({
      next: rows => this.courses.set(rows), error: () => this.coursesError.set(true),
    });
  }
}
