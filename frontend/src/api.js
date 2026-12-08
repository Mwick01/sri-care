const ROOT = '/api/v1';
export const TOKEN_KEY = 'sricare.session';
export async function api(path, {method='GET', body, token}={}) {
  const headers = {Accept:'application/json'};
  if (body !== undefined) headers['Content-Type']='application/json';
  if (token) headers.Authorization=`Bearer ${token}`;
  let response;
  try { response = await fetch(ROOT+path, {method, headers, body:body===undefined?undefined:JSON.stringify(body), signal:AbortSignal.timeout(20000)}); }
  catch { throw new Error('Cannot reach Sri-Care. Check your connection and try again.'); }
  const data=await response.json().catch(()=>null);
  if (!response.ok) {
    if (response.status===401 && token) window.dispatchEvent(new Event('sricare:expired'));
    const detail=data?.detail;
    const message=typeof detail==='string'?detail:Array.isArray(detail)?detail.map(x=>x.msg).join('; '):detail?.message;
    throw new Error(message || `Request failed (${response.status}). Try again.`);
  }
  return data;
}
export const money = v => new Intl.NumberFormat('en-LK',{style:'currency',currency:'LKR'}).format(Number(v));
export const date = v => v ? new Date(v.length===10?v+'T00:00:00':(/Z$|[+-]\d\d:\d\d$/.test(v)?v:v+'Z')).toLocaleDateString('en-LK',{day:'numeric',month:'short',year:'numeric'}) : '—';
export const period = v => v ? new Date(v+'-01T00:00:00').toLocaleDateString('en-LK',{month:'long',year:'numeric'}) : '—';
