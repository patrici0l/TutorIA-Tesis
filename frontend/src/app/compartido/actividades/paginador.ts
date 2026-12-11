import { Component, input, output } from '@angular/core';

@Component({
  selector: 'app-paginador',
  template: `
    @if (total() > limit()) {
      <nav class="pagination" [attr.aria-label]="label()">
        <button type="button" class="secondary" aria-label="Anterior"
          [disabled]="busy() || offset() === 0" (click)="move.emit(offset() - limit())"><span aria-hidden="true">←</span> Anterior</button>
        <span aria-live="polite">{{ offset() + 1 }}–{{ end }} de {{ total() }}</span>
        <button type="button" class="secondary" aria-label="Siguiente"
          [disabled]="busy() || end >= total()" (click)="move.emit(offset() + limit())">Siguiente <span aria-hidden="true">→</span></button>
      </nav>
    }
  `,
  styles: [`
    nav {
      display: flex; align-items: center; justify-content: space-between;
      gap: .5rem; margin-top: 1rem; padding-top: 1rem;
      border-top: 1px solid var(--border);
    }
    nav > span {
      text-align: center; font-size: .8125rem; font-weight: 500;
      font-variant-numeric: tabular-nums; color: var(--muted);
    }
    button {
      min-height: 2.75rem; padding: .45rem .75rem; border: 1px solid var(--border);
      border-radius: var(--radius-sm); background: white; color: var(--blue);
      font: inherit; font-size: .875rem; font-weight: 600; cursor: pointer;
    }
    button:hover:enabled { background: #edf5fc; border-color: #a7c6e2; }
    button:disabled { background: var(--paper-warm); color: var(--muted); cursor: default; }
    button:focus-visible { outline: 2px solid var(--blue); outline-offset: 2px; }
    @media (max-width: 400px) {
      button { padding-inline: .45rem; }
      button span { display: none; }
    }
  `],
})
export class PaginadorComponent {
  readonly label = input.required<string>();
  readonly offset = input.required<number>();
  readonly total = input.required<number>();
  readonly limit = input(5);
  readonly busy = input(false);
  readonly move = output<number>();

  get end() { return Math.min(this.offset() + this.limit(), this.total()); }
}
