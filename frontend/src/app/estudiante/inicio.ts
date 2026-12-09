import { Component, DestroyRef, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DatePipe } from '@angular/common';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AssignmentService } from '../compartido/actividades/actividades.service';
import { AssignmentPage } from '../compartido/actividades/actividades.model';
import { PracticeProgress, PracticeService } from './practica/practica.service';

@Component({
  selector: 'app-student-home',
  imports: [RouterLink, DatePipe],
  templateUrl: './inicio.html',
  styleUrl: './inicio.scss',
})
export class StudentHomeComponent {
  private readonly assignments = inject(AssignmentService);
  private readonly practice = inject(PracticeService);
  private readonly destroy = inject(DestroyRef);
  readonly activities = signal<AssignmentPage | null>(null);
  readonly progress = signal<PracticeProgress | null>(null);
  readonly activityError = signal(false);
  readonly progressError = signal(false);
  constructor() {
    this.loadActivities();
    this.loadProgress();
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
}
