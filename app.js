const $=id=>document.getElementById(id);
let oil=[],fuels={},oilMeta={},fxRate=null,fxUpdated=null,language="en";
const fuelNames={premium:{en:"Premium Gasoline",es:"Gasolina Premium"},regular:{en:"Regular Gasoline",es:"Gasolina Regular"},diesel:{en:"Optimal Diesel",es:"Gasoil Óptimo"},diesel_regular:{en:"Regular Diesel",es:"Gasoil Regular"}};
const copy={
 en:{eyebrow:"DOMINICAN REPUBLIC · ENERGY TRACKER",title:'Fuel prices <span>vs.</span> crude oil',subtitle:"Official MICM retail fuel prices compared with WTI crude oil.",selectFuel:"Select fuel",wtiLabel:"WTI crude oil",historyTitle:"Price history · 2026 onward",historyDescription:"Fuel: DOP/gallon · WTI: USD/barrel. Each series is scaled independently.",fuelLegend:"DR fuel",observationsTitle:"Latest observations",dateHeading:"Date",fuelDopHeading:"Fuel (DOP/gal)",fuelUsdHeading:"Fuel (USD/gal)",oilUsdHeading:"WTI (USD/bbl)",oilDopHeading:"WTI (DOP/bbl)",conversionNote:"USD equivalents use the latest available USD/DOP exchange rate shown above.",footerText:"Fuel prices are from the MICM official spreadsheet snapshot. Retail prices take effect on official publication dates and are not interpolated between publications. WTI crude oil is sourced from FRED. Currency conversions use the daily ExchangeRate-API open-access rate.",loading:"Loading data…",fuelUpdated:"Fuel data period",wtiObservation:"Last successful WTI observation",dataRefreshed:"WTI data refreshed",noData:"No observations available.",noFuel:"No MICM records loaded",noOil:"No WTI observations",effective:"Effective",updated:"Updated",fxLoading:"Loading USD/DOP exchange rate…",fx:"Exchange rate",fxAsOf:"as of",fxUnavailable:"Exchange rate unavailable. Showing original USD and DOP values only.",unable:"Unable to load current data.",chartUnavailable:"Data files could not be loaded.",light:"Light",dark:"Dark"},
 es:{eyebrow:"REPÚBLICA DOMINICANA · MONITOR ENERGÉTICO",title:'Precios de combustibles <span>vs.</span> petróleo crudo',subtitle:"Precios oficiales de venta al detalle del MICM comparados con el crudo WTI.",selectFuel:"Seleccionar combustible",wtiLabel:"Petróleo crudo WTI",historyTitle:"Historial de precios · desde 2026",historyDescription:"Combustible: DOP/galón · WTI: USD/barril. Cada serie usa una escala independiente.",fuelLegend:"Combustible RD",observationsTitle:"Últimas observaciones",dateHeading:"Fecha",fuelDopHeading:"Combustible (DOP/gal)",fuelUsdHeading:"Combustible (USD/gal)",oilUsdHeading:"WTI (USD/bbl)",oilDopHeading:"WTI (DOP/bbl)",conversionNote:"Los equivalentes en USD usan la tasa USD/DOP más reciente indicada arriba.",footerText:"Los precios de combustibles provienen de la copia de la hoja de cálculo oficial del MICM. Los precios minoristas entran en vigor en las fechas oficiales de publicación y no se interpolan entre publicaciones. El crudo WTI proviene de FRED. Las conversiones utilizan la tasa diaria de acceso abierto de ExchangeRate-API.",loading:"Cargando datos…",fuelUpdated:"Período de datos de combustibles",wtiObservation:"Última observación WTI exitosa",dataRefreshed:"Datos WTI actualizados",noData:"No hay observaciones disponibles.",noFuel:"No hay registros del MICM",noOil:"No hay observaciones WTI",effective:"Vigente desde",updated:"Actualizado",fxLoading:"Cargando tasa de cambio USD/DOP…",fx:"Tasa de cambio",fxAsOf:"al",fxUnavailable:"Tasa de cambio no disponible. Solo se muestran los valores originales en USD y DOP.",unable:"No se pudieron cargar los datos actuales.",chartUnavailable:"No se pudieron cargar los archivos de datos.",light:"Claro",dark:"Oscuro"}
};
const t=k=>copy[language][k]||k;
const money=(v,currency)=>Number(v).toLocaleString(language==="es"?"es-DO":"en-US",{style:"currency",currency,minimumFractionDigits:2,maximumFractionDigits:2});
function applyLanguage(){
 document.documentElement.lang=language;
 document.querySelectorAll("[data-i18n]").forEach(el=>el.textContent=t(el.dataset.i18n));
 document.querySelectorAll("[data-i18n-html]").forEach(el=>el.innerHTML=t(el.dataset.i18nHtml));
 $("languageToggle").textContent=language==="en"?"ES":"EN";
 $("fuelType").options[0].textContent=fuelNames.premium[language];$("fuelType").options[1].textContent=fuelNames.regular[language];$("fuelType").options[2].textContent=fuelNames.diesel[language];$("fuelType").options[3].textContent=fuelNames.diesel_regular[language];
 $("themeLabel").textContent=document.documentElement.dataset.theme==="dark"?t("light"):t("dark");
 if(fxRate)showFx();render();
}
function applyTheme(theme){
 document.documentElement.dataset.theme=theme;
 localStorage.setItem("dr-oil-theme",theme);
 $("themeIcon").textContent=theme==="dark"?"☀":"☾";
 $("themeToggle").setAttribute("aria-label",theme==="dark"?"Switch to light mode":"Cambiar a modo oscuro");
 $("themeLabel").textContent=theme==="dark"?t("light"):t("dark");
}
function showFx(){
 $("fxNote").textContent=fxRate?t("fx")+": 1 USD = "+money(fxRate,"DOP")+" DOP · "+t("fxAsOf")+" "+(fxUpdated||""):"";
}
async function loadFx(){
 try{
  const cached=JSON.parse(localStorage.getItem("dr-oil-fx")||"null");
  if(cached&&cached.rate&&cached.timestamp&&Date.now()-cached.timestamp<20*60*60*1000){fxRate=cached.rate;fxUpdated=cached.updated;showFx();return}
  const response=await fetch("https://open.er-api.com/v6/latest/USD");
  if(!response.ok)throw Error("FX HTTP "+response.status);
  const data=await response.json();
  if(data.result!=="success"||!data.rates||!Number(data.rates.DOP))throw Error("Invalid FX response");
  fxRate=Number(data.rates.DOP);fxUpdated=data.time_last_update_utc;
  localStorage.setItem("dr-oil-fx",JSON.stringify({rate:fxRate,updated:fxUpdated,timestamp:Date.now()}));showFx();
 }catch(error){console.warn("Exchange-rate lookup failed:",error);$("fxNote").textContent=t("fxUnavailable")}
}
async function load(){
 try{
  const cacheBust=Date.now();
  const [o,f]=await Promise.all([
   fetch("./data/oil.json?v="+cacheBust,{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("oil");return r.json()}),
   fetch("./data/fuel.json?v="+cacheBust,{cache:"no-store"}).then(r=>{if(!r.ok)throw Error("fuel");return r.json()})
  ]);
  oilMeta=o;oil=o.observations||[];fuels=f.fuels||{};
  $("updated").textContent=t("fuelUpdated")+": "+(f.updated_at||"—");
  render();
 }catch(e){$("updated").textContent=t("unable");$("chart").textContent=t("chartUnavailable")}
}
function render(){
 const key=$("fuelType").value,fs=fuels[key]||[],latestF=fs[fs.length-1],latestO=oil[oil.length-1];
 $("fuelName").textContent=fuelNames[key][language];
 $("fuelDop").textContent=latestF?money(latestF.price,"DOP"):"—";
 $("fuelUsd").textContent=latestF&&fxRate?money(latestF.price/fxRate,"USD"):"—";
 $("fueldate").textContent=latestF?t("effective")+" "+latestF.date:t("noFuel");
 $("oilUsd").textContent=latestO?money(latestO.price,"USD"):"—";
 $("oilDop").textContent=latestO&&fxRate?money(latestO.price*fxRate,"DOP"):"—";
 $("oildate").textContent=latestO?t("wtiObservation")+": "+(oilMeta.latest_observation_date||latestO.date):t("noOil");
 $("oilRefresh").textContent=t("dataRefreshed")+": "+(oilMeta.data_refreshed_at||oilMeta.updated_at||"—");
 const dates=Array.from(new Set(oil.map(x=>x.date).concat(fs.map(x=>x.date)))).sort();
 const lastFuelFor=day=>fs.filter(x=>x.date<=day).slice(-1)[0];
 $("rows").innerHTML=dates.slice(-16).reverse().map(day=>{
  const o=oil.find(x=>x.date===day),f=lastFuelFor(day);
  return "<tr><td>"+day+"</td><td>"+(f?money(f.price,"DOP"):"—")+"</td><td>"+(f&&fxRate?money(f.price/fxRate,"USD"):"—")+"</td><td>"+(o?money(o.price,"USD"):"—")+"</td><td>"+(o&&fxRate?money(o.price*fxRate,"DOP"):"—")+"</td></tr>";
 }).join("")||'<tr><td colspan="5">'+t("noData")+"</td></tr>";
 draw(dates,fs);
}
function draw(dates,fs){
 const points=[];let last=null;
 for(const day of dates){const f=fs.find(x=>x.date===day);if(f)last=f;if(last)points.push({date:day,fuel:last.price})}
 const oilPoints=dates.map(day=>oil.find(x=>x.date===day)).filter(Boolean);
 if(!points.length&&!oilPoints.length){$("chart").textContent=t("noData");return}
 const W=900,H=270,p=42;
 function line(data,key,color){
  if(!data.length)return "";
  const vals=data.map(x=>x[key]),min=Math.min(...vals),max=Math.max(...vals);
  const pts=data.map((x,i)=>[p+i*(W-2*p)/Math.max(1,data.length-1),H-p-(x[key]-min)/(max-min||1)*(H-2*p)]);
  return '<polyline fill="none" stroke="'+color+'" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="'+pts.map(x=>x.join(",")).join(" ")+'"/>';
 }
 const styles=getComputedStyle(document.documentElement),muted=styles.getPropertyValue("--muted").trim(),border=styles.getPropertyValue("--border").trim(),accent=styles.getPropertyValue("--accent").trim(),oilColor=styles.getPropertyValue("--oil").trim();
 $("chart").innerHTML='<svg viewBox="0 0 '+W+" "+H+'" role="img" aria-label="'+t("historyTitle")+'"><g stroke="'+border+'"><path d="M'+p+" "+p+"H"+(W-p)+"M"+p+" "+(H/2)+"H"+(W-p)+"M"+p+" "+(H-p)+"H"+(W-p)+'"/></g>'+line(points,"fuel",accent)+line(oilPoints,"price",oilColor)+'<text x="'+p+'" y="'+(H-10)+'" fill="'+muted+'" font-size="11">'+(dates[0]||"")+'</text><text x="'+(W-p)+'" y="'+(H-10)+'" fill="'+muted+'" text-anchor="end" font-size="11">'+(dates[dates.length-1]||"")+"</text></svg>";
}
$("fuelType").addEventListener("change",render);
$("languageToggle").addEventListener("click",()=>{language=language==="en"?"es":"en";localStorage.setItem("dr-oil-language",language);applyLanguage()});
$("themeToggle").addEventListener("click",()=>applyTheme(document.documentElement.dataset.theme==="dark"?"light":"dark"));
language=localStorage.getItem("dr-oil-language")==="es"?"es":"en";
applyTheme(localStorage.getItem("dr-oil-theme")||"dark");applyLanguage();load();loadFx();