import { NgTemplateOutlet } from '@angular/common';
import { navigationItems } from './enlaces';
// Presenta destinos por rol y restaura el foco al cerrar el menú modal.
import { Component, computed, ElementRef, inject, signal, viewChild } from '@angular/core';
import { NavigationEnd, Router, RouterLink, RouterLinkActive } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { AuthService } from '../../inicio/sesion.service';

@Component({
  selector: 'app-workspace-navigation',
  host: { '[class.sidebar-collapsed]': 'collapsed()' },
  imports: [RouterLink, RouterLinkActive, NgTemplateOutlet],
  templateUrl: './navegacion.html',
  styleUrl: './navegacion.scss',
})
export class NavigationComponent {
  private readonly auth = inject(AuthService);
  readonly panel = viewChild<ElementRef<HTMLDialogElement>>('panel');
  private readonly trigger = viewChild<ElementRef<HTMLButtonElement>>('trigger');
  readonly icons: Record<string, string> = {
    '/inicio': 'M3 10l9-7 9 7v10h-6v-6H9v6H3z',
    '/materias': 'M3 4q5-1 9 2 4-3 9-2v14q-5-1-9 2-4-3-9-2z M12 6v14',
    '/actividades': 'M7 5H4v16h16V5h-3 M8 3h8v4H8z M8 13l3 3 5-6',
    '/practica': 'M4 20l4-1 12-12-3-3L5 16z M14 7l3 3',
    '/historial': 'M3 12a9 9 0 1 0 2-6L2 9 M2 4v5h5 M12 7v5l3 2',
  };
  readonly collapsed = signal(true);
  toggleSidebar() { this.collapsed.update(value => !value); }
  readonly open = signal(false);
  readonly items = computed(() => {
    const user = this.auth.user();
    if (!user) return [];
    return navigationItems(user.rol);
  });

  constructor() {
    inject(Router)
      .events.pipe(takeUntilDestroyed())
      .subscribe((event) => {
        if (event instanceof NavigationEnd) this.close();
      });
  }
  toggle() {
    if (this.open()) return this.close();
    this.panel()?.nativeElement.showModal();
    this.open.set(true);
  }
  close() {
    if (!this.open()) return;
    this.panel()?.nativeElement.close();
    this.open.set(false);
    this.trigger()?.nativeElement.focus();
  }
  cancel(event: Event) {
    event.preventDefault();
    this.close();
  }
  backdrop(event: MouseEvent) {
    if (event.target === this.panel()?.nativeElement) this.close();
  }
}
