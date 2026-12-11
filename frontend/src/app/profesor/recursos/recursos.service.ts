// Distingue consultas de historial/cupo de las escrituras de preparación y generación.
import { inject, Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { HistoryPage, HistoryDetail } from './historial.model';
import {
  ComparisonCase,
  PreparationRequest,
  PreparationResponse,
  GenerationResponse,
} from '../../compartido/recursos/recursos.model';

export interface GenerationQuota {
  enabled: boolean;
  daily_limit: number;
  used: number;
  remaining: number;
  resets_at: string;
  max_output_tokens: number;
  timeout_seconds: number;
}

export interface ProviderSlotInfo {
  alias: string;
  label: string;
  provider: 'gemini' | 'openai' | 'claude';
  model: string;
  available_models: string[];
  enabled: boolean;
  reason?: string | null;
  daily_limit: number;
  used: number;
  remaining: number;
  cooldown_active: boolean;
  busy: boolean;
}

export interface ProvidersStatusResponse {
  enabled: boolean;
  total_daily_limit: number;
  total_used: number;
  total_remaining: number;
  resets_at: string;
  slots: ProviderSlotInfo[];
}

@Injectable({ providedIn: 'root' })
export class PreparationService {
  private readonly http = inject(HttpClient);
  quota() {
    return this.http.get<GenerationQuota>('/api/v1/content/quota');
  }
  providers() {
    return this.http.get<ProvidersStatusResponse>('/api/v1/content/providers');
  }
  history(offset = 0) {
    return this.http.get<HistoryPage>('/api/v1/content/history', { params: { offset, limit: 5 } });
  }
  detail(id: string) {
    return this.http.get<HistoryDetail>(`/api/v1/content/history/${id}`);
  }
  generate(id: string, providerSlot?: string, preferredModel?: string) {
    const payload: { provider_slot?: string; preferred_model?: string } = {};
    if (providerSlot && providerSlot !== 'auto') payload.provider_slot = providerSlot;
    if (preferredModel) payload.preferred_model = preferredModel;
    return this.http.post<GenerationResponse>(`/api/v1/content/${id}/generate`, payload);
  }
  compare(request: PreparationRequest) {
    return this.http.post<ComparisonCase[]>('/api/v1/content/compare', request);
  }
  prepare(request: PreparationRequest) {
    return this.http.post<PreparationResponse>('/api/v1/content/prepare', request);
  }
}
