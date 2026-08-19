import type { Analytics, Diagnosis, EvalCase, Feedback, RegressionRun, Trace, TraceSummary } from '../types'
const BASE = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
async function request<T>(path:string, init?:RequestInit):Promise<T>{ const res=await fetch(`${BASE}${path}`,{headers:{'Content-Type':'application/json',...(init?.headers||{})},...init}); if(!res.ok){let message='Request failed'; try{const body=await res.json(); message=typeof body.detail==='string'?body.detail:body.detail?.error||message}catch{} throw new Error(message)} return res.json() }
export const api={
  run:(text:string)=>request<{trace_id:string;final_output:unknown;trace_status:string;summary:TraceSummary}>('/api/v1/pipeline/run',{method:'POST',body:JSON.stringify({text})}),
  traces:(params:Record<string,string|number|undefined>)=>request<TraceSummary[]>(`/api/v1/traces?${new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined).map(([k,v])=>[k,String(v)]))}`),
  trace:(id:string)=>request<Trace>(`/api/v1/traces/${id}`),
  diagnose:(id:string)=>request<Diagnosis>(`/api/v1/traces/${id}/diagnose`,{method:'POST'}),
  diagnosis:(id:string)=>request<Diagnosis>(`/api/v1/traces/${id}/diagnosis`),
  feedback:(id:string,body:unknown)=>request<Feedback>(`/api/v1/traces/${id}/feedback`,{method:'POST',body:JSON.stringify(body)}),
  evals:(params:Record<string,string|number|undefined>)=>request<EvalCase[]>(`/api/v1/evals?${new URLSearchParams(Object.entries(params).filter(([,v])=>v!==undefined).map(([k,v])=>[k,String(v)]))}`),
  eval:(id:string)=>request<EvalCase>(`/api/v1/evals/${id}`),
  regression:()=>request<RegressionRun>('/api/v1/evals/regression/run',{method:'POST'}),
  runs:()=>request<RegressionRun[]>('/api/v1/evals/regression/runs'),
  runDetail:(id:string)=>request<RegressionRun>(`/api/v1/evals/regression/runs/${id}`),
  analytics:()=>request<Analytics>('/api/v1/analytics/summary')
}
