/* moAI API client. Kept separate from chat and UI behavior. */
(()=>{
 'use strict';
 async function api(url,opts={}){
 const {timeoutMs=30000,...fetchOptions}=opts;
 const method=(fetchOptions.method||'GET').toUpperCase(),safeToRetry=method==='GET'||method==='HEAD';
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),timeoutMs);
 try{
  let response,attempt=0;
  while(true){
   try{response=await fetch(url,{...fetchOptions,signal:controller.signal,credentials:'same-origin',headers:{...(fetchOptions.body?{'Content-Type':'application/json'}:{}),...(fetchOptions.headers||{})}})}
   catch(error){
    if(error.name==='AbortError')throw Error('Сервер слишком долго не отвечает. Попробуй ещё раз.');
    if(!safeToRetry||attempt>=2)throw Error('Не удалось связаться с сервером. Проверь интернет и доступность moAI.');
    await new Promise(resolve=>setTimeout(resolve,350*Math.pow(2,attempt++)));continue;
   }
   if(safeToRetry&&[408,429,500,502,503,504].includes(response.status)&&attempt<2){
    const retryHeader=response.headers.get('Retry-After');
    const seconds=retryHeader&&/^\\d+(?:\\.\\d+)?$/.test(retryHeader)?Number(retryHeader):retryHeader?Math.max(0,(Date.parse(retryHeader)-Date.now())/1000):0;
    const delay=seconds>0?Math.min(seconds*1000,8000):350*Math.pow(2,attempt);
    await new Promise(resolve=>setTimeout(resolve,delay));attempt++;continue;
   }
   break;
  }
  const raw=await response.text();let data=null;
  try{data=raw?JSON.parse(raw):{}}catch{}
  const detail=data&&typeof data.detail==='string'?data.detail:'';
  const html=/<!doctype|<html|<head|<body|<script|<style/i.test(detail)||/text\/html/i.test(response.headers.get('content-type')||'')||/^\s*(?:<!doctype html|<html\b)/i.test(raw);
  if(!response.ok){
   let message='';
   if(response.status===429){const retryHeader=response.headers.get('Retry-After');const seconds=retryHeader&&/^\\d+(?:\\.\\d+)?$/.test(retryHeader)?Math.ceil(Number(retryHeader)):retryHeader?Math.max(1,Math.ceil((Date.parse(retryHeader)-Date.now())/1000)):0;message=detail||('Слишком много запросов. '+(seconds?'Попробуй снова через '+seconds+' сек.':'Подожди немного и попробуй снова.'));}
   else if(response.status===502)message='Сервер moAI временно недоступен (502). Подожди немного и попробуй снова.';
   else if(response.status===503)message='Сервис moAI временно недоступен (503). Попробуй ещё раз чуть позже.';
   else if(!html&&detail.length>0&&detail.length<500)message=detail;
   else if(html)message='Сервер вернул страницу ошибки вместо ответа. Попробуй обновить страницу.';
   else message='Ошибка сервера HTTP '+response.status+'. Попробуй ещё раз.';
   const error=new Error(message);error.status=response.status;throw error;
  }
  if(html||data===null)throw Error('Сервер вернул некорректный ответ. Обнови страницу и попробуй снова.');
  return data??{};
 }catch(error){if(error.name==='AbortError')throw Error('Сервер слишком долго не отвечает. Попробуй ещё раз.');throw error}
 finally{clearTimeout(timeout)}
}
 window.moAIApi=api;
})();
